from database import get_connection


def add_user(name, city):
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO users (name, city) VALUES (?, ?)",
        (name, city),
    )
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return user_id


def add_item(user_id, name, category, color, pattern=None, formality="casual", season="all"):
    conn = get_connection()
    cursor = conn.execute(
        """
        INSERT INTO items (user_id, name, category, color, pattern, formality, season)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, name, category, color, pattern, formality, season),
    )
    conn.commit()
    item_id = cursor.lastrowid
    conn.close()
    return item_id


def list_items(user_id, category=None):
    conn = get_connection()
    if category:
        rows = conn.execute(
            "SELECT * FROM items WHERE user_id = ? AND category = ? ORDER BY name",
            (user_id, category),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM items WHERE user_id = ? ORDER BY category, name",
            (user_id,),
        ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def delete_item(user_id, item_id):
    conn = get_connection()
    cursor = conn.execute(
        "DELETE FROM items WHERE id = ? AND user_id = ?",
        (item_id, user_id),
    )
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted


def add_preference(user_id, pref_type, attribute, value):
    conn = get_connection()
    conn.execute(
        "INSERT INTO preferences (user_id, pref_type, attribute, value) VALUES (?, ?, ?, ?)",
        (user_id, pref_type, attribute, value),
    )
    conn.commit()
    conn.close()


def wardrobe_summary(user_id):
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT category, COUNT(*) AS total
        FROM items
        WHERE user_id = ?
        GROUP BY category
        ORDER BY total DESC
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def update_photo_path(item_id, photo_path):
    conn = get_connection()
    conn.execute(
        "UPDATE items SET photo_path = ? WHERE id = ?",
        (photo_path, item_id),
    )
    conn.commit()
    conn.close()

def get_preferences(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT pref_type, attribute, value FROM preferences WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]