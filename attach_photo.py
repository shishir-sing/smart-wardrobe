import shutil
from PIL import Image

from photo_tagger import INBOX, ORIGINALS, CLEAN, prepare_image, make_clean_image
from wardrobe import list_items, update_photo_path

USER_ID = 1

for folder in (INBOX, ORIGINALS, CLEAN):
    folder.mkdir(parents=True, exist_ok=True)

items = list_items(USER_ID)
item_ids = {item["id"] for item in items}

print("Items without a photo:")
for item in items:
    if not item["photo_path"]:
        print(f"  [{item['id']}] {item['name']}")

photos = [p for p in INBOX.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
for path in photos:
    print(f"\n=== {path.name} ===")
    img, _ = prepare_image(path)
    img.show()
    choice = input("Which item ID is this? (press Enter to skip): ").strip()
    if not choice.isdigit() or int(choice) not in item_ids:
        print("Skipped.")
        continue

    item_id = int(choice)
    clean_path = CLEAN / f"item_{item_id}.jpg"
    make_clean_image(img, clean_path)
    shutil.move(path, ORIGINALS / f"item_{item_id}{path.suffix.lower()}")
    update_photo_path(item_id, str(clean_path))
    print(f"Photo attached to item {item_id}")
    