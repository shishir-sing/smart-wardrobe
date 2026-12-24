import sqlite3

DB_PATH = "wardrobe.db"
DEMO_USER_NAME = "Demo Wardrobe (Seeded)"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    conn = get_connection()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        city        TEXT,
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS items (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL REFERENCES users(id),
        name        TEXT NOT NULL,
        category    TEXT NOT NULL CHECK (category IN
                    ('top', 'bottom', 'dress', 'outerwear', 'footwear', 'accessory', 'ethnic')),
        color       TEXT,
        pattern     TEXT,
        formality   TEXT CHECK (formality IN
                    ('casual', 'smart-casual', 'formal', 'festive')),
        season      TEXT CHECK (season IN ('summer', 'winter', 'monsoon', 'all')),
        photo_path  TEXT,
        embedding   BLOB,
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS preferences (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL REFERENCES users(id),
        pref_type   TEXT NOT NULL CHECK (pref_type IN ('like', 'avoid')),
        attribute   TEXT NOT NULL CHECK (attribute IN ('color', 'style', 'pattern')),
        value       TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS outfits (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id      INTEGER NOT NULL REFERENCES users(id),
        occasion     TEXT,
        weather      TEXT,
        reason       TEXT,
        status       TEXT NOT NULL DEFAULT 'suggested' CHECK (status IN
                     ('suggested', 'liked', 'skipped', 'worn')),
        skip_reason  TEXT,
        worn_on      TEXT,
        created_at   TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS outfit_items (
        outfit_id   INTEGER NOT NULL REFERENCES outfits(id),
        item_id     INTEGER NOT NULL REFERENCES items(id),
        PRIMARY KEY (outfit_id, item_id)
    );

    CREATE TABLE IF NOT EXISTS feedback_events (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        outfit_id   INTEGER NOT NULL REFERENCES outfits(id),
        user_id     INTEGER NOT NULL REFERENCES users(id),
        status      TEXT NOT NULL CHECK (status IN ('liked', 'skipped', 'worn')),
        skip_reason TEXT,
        source      TEXT NOT NULL DEFAULT 'owner' CHECK (source IN ('owner', 'visitor')),
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS system_events (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL DEFAULT 1,
        event_type  TEXT NOT NULL CHECK (event_type IN ('validator_block', 'fallback_trigger', 'swap_item')),
        detail      TEXT,
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    conn.commit()
    conn.close()


def migrate_feedback_events():
    conn = get_connection()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS feedback_events (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        outfit_id   INTEGER NOT NULL REFERENCES outfits(id),
        user_id     INTEGER NOT NULL REFERENCES users(id),
        status      TEXT NOT NULL CHECK (status IN ('liked', 'skipped', 'worn')),
        skip_reason TEXT,
        source      TEXT NOT NULL DEFAULT 'owner' CHECK (source IN ('owner', 'visitor')),
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS system_events (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL DEFAULT 1,
        event_type  TEXT NOT NULL CHECK (event_type IN ('validator_block', 'fallback_trigger', 'swap_item')),
        detail      TEXT,
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cols = [row["name"] for row in conn.execute("PRAGMA table_info(feedback_events)")]
    if "source" not in cols:
        conn.execute(
            "ALTER TABLE feedback_events ADD COLUMN source TEXT NOT NULL DEFAULT 'owner' "
            "CHECK (source IN ('owner', 'visitor'))"
        )
    conn.execute("UPDATE feedback_events SET source = 'owner' WHERE source IS NULL OR source = ''")

    existing_count = conn.execute("SELECT COUNT(*) FROM feedback_events").fetchone()[0]
    if existing_count == 0:
        conn.execute("""
            INSERT INTO feedback_events (outfit_id, user_id, status, skip_reason, source, created_at)
            SELECT id, user_id, status, skip_reason, 'owner', created_at
            FROM outfits
            WHERE status IN ('liked', 'skipped', 'worn')
        """)
    conn.commit()
    conn.close()


def record_system_event(event_type: str, detail: str = "", user_id: int = 1):
    conn = get_connection()
    conn.execute(
        "INSERT INTO system_events (user_id, event_type, detail) VALUES (?, ?, ?)",
        (user_id, event_type, detail),
    )
    conn.commit()
    conn.close()


def seed_demo_wardrobe() -> int:
    """Create a seeded demo wardrobe user (separate from owner user_id=1) if not present."""
    conn = get_connection()
    row = conn.execute("SELECT id FROM users WHERE name = ?", (DEMO_USER_NAME,)).fetchone()
    if row:
        demo_id = row["id"]
    else:
        cur = conn.execute(
            "INSERT INTO users (name, city) VALUES (?, ?)",
            (DEMO_USER_NAME, "Delhi"),
        )
        demo_id = cur.lastrowid

    item_count = conn.execute("SELECT COUNT(*) FROM items WHERE user_id = ?", (demo_id,)).fetchone()[0]
    if item_count == 0:
        demo_items = [
            ("Crisp White Oxford Shirt", "top", "white", "plain", "formal", "all"),
            ("Olive Linen Overshirt", "top", "olive", "plain", "smart-casual", "summer"),
            ("Charcoal Oversized Crewneck Tee", "top", "charcoal", "plain", "casual", "summer"),
            ("Navy Knit Polo", "top", "navy", "textured", "smart-casual", "all"),
            ("Light Blue Striped Shirt", "top", "blue", "striped", "smart-casual", "all"),
            ("Black Straight-Fit Chinos", "bottom", "black", "plain", "formal", "all"),
            ("Stone Relaxed Jeans", "bottom", "beige", "plain", "casual", "all"),
            ("Dark Indigo Straight Jeans", "bottom", "navy", "plain", "smart-casual", "all"),
            ("Charcoal Bomber Jacket", "outerwear", "charcoal", "plain", "casual", "winter"),
            ("White Leather Sneakers", "footwear", "white", "plain", "smart-casual", "all"),
            ("Dark Brown Leather Loafers", "footwear", "brown", "plain", "formal", "all"),
            ("Ivory Cotton Kurta", "ethnic", "ivory", "plain", "festive", "all"),
            ("Minimal Silver Analog Watch", "accessory", "silver", "plain", "smart-casual", "all"),
        ]
        conn.executemany(
            """
            INSERT INTO items (user_id, name, category, color, pattern, formality, season)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [(demo_id, *item) for item in demo_items],
        )

    pref_count = conn.execute("SELECT COUNT(*) FROM preferences WHERE user_id = ?", (demo_id,)).fetchone()[0]
    if pref_count == 0:
        demo_prefs = [
            ("like", "color", "navy"),
            ("like", "color", "olive"),
            ("like", "style", "minimal"),
            ("avoid", "color", "neon"),
            ("avoid", "pattern", "floral"),
        ]
        conn.executemany(
            "INSERT INTO preferences (user_id, pref_type, attribute, value) VALUES (?, ?, ?, ?)",
            [(demo_id, *p) for p in demo_prefs],
        )

    conn.commit()
    conn.close()
    return demo_id


if __name__ == "__main__":
    create_tables()
    migrate_feedback_events()
    demo_id = seed_demo_wardrobe()
    print(f"Database ready: wardrobe.db (demo user_id={demo_id})")
