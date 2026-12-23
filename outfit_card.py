from pathlib import Path
from textwrap import wrap
from PIL import Image, ImageDraw, ImageFont

CARD_W, CARD_H = 1500, 1300
BG = (250, 250, 250)
INK = (30, 30, 30)
MUTED = (110, 110, 110)
LINE = (225, 225, 225)
TILE = (232, 233, 236)

BOLD_FONTS = (
    "arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
REGULAR_FONTS = (
    "arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)


def font(size, bold=False):
    candidates = BOLD_FONTS if bold else REGULAR_FONTS
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def resolve_photo_path(raw_path):
    if not raw_path:
        return None
    normalized = str(raw_path).replace("\\", "/").lstrip("/")
    p = Path(normalized)
    return p if p.exists() else None


def item_image(item, size):
    path = resolve_photo_path(item.get("photo_path"))
    if path:
        img = Image.open(path).convert("RGB")
        img.thumbnail(size)
        return img

    width = min(size[0], int(size[1] * 0.8))
    tile = Image.new("RGB", (width, size[1]), TILE)
    draw = ImageDraw.Draw(tile)
    draw.text(
        (width // 2, size[1] // 2 - 25),
        item["category"].upper(),
        font=font(max(14, size[1] // 12), True),
        fill=MUTED,
        anchor="mm",
    )
    y = size[1] // 2 + 10
    for line in wrap(item["name"], 16)[:3]:
        draw.text((width // 2, y), line, font=font(max(12, size[1] // 14)), fill=INK, anchor="mm")
        y += size[1] // 11
    return tile


def pick_main(items):
    by_category = {}
    for item in items:
        by_category.setdefault(item["category"], item)
    upper = by_category.get("dress") or by_category.get("ethnic") or by_category.get("top")
    bottom = None if "dress" in by_category else by_category.get("bottom")
    return [i for i in (upper, bottom, by_category.get("footwear")) if i]


def make_outfit_card(outfit, items, occasion, weather, out_path):
    card = Image.new("RGB", (CARD_W, CARD_H), BG)
    draw = ImageDraw.Draw(card)

    y = 40
    for item, slot_height in zip(pick_main(items), [420, 440, 200]):
        img = item_image(item, (760, slot_height))
        card.paste(img, (40 + (760 - img.width) // 2, y + (slot_height - img.height) // 2))
        y += slot_height

    draw.line([(830, 60), (830, 1040)], fill=LINE, width=2)

    y = 50
    for item in items[:5]:
        tile = item_image(item, (150, 190))
        card.paste(tile, (870 + (150 - tile.width) // 2, y))
        draw.text((1050, y + 60), item["category"].upper(), font=font(20, True), fill=MUTED)
        text_y = y + 90
        for line in wrap(item["name"], 22)[:2]:
            draw.text((1050, text_y), line, font=font(26), fill=INK)
            text_y += 32
        y += 200

    draw.line([(40, 1070), (CARD_W - 40, 1070)], fill=LINE, width=2)
    draw.text((40, 1095), outfit.title, font=font(40, True), fill=INK)
    text_y = 1150
    for line in wrap(outfit.reason, 95)[:2]:
        draw.text((40, text_y), line, font=font(26), fill=INK)
        text_y += 34
    draw.text((40, 1240), f"{occasion}  |  {weather}", font=font(22), fill=MUTED)

    card.save(out_path, "JPEG", quality=92)
    return out_path
