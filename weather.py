import json
from urllib.request import urlopen

DELHI = (28.6139, 77.2090)


def get_weather(lat=DELHI[0], lon=DELHI[1], ask_user=True):
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,relative_humidity_2m,precipitation&timezone=auto"
    )
    try:
        with urlopen(url, timeout=6) as response:
            current = json.load(response)["current"]
        text = f"{current['temperature_2m']:.0f} C, humidity {current['relative_humidity_2m']}%"
        if current["precipitation"] > 0:
            text += ", raining"
        return text
    except Exception:
        if not ask_user:
            return "weather unknown"
        return input("Couldn't fetch the weather. Describe it (e.g. 'hot and humid, 32 C'): ")
