"""Redis for speed. Every function copes with Redis being down."""
import asyncio
import json
import time
from contextvars import ContextVar

import redis.asyncio as redis

from . import config

r = redis.from_url(config.REDIS_URL, decode_responses=True, socket_timeout=0.4, socket_connect_timeout=0.3, max_connections=300)
_down_until = 0.0


async def call(fn, default=None):
    """Run a Redis action. After a failure, skip Redis for 3 seconds instead of waiting again and again."""
    global _down_until
    if time.monotonic() < _down_until:
        return default
    try:
        async with asyncio.timeout(0.6):  # also covers a slow name lookup, which Redis's own timeouts do not
            return await fn(r)
    except (redis.RedisError, OSError, TimeoutError):
        _down_until = time.monotonic() + 3
        return default


def is_down() -> bool:
    return time.monotonic() < _down_until


SWITCHES = ("ai_primary", "ai_all", "meaning_search", "ticket_routing")
_switch_cache: dict[str, tuple[float, set]] = {}
visitor: ContextVar[str] = ContextVar("visitor", default="")


def switch_key(name: str) -> str:
    """On the public demo each visitor breaks only their own copy, never someone else's."""
    return f"switch:{visitor.get()}:{name}" if config.PUBLIC_DEMO else f"switch:{name}"


async def broken() -> set[str]:
    """Parts switched off from the operations page. Only in demo mode."""
    if not config.DEMO_MODE:
        return set()
    who = visitor.get() if config.PUBLIC_DEMO else ""
    seen = _switch_cache.get(who)
    if not seen or time.monotonic() - seen[0] > 0.5:
        values = await call(lambda c: c.mget([switch_key(s) for s in SWITCHES]), [None] * len(SWITCHES))
        if len(_switch_cache) > 500:
            _switch_cache.clear()
        seen = _switch_cache[who] = (time.monotonic(), {s for s, v in zip(SWITCHES, values) if v})
    return seen[1]


async def set_versions(campus: str, versions: dict):
    """The working copy lasts 10 seconds, so a lost refresh message cannot keep an old answer alive for long.
    The second copy is used only when the database cannot be reached."""
    if versions:
        async def save(c):
            async with c.pipeline() as p:
                p.hset(f"versions:{campus}", mapping=versions)
                p.expire(f"versions:{campus}", 10)
                p.hset(f"versions_last:{campus}", mapping=versions)
                await p.execute()
        await call(save)


async def push_audit(entry: dict):
    await call(lambda c: c.rpush("audit:pending", json.dumps(entry)))
