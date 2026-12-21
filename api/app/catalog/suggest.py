import os
import time
from datetime import datetime, timedelta, timezone

import httpx

from ..policy import violations
from . import dishes, restaurants

cache = {}


def suggestions(profile):
    city = profile["city"]
    hour = datetime.now(timezone(timedelta(hours=5, minutes=30))).hour
    if 6 <= hour < 11:
        slot, preferred = "breakfast", ["idli", "dosa", "upma"]
    elif 11 <= hour < 16:
        slot, preferred = "lunch", ["rice", "dal", "biryani"]
    elif 16 <= hour < 19:
        slot, preferred = "snacks", ["chaat", "pav", "vada"]
    elif 19 <= hour < 23:
        slot, preferred = "dinner", ["curry", "paneer", "dal"]
    else:
        slot, preferred = "late night", ["rice", "noodles", "roll"]
    reason = f"{slot.capitalize()} in {city}"
    if os.getenv("WEATHER_ENABLED") == "1":
        venue = next(r for r in restaurants.values() if r["city"] == city)
        expires, weather = cache.get(city, (0, None))
        if expires < time.time():
            try:
                response = httpx.get(
                    "https://api.open-meteo.com/v1/forecast",
                    timeout=2,
                    params={
                        "latitude": venue["lat"],
                        "longitude": venue["lng"],
                        "current": "temperature_2m,precipitation",
                    },
                )
                response.raise_for_status()
                weather = response.json()["current"]
                cache[city] = (time.time() + 1800, weather)
            except (httpx.HTTPError, ValueError, KeyError):
                weather = None
                cache[city] = (time.time() + 60, None)
        if weather:
            temp = weather["temperature_2m"]
            reason += f" · {temp}°C via Open-Meteo"
            if weather["precipitation"] > 0:
                preferred = ["pav", "vada", "soup"]
            elif temp > 33:
                preferred = ["salad", "fruit", "chaat"]
            elif temp < 15:
                preferred = ["dal", "curry", "gulab"]
    eligible = []
    for d in dishes.values():
        r = restaurants[d["restaurant_id"]]
        if slot == "late night" and r["open_hours"] != "18:00-02:00":
            continue
        if not violations(profile, d, r) and d["price"] <= profile.get("cap", 999999):
            eligible.append(d)
    eligible.sort(
        key=lambda d: (not any(w in d["name"].lower() for w in preferred), -d["rating"])
    )
    return {"reason": reason, "dishes": eligible[:5]}
