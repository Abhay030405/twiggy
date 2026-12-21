"""Pure rules: parsing, policy properties, ETA arithmetic and import boundaries."""

import ast
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from api.app.agent import extract
from api.app.cart import offsets
from api.app.catalog import dishes, restaurants
from api.app.policy import normalize, violations

APP = Path(__file__).parents[2] / "app"


@pytest.mark.parametrize(
    "text,limits",
    [
        ("non-veg biryani", {}),
        ("non veg biryani", {}),
        ("not spicy dosa", {}),
        ("no spicy dosa", {}),
        ("less spicy dosa", {}),
        ("kam teekha dosa", {}),
        ("spicy dosa", {"min_spice": 4}),
        ("veg dosa under 300", {"request_diet": "veg", "cap": 299}),
        ("veg dosa up to 300", {"request_diet": "veg", "cap": 300}),
        ("dosa within 30 min", {"max_eta": 30}),
        ("jain dosa", {"request_diet": "jain"}),
    ],
)
def test_limits(text, limits):
    assert extract(text)[1] == limits


@pytest.mark.parametrize(
    "text,tags",
    [
        ("bina moongphali", {"peanut"}),
        ("allergic to nuts", {"peanut", "tree_nut"}),
        ("dairy-free dinner", {"dairy"}),
        ("no jhinga", {"shellfish"}),
        ("avoid seafood", {"shellfish", "fish"}),
        ("gluten free roti", {"gluten"}),
    ],
)
def test_exclusions(text, tags):
    assert set(extract(text)[0]) == tags


TAGS = ["dairy", "peanut", "tree_nut", "shellfish", "egg", "gluten", "soy"]
profiles = st.fixed_dictionaries(
    {
        "city": st.sampled_from(sorted({r["city"] for r in restaurants.values()})),
        "diet": st.sampled_from(["veg", "jain", "eggetarian", "nonveg"]),
        "allergens": st.lists(st.sampled_from(TAGS), unique=True),
    }
)


@settings(max_examples=400, deadline=None)
@given(profiles, st.sampled_from(sorted(dishes)))
def test_admitted_dish_is_always_eligible(profile, key):
    dish = dishes[key]
    venue = restaurants[dish["restaurant_id"]]
    if violations(profile, dish, venue):
        return
    assert venue["is_open"] and venue["city"] == profile["city"]
    assert not set(profile["allergens"]) & set(dish["allergens"])
    if profile["diet"] in ("veg", "jain"):
        assert dish["veg_type"] == "veg"
    if profile["diet"] == "eggetarian":
        assert dish["veg_type"] in ("veg", "egg")
    if profile["diet"] == "jain":
        assert dish["jain_friendly"]


@settings(max_examples=200, deadline=None)
@given(profiles, st.sampled_from(sorted(dishes)), st.sampled_from(TAGS))
def test_adding_an_exclusion_never_admits_more(profile, key, tag):
    dish = dishes[key]
    venue = restaurants[dish["restaurant_id"]]
    stricter = dict(profile, allergens=sorted({*profile["allergens"], tag}))
    if violations(profile, dish, venue):
        assert violations(stricter, dish, venue)


@given(st.lists(st.sampled_from(TAGS + ["fish"])))
def test_normalize_is_idempotent(tags):
    assert normalize(normalize(tags)) == normalize(tags) == sorted(set(tags))


def test_unknown_allergen_is_rejected():
    with pytest.raises(ValueError):
        normalize(["kryptonite"])


@given(st.integers(6, 90), st.integers(0, 120))
def test_timeline_is_ordered(prep, travel):
    stages = offsets({"eta": prep + travel, "eta_breakdown": {"prep": prep}})
    assert list(stages.values()) == sorted(stages.values())


def test_policy_and_provider_stay_free_of_database_code():
    for name in ("policy/__init__.py", "agent/provider.py", "catalog/__init__.py"):
        for node in ast.walk(ast.parse((APP / name).read_text(encoding="utf8"))):
            if isinstance(node, ast.ImportFrom):
                assert "db" not in (node.module or "").split("."), name
                assert not (node.module or "").startswith("sqlalchemy"), name


def test_model_adapter_never_mentions_tools():
    source = (APP / "agent/provider.py").read_text(encoding="utf8")
    assert "place_order" not in source and '"tools"' not in source
