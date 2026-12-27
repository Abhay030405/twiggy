import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from time import monotonic
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)
from sqlalchemy import text

from . import assistants, audit, groups, oauth, voice
from .agent import Turn
from .agent.stream import handle
from .auth import Credentials, connected, cookie, login, personal, register, revoke
from .cart import cart, missing, release, status
from .catalog import centres, cities, nearby, restaurants, trip
from .db import (
    create,
    email_of,
    engine,
    owner_of,
    transact,
)
from .db import history as chat_history
from .events import listen, stream, tick
from .mcp_server import actor, http, server, tools
from .policy import match_text, normalize, violations
from .traffic import BodyLimit, throttle
from .traffic import limits as limits


@asynccontextmanager
async def lifespan(app):
    # Alembic owns schema creation. Fail before accepting requests if it hasn't run.
    ready()
    workers = [asyncio.create_task(listen()), asyncio.create_task(tick())]
    try:
        async with server.session_manager.run():
            yield
    finally:
        for worker in workers:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker


app = FastAPI(lifespan=lifespan)
app.include_router(voice.router)
access = logging.getLogger("uvicorn.error")
MAX_DISTANCE_KM = 20
public = {"/api/eval/token", "/api/session", "/api/cities", "/api/signup", "/api/login"}


Diet = Annotated[
    Literal["veg", "jain", "nonveg", "eggetarian"],
    BeforeValidator(lambda v: match_text(v) if isinstance(v, str) else v),
]


class Preferences(BaseModel):
    """Partial profile edit from the signed-in person, never from chat or tools."""

    city: str | None = None
    diet: Diet | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, gt=0)
    # True once the person has checked their diet and allergies.
    confirmed: bool | None = None


