"""The model adapter, checked against a fake gateway. No test makes a paid call."""

import asyncio
import json
import logging

import httpx
import pytest

from api.app.agent import provider

ANSWER = dict(
    dish="Rasmalai",
    quantity=1,
    max_total=None,
    max_minutes=None,
    diet=None,
    spice=None,
    exclude=["peanut"],
    clarify=False,
)


@pytest.fixture
def gateway(monkeypatch):
    seen = []

    def use(handler):
        def respond(request):
            seen.append(request)
            return handler(request)

        fake = httpx.Client(transport=httpx.MockTransport(respond))
        monkeypatch.setattr(provider, "client", lambda: fake)
        return seen

    monkeypatch.setenv("LLM_BASE_URL", "https://gateway.example/")
    monkeypatch.setenv("LLM_MODEL", "some-model")
    monkeypatch.setenv("PROVIDER_KEY", "private-key")
    monkeypatch.delenv("PROVIDER_KEY_FILE", raising=False)
    return use


def said(content):
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def read(text="kuch meetha"):
    return asyncio.run(provider.interpret(text))


def test_request_is_strict_and_answer_is_typed(gateway):
    seen = gateway(lambda r: said(ANSWER))
    assert read().exclude == ["peanut"]
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://gateway.example/chat/completions"
    # Current Claude models reject sampling settings.
    assert not {"temperature", "top_p", "tools"} & set(body)
    shape = body["response_format"]["json_schema"]
    assert shape["strict"] and not shape["schema"]["additionalProperties"]
    assert set(shape["schema"]["required"]) == set(provider.Interpretation.model_fields)


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(401),
        httpx.Response(429),
        httpx.Response(500),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        said("sorry, I can't"),
        said({**ANSWER, "max_total": -5}),
        said({**ANSWER, "diet": "keto"}),
    ],
)
def test_bad_answers_fall_back_to_the_rules(gateway, caplog, answer):
    gateway(lambda r: answer)
    with caplog.at_level(logging.WARNING):
        assert read("my private message") is None
    assert "private" not in caplog.text


def test_timeout_falls_back_to_the_rules(gateway):
    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    gateway(slow)
    assert read() is None


def test_no_key_means_no_call(gateway, monkeypatch):
    seen = gateway(lambda r: said(ANSWER))
    monkeypatch.setenv("PROVIDER_KEY", "")
    assert read() is None and not seen


def test_model_can_add_a_restriction_but_not_remove_one(gateway, user):
    gateway(lambda r: said({**ANSWER, "exclude": [], "dish": "dessert"}))
    _, call, chat = user(allergens=["peanut"])
    table = chat("kuch meetha, no dairy", suggest=True)["table"]
    for option in filter(None, [table["pick"], *table["others"]]):
        assert not {"peanut", "dairy"} & set(option["dish"]["allergens"])
    assert set(call("state", "GET")["profile"]["allergens"]) == {"peanut", "dairy"}


def test_model_reads_what_the_rules_misread(gateway, user):
    gateway(lambda r: said({**ANSWER, "dish": "Idli Sambar", "exclude": []}))
    _, call, chat = user()
    r = chat("anything but dosa, no rush", suggest=True)
    assert "idli" in r["table"]["pick"]["dish"]["name"].lower()
    assert not call("cart", "GET")["lines"]


def test_edits_do_not_wait_for_the_model_to_understand_them(gateway, user):
    gateway(lambda r: said({**ANSWER, "dish": "dosa", "exclude": []}))
    _, call, chat = user()
    assert chat("dosa")["action"] == "preview"
    gateway(lambda r: said({**ANSWER, "dish": "", "exclude": [], "clarify": True}))
    assert chat("ek aur")["action"] == "preview"
    assert call("cart", "GET")["lines"][0]["quantity"] == 2


def test_model_cannot_widen_a_diet(gateway, user):
    gateway(lambda r: said({**ANSWER, "dish": "dosa", "exclude": [], "diet": "nonveg"}))
    _, call, chat = user()
    chat("veg dosa")
    chat("make it two")
    assert call("state", "GET")["profile"]["request_diet"] == "veg"


def test_no_meat_but_eggs_is_kept(gateway, user):
    answer = {**ANSWER, "dish": "South Indian", "exclude": [], "diet": "eggetarian"}
    gateway(lambda r: said(answer))
    _, _, chat = user()
    table = chat("south indian, eggs ok but no meat", suggest=True)["table"]
    assert table["pick"]["dish"]["veg_type"] != "nonveg"
    assert "No meat or fish" in table["asks"]


def test_an_impossible_amount_keeps_the_allergy(gateway, user):
    gateway(lambda r: said({**ANSWER, "dish": "dosa", "quantity": 25}))
    _, call, chat = user()
    assert chat("25 dosas, groundnuts make me ill")["action"] == "clarify"
    assert call("state", "GET")["profile"]["allergens"] == ["peanut"]
    assert not call("cart", "GET")["lines"]


def test_nahi_inside_a_request_is_a_limit_not_a_refusal(user):
    """No model here. The rules must get these right alone."""
    _, call, chat = user()
    r = chat("roll chahiye chicken wala, 200 se zyada nahi", suggest=True)
    assert r["table"]["pick"]["dish"]["price"] <= 200
    for suggest in (True, False):
        _, call, chat = user()
        chat("mujhe kuch dessert chahiye, peanut nahi chahiye", suggest=suggest)
        assert call("state", "GET")["profile"]["allergens"] == ["peanut"]
        assert all("peanut" not in d["allergens"] for d in call("cart", "GET")["lines"])
        # An ingredient the rules cannot read must be asked about, not ignored.
        r = chat("mujhe dosa chahiye par moongfalli nahi chahiye", suggest=suggest)
        assert r["action"] == "clarify"
    for text in ("nahi", "nahi bhai rehne do", "abhi ke liye order mat karo please"):
        assert not chat(text, suggest=True).get("table")


def test_no_desserts_is_not_a_sweet_tooth(gateway, user):
    gateway(lambda r: said({**ANSWER, "dish": "", "exclude": []}))
    _, _, chat = user()
    table = chat("something light, no desserts", suggest=True)["table"]
    assert "Something sweet" not in table["asks"]
