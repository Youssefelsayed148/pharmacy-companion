"""Two small guards on HTTP: nothing the API returns may be cached, and the real client address behind our own proxy."""
import ipaddress
import logging
import socket

from fastapi import Request

from app.config import settings

log = logging.getLogger(__name__)


class NoStore:
    """Every answer holds pharmacy data or depends on the login: no browser, service worker or proxy may keep it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def guarded(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message["headers"] if k.lower() != b"cache-control"]
                message = {**message, "headers": [*headers, (b"cache-control", b"no-store")]}
            await send(message)

        await self.app(scope, receive, guarded)


def _is_our_proxy(peer: str) -> bool:
    name = settings.trusted_proxy.strip()
    if not name:
        return False
    try:
        return peer in {info[4][0] for info in socket.getaddrinfo(name, None)}
    except OSError:
        log.warning("TRUSTED_PROXY %r cannot be resolved; using the connection's own address", name)
        return False


def client_address(request: Request) -> str:
    """The address a request came from. X-Real-IP counts only when the connection itself comes from our nginx, which
    overwrites that header; anybody else could write what they like in it. X-Forwarded-For is never read."""
    peer = request.client.host if request.client else "unknown"
    real = request.headers.get("x-real-ip")
    if real and _is_our_proxy(peer):
        try:
            return str(ipaddress.ip_address(real.strip()))
        except ValueError:
            pass
    return peer