class Address(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    city: str
    line: str = Field(min_length=2, max_length=120)
    area: str = Field(min_length=2, max_length=80)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Profile(BaseModel):
    city: str = "Bengaluru"
    diet: Diet = "nonveg"
    allergens: list[str] = []
    budget: int = Field(default=500, gt=0)


def identity(request):
    header = request.headers.get("authorization", "")
    return header[7:] if header.startswith("Bearer ") else ""


@app.middleware("http")
async def authorize(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if path == "/mcp" or path.startswith("/api/"):
        token = identity(request)
        if path != "/mcp" and not token:
            token = request.cookies.get("twiggy", "")
            if (
                request.method not in {"GET", "HEAD"}
                and path != "/api/eval/token"
                and request.headers.get("x-twiggy") != "web"
            ):
                return JSONResponse({"detail": "Missing web header"}, 403)
        if path in public and request.method == "POST":
            if stop := throttle(
                request.client.host, path, 180 if path == "/api/eval/token" else 20
            ):
                return stop
        if path not in public:
            try:
                owner, guard = await asyncio.to_thread(assistants.session_guard, token)
                bucket = {"/api/chat": "messages", "/api/token": "tokens"}.get(
                    path, "voice" if path.startswith("/api/voice/") else "tools"
                )
                if (
                    request.method == "POST"
                    or path == "/mcp"
                    or path.startswith("/api/tools/")
                    or path in {"/api/cart", "/api/restaurants"}
                    or path.endswith("/menu")
                    or request.method in {"PATCH", "PUT", "DELETE"}
                ):
                    if stop := throttle(owner, bucket):
                        return stop
                kind = guard.get("kind", "assistant")
                if path == "/api/chat" and (
                    refusal := assistants.denied(guard, "chat")
                ):
                    await asyncio.to_thread(audit.refused, token, "chat", {}, refusal)
                    return JSONResponse(refusal, 403)
                if path == "/api/chat" and (stop := assistants.paused(guard)):
                    return JSONResponse(
                        stop,
                        429,
                        headers={
                            "Retry-After": str(
                                max(1, int(guard["paused_until"] - time.time()) + 1)
                            )
                        },
                    )
                if identity(request) and path.startswith(
                    ("/api/assistant/", "/api/voice", "/api/oauth/")
                ):
                    return JSONResponse({"detail": "Use a signed-in browser"}, 403)
                if not identity(request) and kind != "browser":
                    return JSONResponse({"detail": "Use a browser session"}, 401)
                if kind == "assistant" and path.startswith("/api/groups"):
                    return JSONResponse(
                        {"detail": "Manage group orders in the browser"}, 403
                    )
                if path == "/mcp" and request.method == "POST":
                    with suppress(ValueError):
                        packet = await request.json()
                        await asyncio.to_thread(assistants.advertise, token, packet)
            except HTTPException:
                # The challenge tells MCP clients such as claude.ai where to sign in.
                challenge = (
                    {"WWW-Authenticate": oauth.challenge_header(request)}
                    if path == "/mcp"
                    else None
                )
                return JSONResponse({"detail": "Sign in first"}, 401, headers=challenge)
        actor.set(token)
    started = monotonic()
    response = await call_next(request)
    if path.startswith("/api/") or path == "/mcp":
        # Route templates only. Raw paths, tokens and chat text stay out of logs.
        request_id = uuid.uuid4().hex[:12]
        response.headers["X-Request-ID"] = request_id
        route = getattr(request.scope.get("route"), "path", "") or "/mcp"
        access.info(
            "request=%s method=%s route=%s status=%s ms=%d",
            request_id,
            request.method,
            route,
            response.status_code,
            (monotonic() - started) * 1000,
        )
    if path.startswith("/api/") or path == "/mcp":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/readyz")
def ready():
    with engine.connect() as conn:
        conn.execute(text("SELECT audit_head FROM accounts LIMIT 0"))
        conn.execute(text("SELECT guard FROM sessions LIMIT 0"))
        conn.execute(text("SELECT approval FROM previews LIMIT 0"))
        conn.execute(text("SELECT event_seq, address, confirmed FROM accounts LIMIT 1"))
        conn.execute(
            text("SELECT conversation, fingerprint, checkpoint FROM turns LIMIT 0")
        )
    return health()


@app.get("/api/cities")
def locations():
    return cities


def validated(profile):
    try:
        profile.allergens = normalize(profile.allergens)
        profile.city = next(
            c for c in cities if c.lower() == match_text(profile.city).strip()
        )
    except (ValueError, StopIteration):
        raise HTTPException(422, "Check city and allergen names")
    return profile.model_dump()


@app.post("/api/eval/token")
@app.post("/api/session")
def signup(profile: Profile, request: Request, response: Response):
    guest = request.url.path == "/api/session"
    token = create(validated(profile), sandbox=not guest)
    if guest:
        return cookie(response, token)
    return {"token": token}


@app.post("/api/signup")
def new_member(
    credentials: Credentials, profile: Profile, request: Request, response: Response
):
    guest = request.cookies.get("twiggy")
    return cookie(response, register(credentials, validated(profile), guest))


@app.post("/api/login")
def sign_in(credentials: Credentials, request: Request, response: Response):
    token, left_out = login(credentials, request.cookies.get("twiggy"))
    return dict(cookie(response, token), left_out=left_out)


@app.post("/api/logout")
def sign_out(response: Response):
    revoke(actor.get())
    response.delete_cookie("twiggy")
    return {"signed_in": False}


@app.post("/api/token")
def new_token(
    request: Request, options: assistants.TokenOptions = assistants.TokenOptions()
):
    if identity(request):
        raise HTTPException(403)
    return {"token": personal(actor.get(), options)}


@app.get("/api/assistant/tokens")
def connections():
    return connected(actor.get())


@app.delete("/api/assistant/tokens/{ref}")
def disconnect(ref: str):
    return connected(actor.get(), ref)


def snapshot(s):
    latest = next(reversed(s["orders"].values()), None)
    basket = cart(s)
    return dict(
        cart=basket,
        address=s["address"],
        needs=missing(s),
        # Dishes added before the diet or allergies changed.
        conflicts=[
            d["id"]
            for d in basket["lines"]
            if violations(s["profile"], d, restaurants[d["restaurant_id"]])
        ],
        profile=s["profile"],
        quote=s["quote"],
        approval_pending=bool(s["approval"] and not s["approval"]["accepted"]),
        order=status(latest) if latest else None,
        # Every delivery from the latest checkout, the latest first.
        orders=[
            status(s["orders"][k])
            for k in [
                latest["order_id"],
                *(o["order_id"] for o in latest.get("also", [])),
            ]
        ]
        if latest
        else [],
        seq=s["seq"],
    )


def full_state(token):
    return dict(
        transact(token, snapshot, False),
        assistant_paused_until=assistants.pause_end(token),
        group=groups.current(token),
        email=email_of(token),
    )


@app.get("/api/state")
def state():
    return full_state(actor.get())


@app.get("/api/assistant/activity")
def activity(verify: bool = False):
    return audit.inspect(actor.get(), verify)


@app.put("/api/assistant/limits")
def set_limits(body: assistants.SpendingLimits, request: Request):
    if identity(request):
        raise HTTPException(403, "Use a signed-in browser")

    def apply(s):
        if not s["member"] or s["guard"].get("kind") != "browser":
            raise HTTPException(403, "Sign in before editing limits")
        s["profile"]["assistant_limits"] = body.model_dump()
        return body

    return transact(actor.get(), apply, effect="change_limits", arguments=body)


class Decision(BaseModel):
    confirmation_id: str
    accepted: bool = Field(strict=True)


@app.post("/api/assistant/decision")
def decide(body: Decision, request: Request):
    if identity(request):
        raise HTTPException(403, "Use a signed-in browser")
    return transact(
        actor.get(),
        lambda s: assistants.decide(s, body.confirmation_id, body.accepted),
        effect="approval",
        arguments=body,
    )


@app.patch("/api/profile")
def edit_profile(changes: Preferences, request: Request):
    if identity(request):
        raise HTTPException(403, "Edit preferences in the web app")
    wanted = {k: v for k, v in changes.model_dump().items() if v is not None}
    confirmed = wanted.pop("confirmed", None)

    def apply(s):
        old = s["profile"]
        kept = {k: old[k] for k in Profile.model_fields}
        clean = validated(Profile(**{**kept, **wanted}))
        if clean["city"] != old["city"]:
            s.update(cart={}, address=None)
        if confirmed is not None:
            s["confirmed"] = confirmed
        old.update(clean)
        release(old)
        s.update(version=s["version"] + 1, quote=None)
        return old

    return transact(actor.get(), apply, effect="update_profile", arguments=changes)


@app.put("/api/address")
def save_address(address: Address, request: Request):
    if identity(request):
        raise HTTPException(403, "Edit your address in the web app")
    place = address.model_dump()
    city = next((c for c in cities if c.lower() == place["city"].lower()), None)
    if not city:
        raise HTTPException(422, "Choose a city we deliver in")
    centre = dict(zip(("lat", "lng"), centres[city]))
    if trip(place["lat"], place["lng"], centre)[0] > MAX_DISTANCE_KM:
        raise HTTPException(422, f"That pin is too far from {city}. Move it closer.")

    def apply(s):
        if not s["member"]:
            return {"code": "SIGN_IN_REQUIRED"}
        if city != s["profile"]["city"]:
            s["cart"] = {}
            s["profile"]["city"] = city
        # Delivery times change with the address, so any held price is dropped.
        s.update(address=dict(place, city=city), version=s["version"] + 1, quote=None)
        return s["address"]

    return transact(actor.get(), apply, effect="save_address", arguments=place)


@app.get("/api/events")
async def events(request: Request):
    token = actor.get()
    owner = await asyncio.to_thread(owner_of, token)
    last = request.headers.get("last-event-id", "")
    cursor = int(last) if last.isascii() and last.isdigit() and len(last) < 19 else None
    return StreamingResponse(
        stream(token, owner, full_state, cursor),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/chat")
async def message(turn: Turn, request: Request):
    return await handle(
        app, actor.get(), turn, "text/event-stream" in request.headers.get("accept", "")
    )


@app.get("/api/chat/{conversation_id}")
def conversation(conversation_id: str):
    return {"replies": chat_history(actor.get(), conversation_id)}


@app.post("/api/groups")
def group_create(body: groups.Name):
    return groups.create(actor.get(), body.name)


@app.post("/api/groups/join")
def group_join(body: groups.Join):
    return groups.join(actor.get(), body.code, body.name)


@app.post("/api/groups/items")
def group_item(body: groups.Item):
    return groups.set_item(actor.get(), body.dish_id, body.quantity)


@app.post("/api/groups/lock")
def group_lock(body: groups.Lock):
    return groups.set_lock(actor.get(), body.locked)


@app.post("/api/groups/leave")
def group_leave():
    return groups.leave(actor.get())


@app.post("/api/groups/preview")
def group_preview():
    return groups.preview(actor.get())


@app.post("/api/groups/place")
def group_place(body: groups.Place):
    return groups.place(actor.get(), body.confirmation_id, body.acknowledge_high_value)


@app.get("/api/restaurants")
def search(
    query: str = "",
    city: str = "",
    cuisine: str = "",
    max_price: int = 999999,
    min_rating: float = 0,
    min_dish_rating: float = 0,
    max_eta_minutes: int = 999,
    spice_min: int = 0,
    spice_max: int = 5,
    diet: str = "nonveg",
    sort_by: str = "rating",
    limit: int = 12,
):
    return validated_command("search_restaurants", locals())


@app.get("/api/kitchens")
def kitchens():
    """Every kitchen in the caller's city, nearest first."""
    city, address = transact(
        actor.get(), lambda s: (s["profile"]["city"], s["address"]), False
    )
    rows = [r for r in nearby(address)[0].values() if r["city"] == city]
    rows.sort(key=lambda r: (not r["is_open"], r["distance_km"]))
    fields = "id", "name", "cuisine", "rating", "distance_km", "is_open", "open_hours"
    return {"kitchens": [{k: r[k] for k in fields} for r in rows]}


@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str):
    return validated_command("get_menu", locals())


@app.get("/api/cart")
def view_cart():
    return validated_command("view_cart", {})


@app.post("/api/cart/items")
def add(payload: dict):
    return validated_command("add_to_cart", payload)


@app.patch("/api/cart/items/{dish_id}")
def update_item(dish_id: str, payload: dict):
    return validated_command("update_cart_item", {**payload, "dish_id": dish_id})


@app.post("/api/previews")
def preview():
    return validated_command("preview_order", {})


@app.post("/api/orders")
def place(request: Request, payload: dict):
    return command("place_order", payload, request)


@app.get("/api/orders")
def history():
    """The caller's latest orders, newest first."""

    def recent(s):
        return [status(o) for o in reversed(s["orders"].values())][:20]

    return {"orders": transact(actor.get(), recent, False)}


@app.get("/api/orders/{order_id}")
def tracking(order_id: str):
    return validated_command(
        "track_order", {"order_id": "" if order_id == "latest" else order_id}
    )


@app.get("/api/orders/{order_id}/map")
def delivery_map(order_id: str):
    """Where a delivery starts and ends, and when the simulated rider travels."""
    o = transact(actor.get(), lambda s: s["orders"].get(order_id), False)
    if not o:
        raise HTTPException(404)
    o = status(o)
    venue = restaurants[o["lines"][0]["restaurant_id"]]
    return dict(
        order_id=o["order_id"],
        restaurant=venue["name"],
        kitchen=[venue["lat"], venue["lng"]],
        # The address at the time of the order, not the current one.
        home=o.get("home") or centres[venue["city"]],
        distance_km=o["eta_breakdown"]["distance_km"],
        leaves=o["timeline"]["OUT_FOR_DELIVERY"],
        arrives=o["timeline"]["DELIVERED"],
        cancelled=o["status"] == "CANCELLED",
    )


@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id: str, payload: dict):
    return validated_command("cancel_order", {**payload, "order_id": order_id})


@app.post("/api/tools/{name}")
def command(name: str, payload: dict, request: Request):
    if name not in tools:
        raise HTTPException(404)
    if name == "place_order" and not identity(request):
        raise HTTPException(403)
    return validated_command(name, payload)


def validated_command(name, payload):
    try:
        result = TypeAdapter(tools[name]).validate_python(payload)
        result.pop("_url_mode", None)
        return result
    except ValidationError as e:
        raise HTTPException(422, str(e))


if Path("web/out").is_dir():
    app.mount("/_next", StaticFiles(directory="web/out/_next"))
    if Path("web/out/photos").is_dir():
        app.mount("/photos", StaticFiles(directory="web/out/photos"))
    from fastapi.responses import FileResponse

    @app.get("/")
    def home():
        return FileResponse("web/out/index.html")

    @app.get("/order/")
    def ordering():
        return FileResponse("web/out/order/index.html")

    @app.get("/evals/")
    def report():
        return FileResponse("web/out/evals/index.html")


app.include_router(oauth.router)
app.add_middleware(BodyLimit)
app.mount("/", http)
