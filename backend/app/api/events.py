from app.auth import Cashier
import asyncio
import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.events import bus

router = APIRouter()
HEARTBEAT_SECONDS = 15


async def _stream():
    sub = bus.subscribe()
    queue = sub[1]
    try:
        yield ": connected\n\n"
        while True:
            try:
                event, data = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                yield f"event: {event}\ndata: {json.dumps(data)}\n\n"
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
    finally:
        bus.unsubscribe(sub)


@router.get("/events", dependencies=[Cashier])
async def events() -> StreamingResponse:
    """Server-sent events: `sync` after a delta that changed rows, `alerts` after a rules run."""
    return StreamingResponse(
        _stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
