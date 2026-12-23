from pydantic import BaseModel
from google.genai import types
from feedback import recently_worn_item_ids, past_outfits
from ai_client import generate_with_fallback
from database import get_connection
from wardrobe import list_items, get_preferences
from retriever import retrieve


class Outfit(BaseModel):
    title: str
    item_ids: list[int]
    reason: str


class OutfitSuggestions(BaseModel):
    outfits: list[Outfit]


SYSTEM = """You are a personal stylist for an Indian college student.
Rules:
1. Use ONLY item IDs from the wardrobe list. Never invent clothes.
2. Each outfit needs one top OR one ethnic upper (like a kurta), one bottom, and one footwear.
   A dress replaces top and bottom. Outerwear and accessories are optional.
3. Match formality to the occasion and fabrics to the weather.
4. Never use colours or styles the user avoids.
5. Give 3 outfits that are clearly different from each other.
6. title: 2-4 words naming the look. reason: one short sentence on why it suits the occasion and weather.
7. Prefer items NOT worn recently. Lean towards outfits like the ones I liked; avoid combinations like the ones I rejected."""

def wardrobe_text(items):
    return "\n".join(
        f"[{i['id']}] {i['name']} | {i['category']} | {i['color']} | {i['pattern']} | {i['formality']} | {i['season']}"
        for i in items
    )


def preferences_text(prefs):
    likes = [p["value"] for p in prefs if p["pref_type"] == "like"]
    avoids = [p["value"] for p in prefs if p["pref_type"] == "avoid"]
    return f"Likes: {', '.join(likes) or 'none'}\nAvoids: {', '.join(avoids) or 'none'}"


def ask_for_outfits(items, prefs, occasion, weather, recent_ids, liked, disliked, rules):
    recent = [f"[{i['id']}] {i['name']}" for i in items if i["id"] in recent_ids]
    rules_text = "\n".join(f"- {r}" for r in rules) or "none"
    prompt = f"""My wardrobe (most relevant items):
{wardrobe_text(items)}

My style:
{preferences_text(prefs)}

Style tips for this occasion:
{rules_text}

Recently worn (avoid if possible): {', '.join(recent) or 'none'}
Outfits I liked before: {' | '.join(liked) or 'none yet'}
Outfits I rejected as not my style: {' | '.join(disliked) or 'none yet'}

Occasion: {occasion}
Weather: {weather}"""
    print(f"(Prompt size: {len(prompt)} characters)")
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM,
        response_mime_type="application/json",
        response_schema=OutfitSuggestions,
        temperature=0.7,
    )
    return generate_with_fallback(prompt, config).parsed.outfits

def validate(outfit, items_by_id, prefs):
    problems = []
    ids = outfit.item_ids

    unknown = [i for i in ids if i not in items_by_id]
    if unknown:
        problems.append(f"invented item IDs {unknown}")
    if len(set(ids)) != len(ids):
        problems.append("same item used twice")

    categories = [items_by_id[i]["category"] for i in ids if i in items_by_id]
    has_upper_and_lower = ("top" in categories or "ethnic" in categories) and "bottom" in categories
    if not (has_upper_and_lower or "dress" in categories):
        problems.append("missing top or bottom")
    if "footwear" not in categories:
        problems.append("missing footwear")

    avoid_colors = {p["value"].lower() for p in prefs if p["pref_type"] == "avoid" and p["attribute"] == "color"}
    bad = [items_by_id[i]["name"] for i in ids if i in items_by_id and items_by_id[i]["color"].lower() in avoid_colors]
    if bad:
        problems.append(f"avoided colour used: {bad}")
        
    filler = {"very", "fit", "fits", "style", "styles", "too"}
    avoid_words = {
        word
        for p in prefs if p["pref_type"] == "avoid" and p["attribute"] == "style"
        for word in p["value"].lower().split()
        if word not in filler
    }
    clashes = [items_by_id[i]["name"] for i in ids
               if i in items_by_id and any(w in items_by_id[i]["name"].lower() for w in avoid_words)]
    if clashes:
        problems.append(f"avoided style used: {clashes}")
    return problems


def save_outfit(user_id, outfit, occasion, weather):
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO outfits (user_id, occasion, weather, reason) VALUES (?, ?, ?, ?)",
        (user_id, occasion, weather, f"{outfit.title}: {outfit.reason}"),
    )
    outfit_id = cursor.lastrowid
    conn.executemany(
        "INSERT INTO outfit_items (outfit_id, item_id) VALUES (?, ?)",
        [(outfit_id, item_id) for item_id in outfit.item_ids],
    )
    conn.commit()
    conn.close()
    return outfit_id


def suggest_outfits(user_id, occasion, weather, attempts=2, use_rag=True):
    items = list_items(user_id)
    prefs = get_preferences(user_id)
    items_by_id = {item["id"]: item for item in items}
    recent_ids = recently_worn_item_ids(user_id)
    liked = past_outfits(user_id, ["liked", "worn"])
    disliked = past_outfits(user_id, ["skipped"], skip_reason="not my style")

    if use_rag:
        prompt_items, rules = retrieve(user_id, f"{occasion}. Weather: {weather}")
        print(f"(RAG: sending {len(prompt_items)} of {len(items)} items + {len(rules)} style tips)")
    else:
        prompt_items, rules = items, []

    for attempt in range(attempts):
        valid = []
        for outfit in ask_for_outfits(prompt_items, prefs, occasion, weather, recent_ids, liked, disliked, rules):
            problems = validate(outfit, items_by_id, prefs)
            if problems:
                print(f"  Rejected '{outfit.title}': {', '.join(problems)}")
                continue
            repeats = [items_by_id[i]["name"] for i in outfit.item_ids if i in recent_ids]
            if repeats:
                print(f"  Note: '{outfit.title}' reuses recently worn {repeats}")
            outfit_id = save_outfit(user_id, outfit, occasion, weather)
            valid.append((outfit_id, outfit, [items_by_id[i] for i in outfit.item_ids]))
        if valid:
            return valid
        print("No valid outfits, asking Gemini again...")
    return []