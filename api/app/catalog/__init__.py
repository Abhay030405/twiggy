import json
import math
import os
from pathlib import Path

DATA = Path(os.getenv("DATA_DIR", "data"))


def load(name):
    rows = json.loads((DATA / f"{name}.json").read_text(encoding="utf8"))
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate catalog IDs")
    return result


restaurants = load("restaurants")
dishes = load("dishes")
centres = {}
cities = sorted({r["city"] for r in restaurants.values()})
for city in cities:
    group = [r for r in restaurants.values() if r["city"] == city]
    lat, lng = [sum(r[k] for r in group) / len(group) for k in ("lat", "lng")]
    centres[city] = lat, lng
    for r in group:
        r["listing_flagged"] = len(r["description"].split(". ")) > 1
        r["description"] = f"{r['cuisine']} in {city}."
        a, b, c = map(math.radians, (r["lat"], lat, lng - r["lng"]))
        h = (
            math.sin((a - b) / 2) ** 2
            + math.cos(a) * math.cos(b) * math.sin(c / 2) ** 2
        )
        km = 12742 * math.asin(math.sqrt(h))
        r.update(distance_km=round(km, 2), travel=math.ceil(km * 1.3 * 60 / 25))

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
