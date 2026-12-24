from database import get_connection


def _format_period(min_ts, max_ts):
    if not min_ts and not max_ts:
        return "No events yet"
    s = str(min_ts)[:10] if min_ts else ""
    e = str(max_ts)[:10] if max_ts else ""
    if s and e and s != e:
        return f"{s} to {e}"
    return s or e or "Current session"


def compute_metrics(user_id, source="owner"):
    conn = get_connection()

    def one(query, params=(user_id,)):
        return conn.execute(query, params).fetchone()[0]

    def rate(part, whole):
        return round(part / whole, 3) if whole else None

    total_items = one("SELECT COUNT(*) FROM items WHERE user_id = ?")

    validator_blocks = one(
        "SELECT COUNT(*) FROM system_events WHERE user_id = ? AND event_type = 'validator_block'",
        (user_id,),
    )
    fallback_triggers = one(
        "SELECT COUNT(*) FROM system_events WHERE user_id = ? AND event_type = 'fallback_trigger'",
        (user_id,),
    )
    swap_actions = one(
        "SELECT COUNT(*) FROM system_events WHERE user_id = ? AND event_type = 'swap_item'",
        (user_id,),
    )
    sys_range = conn.execute(
        "SELECT MIN(created_at), MAX(created_at) FROM system_events WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    sys_period = _format_period(sys_range[0], sys_range[1])

    if source == "visitor":
        total_events = one(
            "SELECT COUNT(*) FROM feedback_events WHERE user_id = ? AND source = 'visitor'",
            (user_id,),
        )
        accepted = one(
            "SELECT COUNT(*) FROM feedback_events WHERE user_id = ? AND source = 'visitor' AND status IN ('liked', 'worn')",
            (user_id,),
        )
        style_skips = one(
            "SELECT COUNT(*) FROM feedback_events WHERE user_id = ? AND source = 'visitor' AND skip_reason = 'not my style'",
            (user_id,),
        )
        worn_items = one(
            """
            SELECT COUNT(DISTINCT oi.item_id)
            FROM feedback_events fe
            JOIN outfit_items oi ON oi.outfit_id = fe.outfit_id
            WHERE fe.user_id = ? AND fe.source = 'visitor' AND fe.status = 'worn'
            """,
            (user_id,),
        )
        total_skips = one(
            "SELECT COUNT(*) FROM feedback_events WHERE user_id = ? AND source = 'visitor' AND status = 'skipped'",
            (user_id,),
        )
        skip_reasons = {
            row["skip_reason"]: row["n"]
            for row in conn.execute(
                """
                SELECT skip_reason, COUNT(*) AS n
                FROM feedback_events
                WHERE user_id = ? AND source = 'visitor' AND status = 'skipped'
                GROUP BY skip_reason
                """,
                (user_id,),
            )
        }
        v_range = conn.execute(
            "SELECT MIN(created_at), MAX(created_at) FROM feedback_events WHERE user_id = ? AND source = 'visitor'",
            (user_id,),
        ).fetchone()
        period = _format_period(v_range[0], v_range[1])
        conn.close()
        return {
            "source": "visitor",
            "period": period,
            "system_period": sys_period,
            "total_items": total_items,
            "outfits_suggested": total_events,
            "accepted_count": accepted,
            "worn_outfits": 0,
            "total_skips": total_skips,
            "acceptance_rate": rate(accepted, total_events),
            "disliked_style_rate": rate(style_skips, total_events),
            "wardrobe_utilisation": rate(worn_items, total_items),
            "repeat_rate": None,
            "validator_blocks": validator_blocks,
            "fallback_triggers": fallback_triggers,
            "swap_actions": swap_actions,
            "skip_reasons": skip_reasons,
        }

    suggested = one("""
        SELECT COUNT(*) FROM outfits
        WHERE user_id = ?
          AND id NOT IN (SELECT outfit_id FROM feedback_events WHERE source = 'visitor')
    """)
    accepted = one(
        "SELECT COUNT(DISTINCT outfit_id) FROM feedback_events WHERE user_id = ? AND source = 'owner' AND status IN ('liked', 'worn')"
    )
    style_skips = one(
        "SELECT COUNT(DISTINCT outfit_id) FROM feedback_events WHERE user_id = ? AND source = 'owner' AND skip_reason = 'not my style'"
    )
    total_skips = one(
        "SELECT COUNT(*) FROM feedback_events WHERE user_id = ? AND source = 'owner' AND status = 'skipped'"
    )
    worn_items = one("""
        SELECT COUNT(DISTINCT oi.item_id)
        FROM outfits o JOIN outfit_items oi ON oi.outfit_id = o.id
        WHERE o.user_id = ? AND o.status = 'worn'
    """)
    worn_outfits = one("SELECT COUNT(*) FROM outfits WHERE user_id = ? AND status = 'worn'")
    repeat_outfits = one("""
        SELECT COUNT(DISTINCT o1.id)
        FROM outfits o1
        JOIN outfit_items a ON a.outfit_id = o1.id
        JOIN outfit_items b ON b.item_id = a.item_id
        JOIN outfits o2 ON o2.id = b.outfit_id
        WHERE o1.user_id = ? AND o1.status = 'worn' AND o2.status = 'worn'
          AND o2.id <> o1.id
          AND o2.worn_on < o1.worn_on
          AND o2.worn_on >= DATE(o1.worn_on, '-7 days')
    """)
    skip_reasons = {
        row["skip_reason"]: row["n"]
        for row in conn.execute(
            """
            SELECT skip_reason, COUNT(*) AS n
            FROM feedback_events
            WHERE user_id = ? AND source = 'owner' AND status = 'skipped'
            GROUP BY skip_reason
            """,
            (user_id,),
        )
    }
    o_range = conn.execute(
        "SELECT MIN(created_at), MAX(created_at) FROM outfits WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    period = _format_period(o_range[0], o_range[1])
    conn.close()

    return {
        "source": "owner",
        "period": period,
        "system_period": sys_period,
        "total_items": total_items,
        "outfits_suggested": suggested,
        "accepted_count": accepted,
        "worn_outfits": worn_outfits,
        "total_skips": total_skips,
        "acceptance_rate": rate(accepted, suggested),
        "disliked_style_rate": rate(style_skips, suggested),
        "wardrobe_utilisation": rate(worn_items, total_items),
        "repeat_rate": rate(repeat_outfits, worn_outfits),
        "validator_blocks": validator_blocks,
        "fallback_triggers": fallback_triggers,
        "swap_actions": swap_actions,
        "skip_reasons": skip_reasons,
    }


if __name__ == "__main__":
    for name, value in compute_metrics(1).items():
        print(f"{name}: {value}")
