import os
from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
client = genai.Client(http_options=types.HttpOptions(timeout=60000))

FALLBACK_MODELS = list(dict.fromkeys([MODEL, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]))


def generate_with_fallback(contents, config):
    last_error = None
    for model in FALLBACK_MODELS:
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
            print(f"(answered by {model})")
            return response
        except errors.ServerError as e:
            print(f"{model} is busy (error {e.code}), trying the next model...")
            last_error = e
    raise last_error


def ask_gemini(prompt, system_instruction=None, temperature=0.7):
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
    )
    return generate_with_fallback(prompt, config).text