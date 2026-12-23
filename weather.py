import json
import time
import urllib.request

DELHI_LAT = 28.6139
DELHI_LON = 77.2090
CACHE_TTL_SECONDS = 900  # 15 minutes

_cache = {"value": None, "expires_at": 0.0}

WMO_CONDITIONS = {
    0: "clear",
    1: "mostly clear",
    2: "partly cloudy",
    3: "cloudy",
    45: "foggy",
    48: "foggy",
    51: "light drizzle",
    53: "drizzle",
    55: "drizzle",
    61: "light rain",
    63: "rainy",
    65: "heavy rain",
    80: "rain showers",
    81: "rain showers",
    82: "heavy rain",
    95: "thunderstorm",
    96: "thunderstorm",
    99: "thunderstorm",
}


def _fetch_json(url, timeout=8):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SmartWardrobeApp/1.0 (https://github.com)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _temp_label(temp_c):
    if temp_c >= 33:
        return "hot"
    if temp_c >= 25:
        return "warm"
    if temp_c >= 16:
        return "pleasant"
    return "cool"


def _from_open_meteo():
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={DELHI_LAT}&longitude={DELHI_LON}"
        f"&current=temperature_2m,relative_humidity_2m,weather_code"
        f"&timezone=Asia%2FKolkata"
    )
    data = _fetch_json(url)
    cur = data["current"]
    temp = round(float(cur["temperature_2m"]))
    humidity = int(cur.get("relative_humidity_2m", 0))
    cond = WMO_CONDITIONS.get(int(cur.get("weather_code", 0)), "clear")
    feel = _temp_label(temp)
    if humidity >= 75 and temp >= 25:
        feel = f"{feel} and humid"
    return f"{temp}°C, {feel}, {cond}"


def _from_wttr():
    data = _fetch_json("https://wttr.in/Delhi?format=j1")
    cur = data["current_condition"][0]
    temp = int(cur["temp_C"])
    desc = cur["weatherDesc"][0]["value"].strip().lower()
    return f"{temp}°C, {_temp_label(temp)}, {desc}"


def get_weather(ask_user=True):
    now = time.time()
    if _cache["value"] and now < _cache["expires_at"]:
        return _cache["value"]

    for fetcher in (_from_open_meteo, _from_wttr):
        try:
            result = fetcher()
            _cache["value"] = result
            _cache["expires_at"] = now + CACHE_TTL_SECONDS
            return result
        except Exception:
            continue

    if ask_user:
        manual = input("Couldn't fetch weather. What's it like outside? ").strip()
        return manual or "weather unknown"
    return "weather unknown"