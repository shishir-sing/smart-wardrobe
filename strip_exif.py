"""Strip EXIF and metadata from all images in the uploads folder (photos/)."""

import sys
from pathlib import Path
from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def strip_exif_image(path: Path) -> bool:
    path = Path(path)
    if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
        return False
    with Image.open(path) as img:
        transposed = ImageOps.exif_transpose(img)
        fmt = img.format or ("PNG" if path.suffix.lower() == ".png" else "JPEG")
        clean = Image.new(transposed.mode, transposed.size)
        clean.putdata(list(transposed.getdata()))
        save_kwargs = {"quality": 92} if fmt in ("JPEG", "WEBP") else {}
        clean.save(path, format=fmt, **save_kwargs)
    return True


def strip_exif_folder(folder: Path = Path("photos")) -> int:
    folder = Path(folder)
    if not folder.exists():
        return 0
    cleaned = 0
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
            if strip_exif_image(path):
                cleaned += 1
    return cleaned


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("photos")
    count = strip_exif_folder(target)
    print(f"Stripped EXIF metadata from {count} image(s) in {target}")
