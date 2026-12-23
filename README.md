---
title: Smart Wardrobe Assistant
emoji: 👔
colorFrom: gray
colorTo: stone
sdk: docker
app_port: 7860
pinned: false
---

# Smart Wardrobe Assistant

An end-to-end AI wardrobe stylist built with **FastAPI**, **SQLite**, **Gemini (structured output + embeddings + vision)**, **rembg** studio cutouts, and deterministic rule validation.

## Local Run
```bash
pip install -r requirements.txt
uvicorn api:app --reload
```
Open `http://127.0.0.1:8000` in your browser.

## Environment Variables
Set `GEMINI_API_KEY` in `.env` locally, or under **Settings -> Variables and secrets** on Hugging Face Spaces.
Optional overrides: `GEMINI_MODEL`, `GEMINI_EMBED_MODEL`.
