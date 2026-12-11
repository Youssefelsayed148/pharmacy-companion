"""In-process pub/sub for live updates. Works with ONE backend process (as deployed).

publish() may be called from any thread (the scheduler); subscribers are asyncio queues owned by
the event loop that serves /events.
"""
import asyncio
import threading


class EventBus:
    def __init__(self) -> None:
        self._subs: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()
        self._lock = threading.Lock()

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        sub = (asyncio.get_running_loop(), asyncio.Queue(maxsize=100))
        with self._lock:
            self._subs.add(sub)
        return sub

    def unsubscribe(self, sub) -> None:
        with self._lock:
            self._subs.discard(sub)

    def publish(self, event: str, data: dict) -> None:
        with self._lock:
            subs = list(self._subs)
        for sub in subs:
            loop, queue = sub
            try:
                loop.call_soon_threadsafe(self._put, queue, (event, data))
            except RuntimeError:  # that loop is closed: drop the subscriber
                self.unsubscribe(sub)

    @staticmethod
    def _put(queue: asyncio.Queue, message) -> None:
        try:
            queue.put_nowait(message)
        except asyncio.QueueFull:
            pass  # a client that cannot keep up misses an event; it refetches on the next one


bus = EventBus()
