from database import get_connection


def record_feedback(outfit_id, status, skip_reason=None, source="owner"):
    conn = get_connection()
    row = conn.execute("SELECT user_id FROM outfits WHERE id = ?", (outfit_id,)).fetchone()
    user_id = row["user_id"] if row else 1

    conn.execute(
        """
        INSERT INTO feedback_events (outfit_id, user_id, status, skip_reason, source)
        VALUES (?, ?, ?, ?, ?)
        """,
        (outfit_id, user_id, status, skip_reason, source),
    )

    if source == "owner":
        if status == "worn":
            conn.execute(
                "UPDATE outfits SET status = 'worn', worn_on = DATE('now', 'localtime') WHERE id = ?",
                (outfit_id,),
            )
        else:
            conn.execute(
                "UPDATE outfits SET status = ?, skip_reason = ? WHERE id = ?",
                (status, skip_reason, outfit_id),
            )
    conn.commit()
    conn.close()


def recently_worn_item_ids(user_id, days=3):
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT DISTINCT oi.item_id
        FROM outfits o
        JOIN outfit_items oi ON oi.outfit_id = o.id
        WHERE o.user_id = ?
          AND o.status = 'worn'
          AND o.worn_on >= DATE('now', 'localtime', ?)
        """,
        (user_id, f"-{days} days"),
    ).fetchall()
    conn.close()
    return {row["item_id"] for row in rows}


def past_outfits(user_id, statuses, skip_reason=None, limit=3):
    placeholders = ", ".join("?" for _ in statuses)
    query = f"""
        SELECT o.id, GROUP_CONCAT(i.name, ' + ') AS items
        FROM outfits o
        JOIN outfit_items oi ON oi.outfit_id = o.id
        JOIN items i ON i.id = oi.item_id
        WHERE o.user_id = ? AND o.status IN ({placeholders})
    """
    params = [user_id, *statuses]
    if skip_reason:
        query += " AND o.skip_reason = ?"
        params.append(skip_reason)
    query += " GROUP BY o.id ORDER BY o.id DESC LIMIT ?"
    params.append(limit)

    conn = get_connection()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [row["items"] for row in rows]
