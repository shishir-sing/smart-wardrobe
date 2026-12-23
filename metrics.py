from database import get_connection


def compute_metrics(user_id, source="owner"):
    conn = get_connection()

    def one(query, params=(user_id,)):
        return conn.execute(query, params).fetchone()[0]

    def rate(part, whole):
        return round(part / whole, 3) if whole else None

    total_items = one("SELECT COUNT(*) FROM items WHERE user_id = ?")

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
        conn.close()
        return {
            "source": "visitor",
            "outfits_suggested": total_events,
            "acceptance_rate": rate(accepted, total_events),
            "disliked_style_rate": rate(style_skips, total_events),
            "wardrobe_utilisation": rate(worn_items, total_items),
            "repeat_rate": None,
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
    conn.close()

    return {
        "source": "owner",
        "outfits_suggested": suggested,
        "acceptance_rate": rate(accepted, suggested),
        "disliked_style_rate": rate(style_skips, suggested),
        "wardrobe_utilisation": rate(worn_items, total_items),
        "repeat_rate": rate(repeat_outfits, worn_outfits),
        "skip_reasons": skip_reasons,
    }


if __name__ == "__main__":
    for name, value in compute_metrics(1).items():
        print(f"{name}: {value}")
