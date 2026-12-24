import hashlib
import hmac
import os
import re
import shutil
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from database import (
    DB_PATH,
    get_connection,
    migrate_feedback_events,
    record_system_event,
    seed_demo_wardrobe,
)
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
from strip_exif import strip_exif_image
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

migrate_feedback_events()
DEMO_USER_ID = seed_demo_wardrobe()

OWNER_COOKIE_NAME = "sw_owner"
OWNER_COOKIE_TTL = int(os.getenv("OWNER_COOKIE_TTL_SECONDS", "3600"))
SUGGEST_LIMIT_PER_IP_HOURLY = int(os.getenv("SUGGEST_RATE_LIMIT_PER_IP_HOURLY", "10"))
SUGGEST_DAILY_GLOBAL_CAP = int(os.getenv("SUGGEST_DAILY_GLOBAL_CAP", "100"))

_rate_lock = threading.Lock()
_ip_hits: dict[str, deque[float]] = defaultdict(deque)
_daily_state = {"day": "", "count": 0}

app = FastAPI(title="Smart Wardrobe API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/photos", StaticFiles(directory="photos"), name="photos")

Category = Literal["top", "bottom", "dress", "outerwear", "footwear", "accessory", "ethnic"]
Formality = Literal["casual", "smart-casual", "formal", "festive"]
Season = Literal["summer", "winter", "monsoon", "all"]


def _owner_passcode() -> str:
    return os.getenv("OWNER_PASSCODE", "")


def _signing_key() -> bytes:
    secret = os.getenv("OWNER_COOKIE_SECRET") or _owner_passcode()
    return hashlib.sha256(f"sw-owner-v1:{secret}".encode("utf-8")).digest()


