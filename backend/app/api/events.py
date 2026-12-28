import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from app.auth import Cashier, current_user
from app.events import bus

router = APIRouter()
HEARTBEAT_SECONDS = 15


def _still_allowed(request: Request) -> bool:
    try:
        current_user(request)
        return True
    except HTTPException:
        return False


async def _stream(request: Request):
    sub = bus.subscribe()
    queue = sub[1]
    try:
        yield ": connected\n\n"
        while True:
            try:
                event, data = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                message = f"event: {event}\ndata: {json.dumps(data)}\n\n"
            except asyncio.TimeoutError:
                message = ": heartbeat\n\n"
            # the login was checked when the stream opened; it may have been taken away since
            if not await run_in_threadpool(_still_allowed, request):
                return
            yield message
    finally:
        bus.unsubscribe(sub)


@router.get("/events", dependencies=[Cashier])
async def events(request: Request) -> StreamingResponse:
    """Server-sent events: `sync` after a delta that changed rows, `alerts` after a rules run."""
    return StreamingResponse(
        _stream(request), media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )
