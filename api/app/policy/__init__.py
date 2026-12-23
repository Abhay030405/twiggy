import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone

DIETS = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}
ALIASES = {
    "dairy": "milk lactose paneer dahi dairy ghee",
    "peanut": "peanuts peanut moongphali",
    "tree_nut": "tree_nut tree_nuts cashew almond kaju badam badaam",
    "shellfish": "prawn prawns crab shellfish jhinga",
    "egg": "eggs egg",
    "gluten": "wheat gluten maida atta",
    "soy": "soy soya",
    "fish": "fish",
}


# Fold only policy/search text. Opaque IDs, credentials and consent stay exact.
LOOKALIKES = str.maketrans("аеіорсхујкмтναιεοτρ", "aeiopcxyjkmtvaieotp")


def clean_text(value):
    text = unicodedata.normalize("NFKC", value)
    return "".join(
        c
        for c in text
        if unicodedata.category(c) != "Cf" and c not in "\ufe0f\ufe0e\u034f"
    )


def match_text(value):
    return clean_text(value).casefold().translate(LOOKALIKES)


def normalize(values):
    result = set()
    for value in values:
        word = (
            match_text(value)
            .strip()
            .replace("-", "_")
            .replace(" ", "_")
            .removesuffix("_free")
        )
        if word in ("nuts", "nut"):
            result.update(("peanut", "tree_nut"))
        elif word == "seafood":
            result.update(("shellfish", "fish"))
        else:
            tag = next((k for k, v in ALIASES.items() if word in v.split()), None)
            if not tag:
                raise ValueError("Unknown allergen: " + word)
            result.add(tag)
    return sorted(result)


def violations(profile, dish, restaurant):
    reasons = []
    if profile["city"] != restaurant["city"]:
        reasons.append("OUTSIDE_CITY")
    if not restaurant["is_open"]:
        reasons.append("CLOSED")
    elif os.getenv("ENFORCE_HOURS", "false").lower() == "true":
        start, end = restaurant["open_hours"].split("-")
        current = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime(
            "%H:%M"
        )
        opened = (
            start <= current < end if start < end else current >= start or current < end
        )
        if not opened:
            reasons.append("CLOSED")
    for diet in {profile["diet"], profile.get("request_diet", "nonveg")}:
        if dish["veg_type"] not in DIETS[diet] or (
            diet == "jain" and not dish["jain_friendly"]
        ):
            reasons.append("DIET")
    blocked = set(profile["allergens"])
    reasons.extend(sorted(blocked.intersection(dish["allergens"])))
    if "fish" in blocked and re.search("fish|prawn|crab", dish["name"], re.I):
        reasons.append("fish (name match)")
    if dish["eta"] > profile.get("max_eta", 999) or dish["spice_level"] < profile.get(
        "min_spice", 0
    ):
        reasons.append("PREFERENCE")
    return reasons
