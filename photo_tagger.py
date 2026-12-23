import io
import shutil
import sqlite3
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps, ImageFilter, ImageEnhance
from pydantic import BaseModel
from google.genai import types

try:
    from rembg import remove, new_session
    HAS_REMBG = True
except ImportError:
    HAS_REMBG = False

from ai_client import generate_with_fallback
from wardrobe import add_item, update_photo_path

USER_ID = 1
INBOX = Path("photos/inbox")
ORIGINALS = Path("photos/originals")
CLEAN = Path("photos/clean")
PREVIEW = Path("photos/preview")

STUDIO_BG = (250, 250, 250)
BRIGHTNESS = 0.83
CANVAS = (1000, 1250)

_REMBG_SESSION = None


def get_rembg_session():
    global _REMBG_SESSION
    if _REMBG_SESSION is None:
        _REMBG_SESSION = new_session("isnet-general-use")
    return _REMBG_SESSION


class ItemTags(BaseModel):
    name: str
    category: Literal["top", "bottom", "dress", "outerwear", "footwear", "accessory", "ethnic"]
    color: str
    pattern: str
    formality: Literal["casual", "smart-casual", "formal", "festive"]
    season: Literal["summer", "winter", "monsoon", "all"]


TAG_PROMPT = """You are a fashion cataloguer tagging ONE clothing item for a personal wardrobe app.
The photo was taken at home, so lighting may be warm or dim. Judge the garment's true colour as it would look in daylight.
If the photo shows several items, tag only the largest, most central one. Ignore the background, hangers, hands and people.

name: 2-5 words in the form [colour] [key detail or fabric] [item type].
Examples: 'Dark brown padded blouson', 'Navy checked cotton shirt', 'Maroon embroidered kurta'.

color: the main colour including its shade, lowercase. Examples: 'dark brown', 'light blue', 'off-white', 'olive', 'maroon'.
If the item is patterned, give the base colour.

pattern: one of plain, striped, checked, printed, graphic, embroidered, floral, textured.

category:
- top: t-shirts, shirts, polos, sweaters, hoodies
- bottom: jeans, trousers, chinos, shorts, skirts
- outerwear: jackets, blousons, blazers, coats, shrugs
- ethnic: kurtas, sherwanis, sarees, lehengas, salwar sets, nehru jackets
- dress, footwear, accessory: as named

formality:
- casual: t-shirts, hoodies, jeans, sneakers; everyday college wear
- smart-casual: polos, collared shirts, chinos, neat jackets such as blousons; fine for a cafe, presentation or relaxed office
- formal: formal shirts, suit trousers, blazers, leather formal shoes; interviews and offices
- festive: ethnic or embellished wear for weddings, pujas and fests

season:
- summer: light, thin fabrics such as linen or light cotton
- winter: padded, wool, fleece or other heavy fabrics
- monsoon: quick-dry or water-resistant items, sandals and floaters
- all: medium-weight items wearable most of the year

If unsure between two options, choose the one most people would pick for everyday use."""


def prepare_image(path):
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    img = img.convert("RGB")
    img.thumbnail((1024, 1024))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=90)
    return img, buffer.getvalue()


def tag_photo(image_bytes):
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=ItemTags,
        temperature=0.2,
    )
    contents = [
        types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
        TAG_PROMPT,
    ]
    return generate_with_fallback(contents, config).parsed


def make_clean_image(img, out_path):
    if not HAS_REMBG:
        photo = ImageEnhance.Color(img.convert("RGB")).enhance(1.04)
        photo.thumbnail((int(CANVAS[0] * 0.82), int(CANVAS[1] * 0.82)))
        canvas = Image.new("RGB", CANVAS, STUDIO_BG)
        x = (CANVAS[0] - photo.width) // 2
        y = (CANVAS[1] - photo.height) // 2
        canvas.paste(photo, (x, y))
        canvas.save(out_path, "JPEG", quality=92)
        return

    cutout = remove(img, session=get_rembg_session(), post_process_mask=True)

    alpha = cutout.split()[3]
    alpha = alpha.point(lambda a: 255 if a > 140 else 0)
    alpha = alpha.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    alpha = alpha.filter(ImageFilter.GaussianBlur(1))
    cutout.putalpha(alpha)

    bbox = alpha.getbbox()
    if bbox:
        cutout = cutout.crop(bbox)

    alpha = cutout.split()[3]
    rgb = ImageEnhance.Color(cutout.convert("RGB")).enhance(1.05)
    rgb = ImageEnhance.Brightness(rgb).enhance(BRIGHTNESS)
    cutout = rgb.convert("RGBA")
    cutout.putalpha(alpha)

    cutout.thumbnail((int(CANVAS[0] * 0.8), int(CANVAS[1] * 0.8)))

    canvas = Image.new("RGB", CANVAS, STUDIO_BG)
    x = (CANVAS[0] - cutout.width) // 2
    y = (CANVAS[1] - cutout.height) // 2

    shadow = Image.new("RGBA", cutout.size, (0, 0, 0, 0))
    shadow.putalpha(cutout.split()[3].point(lambda a: int(a * 0.35)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(12))
    canvas.paste(shadow, (x + 12, y + 16), shadow)

    canvas.paste(cutout, (x, y), cutout)
    canvas.save(out_path, "JPEG", quality=92)


def main():
    for folder in (INBOX, ORIGINALS, CLEAN, PREVIEW):
        folder.mkdir(parents=True, exist_ok=True)

    photos = [p for p in INBOX.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    if not photos:
        print("No photos found in photos/inbox")
        return

    for path in photos:
        print(f"\n=== {path.name} ===")
        img, image_bytes = prepare_image(path)

        print("Creating catalogue image...")
        studio_path = PREVIEW / f"{path.stem}_studio.jpg"
        make_clean_image(img, studio_path)
        Image.open(studio_path).show()

        tags = tag_photo(image_bytes)
        if tags is None:
            print(f"Skipped. Catalogue image kept at {studio_path}")
            continue

        try:
            item_id = add_item(
                USER_ID, tags.name, tags.category, tags.color.lower(),
                tags.pattern, tags.formality, tags.season,
            )
        except sqlite3.IntegrityError as e:
            print(f"Not saved, invalid value: {e}")
            continue

        shutil.move(path, ORIGINALS / f"item_{item_id}{path.suffix.lower()}")
        clean_path = CLEAN / f"item_{item_id}.jpg"
        shutil.move(studio_path, clean_path)
        update_photo_path(item_id, clean_path.as_posix())
        print(f"Saved as item {item_id} -> {clean_path}")