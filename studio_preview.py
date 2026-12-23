from pathlib import Path
from photo_tagger import INBOX, prepare_image, make_clean_image

PREVIEW = Path("photos/preview")
PREVIEW.mkdir(parents=True, exist_ok=True)

for path in INBOX.iterdir():
    if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
        img, _ = prepare_image(path)
        out_path = PREVIEW / f"{path.stem}_studio.jpg"
        make_clean_image(img, out_path)
        print(f"Made {out_path}")