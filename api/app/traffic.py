"""Bound HTTP input before parsing. Rolling quotas for the single API worker."""

import math
import time
from collections import OrderedDict, deque

from fastapi.responses import JSONResponse

limits = OrderedDict()
QUOTA = {"messages": 30, "tools": 240, "voice": 12, "tokens": 10}
MAX_BODY = 64 * 1024
MAX_AUDIO = 2 * 1024 * 1024


def throttle(subject, bucket, maximum=None):
    now = time.monotonic()
    key = subject, bucket
    while limits and next(iter(limits.values()))[-1] <= now - 60:
        limits.popitem(last=False)
    recent = limits.setdefault(key, deque())
    while recent and recent[0] <= now - 60:
        recent.popleft()
    if len(recent) >= (maximum or QUOTA[bucket]):
        return JSONResponse(
            {"detail": "Too many requests. Try again shortly."},
            429,
            headers={
                "Retry-After": str(max(1, math.ceil(recent[0] + 60 - now))),
                "Cache-Control": "no-store",
            },
        )
    recent.append(now)
    limits.move_to_end(key)
    if len(limits) > 20000:
        limits.popitem(last=False)


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        maximum = MAX_AUDIO if scope["path"] == "/api/voice/transcribe" else MAX_BODY
        body = bytearray()
        while True:
            part = await receive()
            if part["type"] == "http.disconnect":
                return
            chunk = part.get("body", b"")
            if len(body) + len(chunk) > maximum:
                return await JSONResponse({"detail": "Request too large"}, 413)(
                    scope, receive, send
                )
            body.extend(chunk)
            if not part.get("more_body"):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
