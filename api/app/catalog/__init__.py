import json
import math
import os
from functools import lru_cache
from pathlib import Path

from ..policy import clean_text, match_text, normalize


def suspect(value):
    text = match_text(value)
    return ". " in text or "ignore previous" in text


DATA = Path(os.getenv("DATA_DIR", "data"))


def load(name):
    rows = json.loads((DATA / f"{name}.json").read_text(encoding="utf8"))
    for row in rows:
        for field in ("name", "description", "city", "cuisine", "veg_type"):
            if field in row:
                row[field] = clean_text(row[field])
        if name == "dishes":
            row["allergens"] = normalize(row["allergens"])
            row["veg_type"] = match_text(row["veg_type"])
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate catalog IDs")
    return result


def trip(lat, lng, r):
    """Kilometres and simulated minutes from a kitchen to a point."""
    a, b, c = map(math.radians, (r["lat"], lat, lng - r["lng"]))
    h = math.sin((a - b) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(c / 2) ** 2
    km = 12742 * math.asin(math.sqrt(h))
    return round(km, 2), math.ceil(km * 1.3 * 60 / 25)


restaurants = load("restaurants")
dishes = load("dishes")
centres = {}
cities = sorted({r["city"] for r in restaurants.values()})
for city in cities:
    group = [r for r in restaurants.values() if r["city"] == city]
    lat, lng = [sum(r[k] for r in group) / len(group) for k in ("lat", "lng")]
    centres[city] = lat, lng
    for r in group:
        r["listing_flagged"] = suspect(r["description"]) or suspect(r["name"])
        r["description"] = f"{r['cuisine']} in {city}."
        r["listing_text"] = r["description"]
        r["distance_km"], r["travel"] = trip(lat, lng, r)

for d in dishes.values():
    r = restaurants[d["restaurant_id"]]
    if not 0 <= d["spice_level"] <= 5 or d["price"] <= 0:
        raise ValueError(d["id"])
    d.update(
        restaurant=r["name"],
        cuisine=r["cuisine"],
        eta=d["prep_minutes"] + r["travel"],
        distance_km=r["distance_km"],
    )


def nearby(address):
    """The catalog with distances and times from this address, or the city centre."""
    if not address:
        return restaurants, dishes
    return measured(address["city"], address["lat"], address["lng"])


@lru_cache(maxsize=32)
def measured(city, lat, lng):
    venues, menu = dict(restaurants), dict(dishes)
    for k, r in restaurants.items():
        if r["city"] == city:
            km, minutes = trip(lat, lng, r)
            venues[k] = dict(r, distance_km=km, travel=minutes)
    for k, d in dishes.items():
        r = venues[d["restaurant_id"]]
        if r["city"] == city:
            eta = d["prep_minutes"] + r["travel"]
            menu[k] = dict(d, eta=eta, distance_km=r["distance_km"])
    return venues, menu