def _make_owner_token(ttl: int = OWNER_COOKIE_TTL) -> str:
    exp = int(time.time()) + ttl
    sig = hmac.new(_signing_key(), str(exp).encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def is_owner_request(request: Request) -> bool:
    passcode = _owner_passcode()
    if not passcode:
        return False
    token = request.cookies.get(OWNER_COOKIE_NAME, "")
    if "." not in token:
        return False
    exp_str, sig = token.split(".", 1)
    if not exp_str.isdigit() or int(exp_str) <= int(time.time()):
        return False
    expected = hmac.new(_signing_key(), exp_str.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def require_owner(request: Request):
    if not is_owner_request(request):
        raise HTTPException(403, "Owner passcode required for this action")


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def check_suggest_rate_limit(request: Request):
    now = time.time()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ip = _client_ip(request)
    per_ip_limit = int(os.getenv("SUGGEST_RATE_LIMIT_PER_IP_HOURLY", str(SUGGEST_LIMIT_PER_IP_HOURLY)))
    daily_cap = int(os.getenv("SUGGEST_DAILY_GLOBAL_CAP", str(SUGGEST_DAILY_GLOBAL_CAP)))

    with _rate_lock:
        if _daily_state["day"] != today:
            _daily_state["day"] = today
            _daily_state["count"] = 0

        if _daily_state["count"] >= daily_cap:
            raise HTTPException(
                429,
                "The daily demo limit for outfit suggestions has been reached. Please check back tomorrow!",
            )

        hits = _ip_hits[ip]
        cutoff = now - 3600
        while hits and hits[0] < cutoff:
            hits.popleft()

        if len(hits) >= per_ip_limit:
            raise HTTPException(
                429,
                f"You've reached the hourly limit ({per_ip_limit} suggestions/hour) for this demo. Please try again later.",
            )

        hits.append(now)
        _daily_state["count"] += 1


class OwnerLogin(BaseModel):
    passcode: str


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
    user_id: Optional[int] = None


class SwapRequest(BaseModel):
    item_id: int
    current_item_ids: list[int] = []
    exclude_ids: list[int] = []
    user_id: int = 1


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


def ensure_user_embeddings(user_id: int):
    """Lazily embed any items missing embeddings (e.g., freshly seeded demo closet)."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, name, category, color, pattern, formality, season FROM items WHERE user_id = ? AND embedding IS NULL",
        (user_id,),
    ).fetchall()
    conn.close()
    if not rows:
        return
    texts = [
        f"{r['name']}. {r['color']} {r['pattern']} {r['category']}. Formality: {r['formality']}. Season: {r['season']}."
        for r in rows
    ]
    vectors = embed_texts(texts)
    conn = get_connection()
    for r, vec in zip(rows, vectors):
        conn.execute("UPDATE items SET embedding = ? WHERE id = ?", (to_blob(vec), r["id"]))
    conn.commit()
    conn.close()


def _violates_avoids(item: dict, avoids: list[dict]) -> bool:
    haystack = " ".join(
        str(item.get(k) or "").lower()
        for k in ("name", "color", "pattern", "formality", "category")
    )
    for pref in avoids:
        val = str(pref.get("value") or "").strip().lower()
        if val and val in haystack:
            return True
    return False


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/closets")
def get_closets():
    return {
        "owner_user_id": 1,
        "demo_user_id": DEMO_USER_ID,
        "closets": [
            {
                "id": 1,
                "label": "My Closet (Read-Only)",
                "badge": "Dogfooding",
                "description": "Shishir's real closet used for daily dogfooding. Read-only for visitors.",
            },
            {
                "id": DEMO_USER_ID,
                "label": "Seeded Demo Closet",
                "badge": "Sample Capsule",
                "description": "A 13-piece sample student/intern capsule wardrobe you can test freely.",
            },
        ],
    }


@app.get("/weather")
def current_weather():
    w = get_weather(ask_user=False)
    return {"weather": w, "available": w != "weather unknown"}


@app.get("/owner/status")
def owner_status(request: Request):
    return {"is_owner": is_owner_request(request)}


@app.post("/owner/login")
def owner_login(body: OwnerLogin, request: Request, response: Response):
    expected = _owner_passcode()
    if not expected or not hmac.compare_digest(body.passcode, expected):
        raise HTTPException(403, "Invalid owner passcode")
    secure = request.url.scheme == "https" or bool(os.getenv("RENDER"))
    response.set_cookie(
        key=OWNER_COOKIE_NAME,
        value=_make_owner_token(),
        max_age=OWNER_COOKIE_TTL,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )
    return {"is_owner": True}


@app.post("/owner/logout")
def owner_logout(response: Response):
    response.delete_cookie(key=OWNER_COOKIE_NAME, path="/")
    return {"is_owner": False}


@app.get("/export", dependencies=[Depends(require_owner)])
def export_database():
    db_file = Path(DB_PATH)
    if not db_file.exists():
        raise HTTPException(404, "Database file not found")
    return FileResponse(
        path=db_file,
        media_type="application/octet-stream",
        filename="wardrobe.db",
    )


@app.get("/")
def home():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Smart Wardrobe API is running. Open /docs to test it."}


@app.post("/users", dependencies=[Depends(require_owner)])
def create_user(user: NewUser):
    return {"user_id": add_user(user.name, user.city)}


@app.get("/items")
def get_items(user_id: int = 1):
    return [public_item(item) for item in list_items(user_id)]


@app.post("/items/photo", dependencies=[Depends(require_owner)])
def upload_photo(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower() or ".jpg"
    if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(400, "Please upload a JPG, PNG or WEBP photo")

    upload_id = uuid.uuid4().hex
    path = INBOX / f"{upload_id}{suffix}"
    with path.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    strip_exif_image(path)
    img, image_bytes = prepare_image(path)
    make_clean_image(img, PREVIEW / f"{upload_id}.jpg")
    tags = tag_photo(image_bytes)
    return {
        "upload_id": upload_id,
        "suggested_tags": tags.model_dump(),
        "preview_url": f"/photos/preview/{upload_id}.jpg",
    }


@app.post("/items", dependencies=[Depends(require_owner)])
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


@app.delete("/items/{item_id}", dependencies=[Depends(require_owner)])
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


@app.post("/preferences", dependencies=[Depends(require_owner)])
def create_preference(pref: NewPreference, user_id: int = 1):
    add_preference(user_id, pref.pref_type, pref.attribute, pref.value)
    return get_preferences(user_id)


@app.post("/outfits/suggest")
def suggest(req: SuggestRequest, request: Request, user_id: int = 1):
    check_suggest_rate_limit(request)
    target_user_id = req.user_id or user_id
    ensure_user_embeddings(target_user_id)

    weather = req.weather or get_weather(ask_user=False)
    if weather == "weather unknown":
        record_system_event("fallback_trigger", "weather_manual_prompt", target_user_id)
        return {
            "needs_weather": True,
            "message": "I couldn't check the weather. What's it like outside?",
            "options": ["Hot and sunny", "Hot and humid", "Rainy", "Pleasant", "Cold"],
        }

    results = suggest_outfits(target_user_id, req.occasion, weather)
    if not results:
        record_system_event("validator_block", f"all_candidates_rejected:{req.occasion}", target_user_id)
        raise HTTPException(422, "Couldn't build a valid outfit from this wardrobe. Try adding more items.")

    if len(results) < 3:
        record_system_event("validator_block", f"partial_filter:{3 - len(results)}_dropped", target_user_id)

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
    return {"occasion": req.occasion, "weather": weather, "user_id": target_user_id, "outfits": outfits}


@app.post("/outfits/{outfit_id}/swap")
def swap_outfit_item(outfit_id: int, req: SwapRequest):
    items = list_items(req.user_id)
    by_id = {i["id"]: i for i in items}
    target = by_id.get(req.item_id)
    if not target:
        raise HTTPException(404, "Item not found in this closet")

    prefs = get_preferences(req.user_id)
    avoids = [p for p in prefs if p.get("pref_type") == "avoid"]
    in_outfit = set(req.current_item_ids) | {req.item_id}
    recently_tried = set(req.exclude_ids)

    same_cat = [
        i for i in items
        if i["category"] == target["category"]
        and i["id"] not in in_outfit
        and not _violates_avoids(i, avoids)
    ]
    if not same_cat:
        raise HTTPException(404, f"No other {target['category']} available to swap in this closet.")

    fresh = [i for i in same_cat if i["id"] not in recently_tried]
    pool = fresh or same_cat

    def score(cand):
        return (
            1 if cand.get("formality") == target.get("formality") else 0,
            1 if cand.get("season") in (target.get("season"), "all") else 0,
        )

    pool.sort(key=score, reverse=True)
    replacement = pool[0]
    record_system_event("swap_item", f"outfit={outfit_id}:{req.item_id}->{replacement['id']}", req.user_id)
    return {
        "outfit_id": outfit_id,
        "replaced_item_id": req.item_id,
        "new_item": public_item(replacement),
    }


@app.post("/outfits/{outfit_id}/feedback")
def give_feedback(outfit_id: int, fb: Feedback, request: Request):
    if fb.status == "skipped" and not fb.skip_reason:
        raise HTTPException(400, "Please choose a skip reason")
    source = "owner" if is_owner_request(request) else "visitor"
    record_feedback(outfit_id, fb.status, fb.skip_reason, source=source)
    return {"outfit_id": outfit_id, "status": fb.status, "source": source}


@app.get("/metrics")
def metrics(user_id: int = 1, source: Literal["owner", "visitor"] = "owner"):
    return compute_metrics(user_id, source=source)
