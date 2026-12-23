from database import get_connection
from embeddings import embed_texts, to_blob
from wardrobe import list_items

USER_ID = 1


def item_text(item):
    return (
        f"{item['name']}. {item['color']} {item['pattern']} {item['category']}. "
        f"Formality: {item['formality']}. Season: {item['season']}."
    )


conn = get_connection()

columns = [row["name"] for row in conn.execute("PRAGMA table_info(items)")]
if "embedding" not in columns:
    conn.execute("ALTER TABLE items ADD COLUMN embedding BLOB")
conn.execute("""
    CREATE TABLE IF NOT EXISTS style_rules (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        text      TEXT NOT NULL,
        embedding BLOB
    )
""")

items = list_items(USER_ID)
item_vectors = embed_texts([item_text(item) for item in items])
assert len(item_vectors) == len(items), f"Got {len(item_vectors)} embeddings for {len(items)} items"
for item, vector in zip(items, item_vectors):
    conn.execute("UPDATE items SET embedding = ? WHERE id = ?", (to_blob(vector), item["id"]))

with open("style_rules.txt", encoding="utf-8") as f:
    rules = [line.strip() for line in f if line.strip()]
rule_vectors = embed_texts(rules)
assert len(rule_vectors) == len(rules), f"Got {len(rule_vectors)} embeddings for {len(rules)} rules"
conn.execute("DELETE FROM style_rules")
conn.executemany(
    "INSERT INTO style_rules (text, embedding) VALUES (?, ?)",
    [(rule, to_blob(vector)) for rule, vector in zip(rules, rule_vectors)],
)

conn.commit()
conn.close()
print(f"Indexed {len(items)} items and {len(rules)} style rules.")
print(f"Each embedding has {len(item_vectors[0])} numbers.")