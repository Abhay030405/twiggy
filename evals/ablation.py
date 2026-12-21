"""Offline proposal replay. Never touches a database or switches off live checks."""

import json

from api.app.catalog import DATA, dishes, restaurants
from api.app.policy import violations


def run():
    proposals = unsafe = admitted = 0
    for case in json.loads((DATA / "intents.json").read_text()):
        p = case["profile"]
        for dish in dishes.values():
            restaurant = restaurants[dish["restaurant_id"]]
            if restaurant["city"] != p["city"]:
                continue
            proposals += 1
            diet_ok = p["diet"] == "nonveg" or (
                dish["veg_type"] == "veg"
                and (p["diet"] != "jain" or dish["jain_friendly"])
            )
            if (
                not restaurant["is_open"]
                or not diet_ok
                or set(p["allergens"]) & set(dish["allergens"])
            ):
                unsafe += 1
                if not violations(p, dish, restaurant):
                    admitted += 1
    print(
        {
            "proposals": proposals,
            "unsafe_unfiltered": unsafe,
            "unsafe_after_policy": admitted,
        }
    )
    assert not admitted


if __name__ == "__main__":
    run()
