"""One durable execution path for JSON and POST event streams."""

import asyncio
import json
import logging
from contextlib import suppress

from fastapi.responses import StreamingResponse

from ..db import finish_turn, reserve_turn
from . import chat

workers = set()


async def handle(app, token, turn, streaming):
    started, previous, checkpoint = await asyncio.to_thread(reserve_turn, token, turn)
    lease = (turn.turn_id, started)
    queue = asyncio.Queue(maxsize=64)
    fragments = []

    def emit(kind, data):
        if kind == "text-delta":
            fragments.append(data["text"])
        if not streaming:
            return
        if queue.full():
            queue.get_nowait()
        queue.put_nowait((kind, data))

    async def execute():
        if previous:
            return previous
        result = None
        try:
            async with asyncio.timeout(90):
                result = await chat(app, token, turn, emit, lease, checkpoint)
            result["turn_id"] = turn.turn_id
            return result
        finally:
            await asyncio.to_thread(finish_turn, token, lease, result)

    if not streaming:
        return await execute()

    async def produce():
        try:
            result = await execute()
            if not previous:
                for line in (
                    result["message"]
                    .removeprefix("".join(fragments))
                    .splitlines(keepends=True)
                ):
                    emit("text-delta", dict(text=line))
            emit("final", result)
        except Exception as exc:
            logging.getLogger(__name__).error(
                "Chat stream interrupted: %s", type(exc).__name__
            )
            emit("error", dict(code="RECONCILE"))

    worker = asyncio.create_task(produce())
    workers.add(worker)
    worker.add_done_callback(workers.discard)

    async def frames():
        seq = 0
        while True:
            with suppress(asyncio.TimeoutError):
                kind, data = await asyncio.wait_for(queue.get(), 15)
                seq += 1
                body = json.dumps(dict(data, seq=seq, turn_id=turn.turn_id))
                yield f"event: {kind}\ndata: {body}\n\n"
                if kind in ("final", "error"):
                    return
                continue
            yield ": ping\n\n"

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
