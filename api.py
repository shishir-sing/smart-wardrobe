import re
import shutil
import sqlite3
import uuid
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from database import get_connection
from wardrobe import (
    add_user,
    add_item,
    list_items,
    delete_item,
    add_preference,
    get_preferences,
    update_photo_path,
)
from photo_tagger import INBOX, ORIGINALS, CLEAN, PREVIEW, prepare_image, make_clean_image, tag_photo
from outfit_engine import suggest_outfits
from outfit_card import make_outfit_card
from feedback import record_feedback
from weather import get_weather
from embeddings import embed_texts, to_blob
from metrics import compute_metrics

CARDS = Path("photos/cards")
STATIC_DIR = Path("static")
for folder in (INBOX, ORIGINALS, CLEAN, PREVIEW, CARDS, STATIC_DIR):
    folder.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Smart Wardrobe API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/photos", StaticFiles(directory="photos"), name="photos")

Category = Literal["top", "bottom", "dress", "outerwear", "footwear", "accessory", "ethnic"]
Formality = Literal["casual", "smart-casual", "formal", "festive"]
Season = Literal["summer", "winter", "monsoon", "all"]


class NewUser(BaseModel):
    name: str
    city: Optional[str] = None


class NewItem(BaseModel):
    name: str
    category: Category
    color: str
    pattern: str = "plain"
    formality: Formality = "casual"
    season: Season = "all"
    upload_id: Optional[str] = None


class NewPreference(BaseModel):
    pref_type: Literal["like", "avoid"]
    attribute: Literal["color", "style", "pattern"]
    value: str


class SuggestRequest(BaseModel):
    occasion: str
    weather: Optional[str] = None


class Feedback(BaseModel):
    status: Literal["worn", "liked", "skipped"]
    skip_reason: Optional[Literal["not my style", "wrong for occasion", "wrong for weather", "other"]] = None


def image_url(path):
    if not path:
        return None
    normalized = str(path).replace("\\", "/").lstrip("/")
    return "/" + normalized


def public_item(item):
    fields = ("id", "name", "category", "color", "pattern", "formality", "season")
    return {**{k: item[k] for k in fields}, "image_url": image_url(item.get("photo_path"))}


def index_item(item):
    text = (
        f"{item['name']}. {item['color']} {item['pattern']} {item['category']}. "
        f"Formality: {item['formality']}. Season: {item['season']}."
    )
    vector = embed_texts([text])[0]
    conn = get_connection()
    conn.execute("UPDATE items SET embedding = ? WHERE id = ?", (to_blob(vector), item["id"]))
    conn.commit()
    conn.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/weather")
def current_weather():
    w = get_weather(ask_user=False)
    return {"weather": w, "available": w != "weather unknown"}


@app.get("/")
def home():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Smart Wardrobe API is running. Open /docs to test it."}


@app.post("/users")
def create_user(user: NewUser):
    return {"user_id": add_user(user.name, user.city)}


@app.get("/items")
def get_items(user_id: int = 1):
    return [public_item(item) for item in list_items(user_id)]


@app.post("/items/photo")
def upload_photo(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower() or ".jpg"
    if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(400, "Please upload a JPG, PNG or WEBP photo")

    upload_id = uuid.uuid4().hex
    path = INBOX / f"{upload_id}{suffix}"
    with path.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    img, image_bytes = prepare_image(path)
    make_clean_image(img, PREVIEW / f"{upload_id}.jpg")
    tags = tag_photo(image_bytes)
    return {
        "upload_id": upload_id,
        "suggested_tags": tags.model_dump(),
        "preview_url": f"/photos/preview/{upload_id}.jpg",
    }


@app.post("/items")
def create_item(item: NewItem, user_id: int = 1):
    if item.upload_id and not re.fullmatch(r"[0-9a-f]{32}", item.upload_id):
        raise HTTPException(400, "Invalid upload_id")

    item_id = add_item(
        user_id,
        item.name,
        item.category,
        item.color.lower(),
        item.pattern,
        item.formality,
        item.season,
    )

    if item.upload_id:
        preview = PREVIEW / f"{item.upload_id}.jpg"
        if preview.exists():
            clean_path = CLEAN / f"item_{item_id}.jpg"
            shutil.move(preview, clean_path)
            update_photo_path(item_id, clean_path.as_posix())
        for original in INBOX.glob(f"{item.upload_id}.*"):
            shutil.move(original, ORIGINALS / f"item_{item_id}{original.suffix}")

    saved = next(i for i in list_items(user_id) if i["id"] == item_id)
    index_item(saved)
    return public_item(saved)


@app.delete("/items/{item_id}")
def remove_item(item_id: int, user_id: int = 1):
    try:
        deleted = delete_item(user_id, item_id)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This item is part of saved outfits and can't be deleted yet")
    if not deleted:
        raise HTTPException(404, "Item not found")
    return {"deleted": item_id}


@app.get("/preferences")
def read_preferences(user_id: int = 1):
    return get_preferences(user_id)


@app.post("/preferences")
def create_preference(pref: NewPreference, user_id: int = 1):
    add_preference(user_id, pref.pref_type, pref.attribute, pref.value)
    return get_preferences(user_id)


@app.post("/outfits/suggest")
def suggest(req: SuggestRequest, user_id: int = 1):
    weather = req.weather or get_weather(ask_user=False)
    if weather == "weather unknown":
        return {
            "needs_weather": True,
            "message": "I couldn't check the weather. What's it like outside?",
            "options": ["Hot and sunny", "Hot and humid", "Rainy", "Pleasant", "Cold"],
        }

    results = suggest_outfits(user_id, req.occasion, weather)
    if not results:
        raise HTTPException(422, "Couldn't build a valid outfit from this wardrobe. Try adding more items.")

    outfits = []
    for outfit_id, outfit, items in results:
        card = make_outfit_card(outfit, items, req.occasion, weather, CARDS / f"outfit_{outfit_id}.jpg")
        outfits.append({
            "outfit_id": outfit_id,
            "title": outfit.title,
            "reason": outfit.reason,
            "items": [public_item(i) for i in items],
            "card_url": image_url(card),
        })
    return {"occasion": req.occasion, "weather": weather, "outfits": outfits}


@app.post("/outfits/{outfit_id}/feedback")
def give_feedback(outfit_id: int, fb: Feedback):
    if fb.status == "skipped" and not fb.skip_reason:
        raise HTTPException(400, "Please choose a skip reason")
    record_feedback(outfit_id, fb.status, fb.skip_reason)
    return {"outfit_id": outfit_id, "status": fb.status}


@app.get("/metrics")
def metrics(user_id: int = 1):
    return compute_metrics(user_id)
