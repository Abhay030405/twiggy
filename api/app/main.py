import asyncio
import json
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy import text

from .agent import Turn, chat
from .auth import Credentials, cookie, login, personal, register, revoke
from .cart import cart, status
from .catalog import cities
from .db import create, engine, transact
from .mcp_server import actor, http, server, tools
from .policy import normalize


@asynccontextmanager
async def lifespan(app):
    # Alembic owns schema creation. Fail before accepting requests if it hasn't run.
    ready()
    async with server.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan)
limits = defaultdict(deque)
public = {"/api/eval/token", "/api/session", "/api/cities", "/api/signup", "/api/login"}


class Profile(BaseModel):
    city: str = "Bengaluru"
    diet: Literal["veg", "jain", "nonveg", "eggetarian"] = "nonveg"
    allergens: list[str] = []
    budget: int = Field(default=500, gt=0)


def identity(request):
    header = request.headers.get("authorization", "")
    return header[7:] if header.startswith("Bearer ") else ""


@app.middleware("http")
async def authorize(request: Request, call_next):
    path = request.url.path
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
            now = monotonic()
            attempts = limits[(request.client.host, path)]
            while attempts and attempts[0] < now - 60:
                attempts.popleft()
            if len(attempts) >= (180 if path == "/api/eval/token" else 20):
                return JSONResponse({"detail": "Try again in a minute"}, 429)
            attempts.append(now)
        if path not in public:
            try:
                transact(token, lambda s: None, False)
            except HTTPException:
                return JSONResponse({"detail": "Sign in first"}, 401)
        actor.set(token)
    response = await call_next(request)
    if path.startswith("/api/") or path == "/mcp":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/readyz")
def ready():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1 FROM accounts LIMIT 1"))
    return health()


@app.get("/api/cities")
def locations():
    return cities


def validated(profile):
    try:
        profile.allergens = normalize(profile.allergens)
        profile.city = next(
            c for c in cities if c.lower() == profile.city.strip().lower()
        )
    except (ValueError, StopIteration):
        raise HTTPException(422, "Check city and allergen names")
    return profile.model_dump()


@app.post("/api/eval/token")
@app.post("/api/session")
def signup(profile: Profile, request: Request, response: Response):
    token = create(validated(profile))
    if request.url.path == "/api/session":
        return cookie(response, token)
    return {"token": token}


@app.post("/api/signup")
def new_member(credentials: Credentials, profile: Profile, response: Response):
    return cookie(response, register(credentials, validated(profile)))


@app.post("/api/login")
def sign_in(credentials: Credentials, response: Response):
    return cookie(response, login(credentials))


@app.post("/api/logout")
def sign_out(response: Response):
    revoke(actor.get())
    response.delete_cookie("twiggy")
    return {"signed_in": False}


@app.post("/api/token")
def new_token(request: Request):
    if identity(request):
        raise HTTPException(403)
    return {"token": personal(actor.get())}


def snapshot(s):
    latest = next(reversed(s["orders"].values()), None)
    return dict(
        cart=cart(s),
        profile=s["profile"],
        quote=s["quote"],
        order=status(latest) if latest else None,
    )


@app.get("/api/state")
def state():
    return transact(actor.get(), snapshot, False)


@app.get("/api/events")
async def events():
    token = actor.get()

    async def generate():
        previous = None
        while True:
            value = await asyncio.to_thread(transact, token, snapshot, False)
            if value != previous:
                yield "event: state\ndata: " + json.dumps(value) + "\n\n"
                previous = value
            else:
                yield ": ping\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/chat")
async def message(turn: Turn):
    token = actor.get()

    def reserve(state):
        turns = state.setdefault("turns", {})
        if turn.turn_id in turns:
            cached = turns[turn.turn_id]
            if cached is None:
                raise HTTPException(409, "Turn in progress. Refresh your cart.")
            return cached
        turns[turn.turn_id] = None
        while len(turns) > 20:
            turns.pop(next(iter(turns)))

    previous = transact(token, reserve)
    if previous:
        return previous
    result = await chat(app, token, turn)
    transact(token, lambda s: s["turns"].update({turn.turn_id: result}))
    return result


@app.get("/api/restaurants")
def search(
    query: str = "",
    city: str = "",
    cuisine: str = "",
    max_price: int = 999999,
    min_rating: float = 0,
    max_eta_minutes: int = 999,
    spice_min: int = 0,
    spice_max: int = 5,
    diet: str = "nonveg",
    sort_by: str = "rating",
    limit: int = 12,
):
    return validated_command("search_restaurants", locals())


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


@app.get("/api/orders/{order_id}")
def tracking(order_id: str):
    return validated_command(
        "track_order", {"order_id": "" if order_id == "latest" else order_id}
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
        return TypeAdapter(tools[name]).validate_python(payload)
    except ValidationError as e:
        raise HTTPException(422, str(e))


if Path("web/out").is_dir():
    app.mount("/_next", StaticFiles(directory="web/out/_next"))
    from fastapi.responses import FileResponse

    @app.get("/")
    def home():
        return FileResponse("web/out/index.html")

    @app.get("/evals/")
    def report():
        return FileResponse("web/out/evals/index.html")


app.mount("/", http)
