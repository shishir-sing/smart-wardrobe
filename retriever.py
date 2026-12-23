import numpy as np
from database import get_connection
from embeddings import embed_texts, from_blob, cosine_similarity

PER_CATEGORY = {"top": 4, "bottom": 3, "ethnic": 2, "dress": 2, "outerwear": 2, "footwear": 3, "accessory": 2}


def retrieve(user_id, query, rules_k=3):
    query_vector = embed_texts([query])[0]

    conn = get_connection()
    items = [dict(r) for r in conn.execute(
        "SELECT * FROM items WHERE user_id = ? AND embedding IS NOT NULL", (user_id,)
    )]
    rules = [dict(r) for r in conn.execute("SELECT text, embedding FROM style_rules")]
    conn.close()

    picked = []
    if items:
        scores = cosine_similarity(query_vector, np.stack([from_blob(i["embedding"]) for i in items]))
        for item, score in zip(items, scores):
            item["score"] = float(score)
        for category, k in PER_CATEGORY.items():
            in_category = [i for i in items if i["category"] == category]
            in_category.sort(key=lambda i: i["score"], reverse=True)
            picked.extend(in_category[:k])

    top_rules = []
    if rules:
        rule_scores = cosine_similarity(query_vector, np.stack([from_blob(r["embedding"]) for r in rules]))
        best = np.argsort(rule_scores)[::-1][:rules_k]
        top_rules = [rules[i]["text"] for i in best]

    return picked, top_rules