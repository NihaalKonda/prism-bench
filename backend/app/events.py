import asyncio
from collections import defaultdict
from typing import Any


class EventBus:
    """In-memory pub/sub keyed by session id; feeds the SSE endpoint."""

    def __init__(self) -> None:
        self._subs: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, key: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        self._subs[key].add(q)
        return q

    def unsubscribe(self, key: str, q: asyncio.Queue) -> None:
        subs = self._subs.get(key)
        if subs is not None:
            subs.discard(q)
            if not subs:
                self._subs.pop(key, None)

    def publish(self, key: str, data: Any) -> None:
        for q in list(self._subs.get(key, ())):
            if q.full():  # slow consumer: drop the oldest snapshot, newest wins
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(data)
