"""Background jobs: deliver tickets, warm the cache, save delayed audit entries."""
import asyncio
import json
import time

from . import ai, answer, config, db, documents, store, tickets

CLAIM = """UPDATE jobs SET status='running', attempts=attempts+1, locked_at=now() WHERE id=(
  SELECT id FROM jobs WHERE (status='ready' AND run_at<=now()) OR (status='running' AND locked_at<now()-interval '2 minutes')
  ORDER BY run_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *"""


async def run_job(job: dict):
    campus, payload = job["campus_id"], job["payload"]
    if job["kind"] == "deliver_ticket":
        async with db.campus_tx(campus) as conn:
            await tickets.deliver(conn, campus, payload["ticket"])
            await conn.execute("UPDATE jobs SET status='done' WHERE id=%s", (job["id"],))
        return
    if job["kind"] == "warm_cache":
        async with db.campus_tx(campus) as conn:
            rows = await (await conn.execute("SELECT question FROM question_stats WHERE topics && %s ORDER BY hits DESC LIMIT 25", (payload["topics"],))).fetchall()
        for i in range(0, len(rows), 5):
            await asyncio.gather(*(answer.ask(campus, "cache-warmer", r["question"]) for r in rows[i:i + 5]))
    async with db.campus_tx(campus) as conn:
        await conn.execute("UPDATE jobs SET status='done' WHERE id=%s", (job["id"],))


async def failed(job: dict, error: str):
    last = job["attempts"] >= tickets.MAX_ATTEMPTS
    async with db.campus_tx(job["campus_id"]) as conn:
        await conn.execute("UPDATE jobs SET status=%s, last_error=%s, run_at=now()+make_interval(secs => %s) WHERE id=%s", ("dead" if last else "ready", error[:300], min(300, 2 ** job["attempts"]), job["id"]))
        if last and job["kind"] == "deliver_ticket":
            await conn.execute("UPDATE tickets SET status='needs_attention', updated_at=now() WHERE id=%s", (job["payload"]["ticket"],))
            await db.audit(conn, job["campus_id"], "worker", "ticket.needs_attention", {"ticket_id": job["payload"]["ticket"], "error": error[:200]})


async def save_delayed_audit():
    while raw := await store.call(lambda c: c.lindex("audit:pending", 0)):
        e = json.loads(raw)
        async with db.campus_tx(e["campus"]) as conn:
            await db.audit(conn, e["campus"], e["actor"], e["action"], {**e["detail"], "saved_late": True})
        await store.call(lambda c: c.lpop("audit:pending"))


async def claim() -> dict | None:
    """Look for work one campus at a time, so the worker never holds two campuses at once."""
    async with db.pool.connection() as conn:
        campuses = [r["id"] for r in await (await conn.execute("SELECT id FROM campuses ORDER BY random()")).fetchall()]
    for campus in campuses:
        async with db.campus_tx(campus) as conn:
            if job := await (await conn.execute(CLAIM)).fetchone():
                return job
    return None


async def tidy_public_demo():
    """Put the demo notice back to draft for the next visitor, and delete old questions and tickets."""
    async with db.pool.connection() as conn:
        campuses = [r["id"] for r in await (await conn.execute("SELECT id FROM campuses")).fetchall()]
    for campus in campuses:
        async with db.campus_tx(campus) as conn:
            versions = await documents.restore_demo_notice(conn, campus)
            await conn.execute("DELETE FROM asks WHERE at<now()-interval '48 hours'")
            await conn.execute("DELETE FROM tickets WHERE created_at<now()-interval '48 hours'")
        await store.set_versions(campus, versions)


async def main():
    await db.open_pool(config.WORKER_DATABASE_URL, 6)
    await ai.start()
    await loop()


async def loop():
    beat = tidy = 0.0
    while True:
        try:
            if time.monotonic() - beat > 5:
                await store.call(lambda c: c.set("worker:beat", int(time.time()), ex=30))
                await save_delayed_audit()
                beat = time.monotonic()
            if config.PUBLIC_DEMO and time.monotonic() - tidy > 60:
                await tidy_public_demo()
                tidy = time.monotonic()
            job = await claim()
            if not job:
                await asyncio.sleep(2 if config.RUN_WORKER else 0.5)
                continue
            try:
                await run_job(job)
            except Exception as e:
                await failed(job, str(e) or type(e).__name__)
        except Exception as e:
            print("worker waiting:", type(e).__name__, str(e)[:120], flush=True)
            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())
