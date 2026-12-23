lsfrom ai_client import ask_gemini
from wardrobe import list_items

USER_ID = 1

print("=== Experiment 1: no context ===\n")
print(ask_gemini("Suggest an outfit for a college fest this evening."))

items = list_items(USER_ID)
wardrobe_text = "\n".join(
    f"[{item['id']}] {item['name']} | {item['category']} | {item['color']} | {item['formality']} | {item['season']}"
    for item in items
)

system = (
    "You are a personal stylist. You may ONLY use items from the user's wardrobe list. "
    "Never invent clothes. Refer to every item by its [ID] and name. "
    "If the wardrobe cannot make a good outfit, say what is missing instead."
)

prompt = f"""My wardrobe:
{wardrobe_text}

My style: I like navy. I avoid neon green and enjoy baggy fits but not too baggy only my jeans i like baggy and i dont like my t shirt tugged in no on does.

Occasion: college fest this evening
Weather: warm and humid, 30 C

Suggest ONE complete outfit. Prefer items whose formality suits the occasion.
Explain in 2 lines why it works."""
