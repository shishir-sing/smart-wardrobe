import time
from pathlib import Path
from PIL import Image
from feedback import record_feedback
from outfit_engine import suggest_outfits
from outfit_card import make_outfit_card
from weather import get_weather

USER_ID = 1
CARDS = Path("photos/cards")
CARDS.mkdir(parents=True, exist_ok=True)

occasion = input("What's the occasion? (e.g. college fest tonight, internship interview): ").strip()
if not occasion:
    occasion = "regular college day"

print("Checking the weather...")
weather = get_weather()
print(f"Weather: {weather}\n")

start = time.time()
results = suggest_outfits(USER_ID, occasion, weather)
print(f"\n(Took {time.time() - start:.1f} seconds)")

for number, (outfit_id, outfit, items) in enumerate(results, start=1):
    print(f"\nOutfit {number}: {outfit.title}")
    for item in items:
        print(f"  - {item['name']} ({item['color']})")
    print(f"  Why: {outfit.reason}")

    card_path = make_outfit_card(outfit, items, occasion, weather, CARDS / f"outfit_{outfit_id}.jpg")
    print(f"  Card: {card_path}")
    Image.open(card_path).show()


    SKIP_REASONS = {"1": "not my style", "2": "wrong for occasion", "3": "wrong for weather", "4": "other"}

print("\nYour feedback helps future suggestions:")
for number, (outfit_id, outfit, items) in enumerate(results, start=1):
    answer = input(f"Outfit {number} '{outfit.title}' (w = wearing it / l = like / s = skip / Enter = no opinion): ").strip().lower()
    if answer == "w":
        record_feedback(outfit_id, "worn")
    elif answer == "l":
        record_feedback(outfit_id, "liked")
    elif answer == "s":
        reason = input("  Why? 1 = not my style, 2 = wrong for occasion, 3 = wrong for weather, 4 = other: ").strip()
        record_feedback(outfit_id, "skipped", SKIP_REASONS.get(reason, "other"))