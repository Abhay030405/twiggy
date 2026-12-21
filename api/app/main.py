import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Literal
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy import text
from .catalog import cities
from .db import engine, metadata, transact, create
from .policy import normalize
from .cart import cart, status
from .mcp_server import http, server, actor, tools
from .agent import Turn, chat


@asynccontextmanager
async def lifespan(app):
    if engine.dialect.name=="sqlite":
        metadata.create_all(engine)
    async with server.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan)


class Profile(BaseModel):
    city: str = "Bengaluru"
    diet: Literal["veg","jain","nonveg","eggetarian"] = "nonveg"
    allergens: list[str] = []
    budget: int = Field(default=500,gt=0)


def identity(request):
    header = request.headers.get("authorization","")
    return header[7:] if header.startswith("Bearer ") else ""


@app.middleware("http")
async def authorize(request:Request, call_next):
    path = request.url.path
    if path=="/mcp" or path.startswith("/api/"):
        token = identity(request)
        if path!="/mcp" and not token:
            token = request.cookies.get("twiggy","")
            if request.method=="POST" and path!="/api/eval/token" and request.headers.get("x-twiggy")!="web":
                return JSONResponse({"detail":"Missing web header"},403)
        if path not in {"/api/eval/token","/api/session","/api/cities"}:
            try:
                transact(token,lambda s:None,False)
            except HTTPException:
                return JSONResponse({"detail":"Sign in first"},401)
        actor.set(token)
    return await call_next(request)


@app.get("/healthz")
def health():
    return {"ok":True}


@app.get("/readyz")
def ready():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1 FROM accounts LIMIT 1"))
    return health()


@app.get("/api/cities")
def locations():
    return cities


@app.post("/api/eval/token")
@app.post("/api/session")
def signup(profile:Profile, request:Request, response:Response):
    try:
        profile.allergens = normalize(profile.allergens)
        profile.city = next(c for c in cities if c.lower()==profile.city.strip().lower())
    except (ValueError,StopIteration):
        raise HTTPException(422,"Check city and allergen names")
    token = create(profile.model_dump())
    if request.url.path=="/api/session":
        response.set_cookie("twiggy",token,httponly=True,samesite="strict",secure=bool(os.getenv("PUBLIC_HOST")))
    return {"token":token}


def snapshot(s):
    latest = next(reversed(s["orders"].values()),None)
    return dict(cart=cart(s),profile=s["profile"],quote=s["quote"],order=status(latest) if latest else None)


@app.get("/api/state")
def state():
    return transact(actor.get(),snapshot,False)


@app.get("/api/events")
async def events():
    token = actor.get()
    async def generate():
        previous = None
        while True:
            value = await asyncio.to_thread(transact,token,snapshot,False)
            if value != previous:
                yield "event: state\ndata: "+json.dumps(value)+"\n\n"
                previous = value
            else:
                yield ": ping\n\n"
            await asyncio.sleep(2)
    return StreamingResponse(generate(),media_type="text/event-stream",headers={"Cache-Control":"no-store"})


@app.post("/api/chat")
async def message(turn:Turn):
    return await chat(app,actor.get(),turn)


@app.post("/api/tools/{name}")
def command(name:str, payload:dict, request:Request):
    if name not in tools:
        raise HTTPException(404)
    if name=="place_order" and not identity(request):
        raise HTTPException(403)
    try:
        return TypeAdapter(tools[name]).validate_python(payload)
    except ValidationError as e:
        raise HTTPException(422,str(e))


if Path("web/out").is_dir():
    app.mount("/_next",StaticFiles(directory="web/out/_next"))
    from fastapi.responses import FileResponse
    @app.get("/")
    def home():
        return FileResponse("web/out/index.html")

app.mount("/",http)
