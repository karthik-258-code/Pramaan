import time
from contextlib import asynccontextmanager

import psycopg

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool, PoolTimeout

pool: AsyncConnectionPool | None = None


async def open_pool(url: str, size: int = 12):
    global pool
    pool = AsyncConnectionPool(url, min_size=1, max_size=size, timeout=1.5, open=False, check=AsyncConnectionPool.check_connection,
                               kwargs={"row_factory": dict_row, "connect_timeout": 3})
    await pool.open()


_down_until = 0.0


@asynccontextmanager
async def campus_tx(campus: str):
    """One transaction that can only see and change rows of this campus.
    After the database fails to answer, requests fail at once for 2 seconds instead of each waiting."""
    global _down_until
    if time.monotonic() < _down_until:
        raise PoolTimeout("the database did not answer a moment ago")
    try:
        async with pool.connection() as conn, conn.transaction():
            await conn.execute("SELECT set_config('app.campus', %s, true)", (campus,))
            yield conn
    except (PoolTimeout, psycopg.OperationalError):
        _down_until = time.monotonic() + 2
        raise


async def audit(conn, campus: str, actor: str, action: str, detail: dict):
    await conn.execute("INSERT INTO audit_log (campus_id, actor, action, detail) VALUES (%s,%s,%s,%s)", (campus, actor, action, Jsonb(detail)))
