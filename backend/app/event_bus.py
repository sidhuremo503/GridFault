from __future__ import annotations

import asyncio
import json
from abc import ABC, abstractmethod
from typing import Any

from .config import settings
from .schemas import TelemetryEventIn


class EventBus(ABC):
    backend_name: str

    @abstractmethod
    async def publish_batch(self, events: list[TelemetryEventIn]) -> int: ...

    @abstractmethod
    async def drain(self, max_items: int = 5000) -> list[TelemetryEventIn]: ...

    async def close(self) -> None:
        return None


class InMemoryEventBus(EventBus):
    """Zero-dependency async queue mirroring Redis Streams semantics for local development."""

    backend_name = "memory-queue"

    def __init__(self) -> None:
        self._queue: asyncio.Queue[TelemetryEventIn] = asyncio.Queue()

    async def publish_batch(self, events: list[TelemetryEventIn]) -> int:
        for ev in events:
            self._queue.put_nowait(ev)
        return len(events)

    async def drain(self, max_items: int = 5000) -> list[TelemetryEventIn]:
        out: list[TelemetryEventIn] = []
        while len(out) < max_items:
            try:
                out.append(self._queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        return out


class RedisStreamEventBus(EventBus):
    """Redis Streams backed bus (`XADD` / `XREAD`) activated when `REDIS_URL` is configured."""

    backend_name = "redis-streams"

    def __init__(self, redis_url: str, stream_key: str) -> None:
        import redis.asyncio as aioredis  # imported lazily

        self._client = aioredis.from_url(redis_url, decode_responses=True)
        self._stream_key = stream_key
        self._last_id = "0-0"

    async def ping(self) -> None:
        await self._client.ping()

    async def publish_batch(self, events: list[TelemetryEventIn]) -> int:
        pipe = self._client.pipeline(transaction=False)
        for ev in events:
            pipe.xadd(self._stream_key, {"payload": ev.model_dump_json()}, maxlen=100_000, approximate=True)
        await pipe.execute()
        return len(events)

    async def drain(self, max_items: int = 5000) -> list[TelemetryEventIn]:
        res = await self._client.xread({self._stream_key: self._last_id}, count=max_items, block=1)
        out: list[TelemetryEventIn] = []
        for _, messages in res:
            for msg_id, fields in messages:
                self._last_id = msg_id
                raw = fields.get("payload")
                if raw:
                    out.append(TelemetryEventIn.model_validate_json(json.dumps(json.loads(raw))))
        return out

    async def close(self) -> None:
        await self._client.aclose()


async def create_event_bus() -> EventBus:
    if settings.redis_url:
        try:
            bus = RedisStreamEventBus(settings.redis_url, settings.redis_stream_key)
            await bus.ping()
            return bus
        except Exception:
            # Graceful local fallback if REDIS_URL is configured but Redis is unavailable
            return InMemoryEventBus()
    return InMemoryEventBus()
