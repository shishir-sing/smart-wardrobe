import sqlite3

DB_PATH = "wardrobe.db"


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
    """)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    create_tables()
    print("Database ready: wardrobe.db")
  