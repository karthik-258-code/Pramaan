"""One question in, one of the honest outcomes out."""
import asyncio
import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from . import ai, config, db, rules, store
from .search import meaning, search

NOTES = {
    "ai_unavailable": "Written answers are paused right now. These approved documents match your question.",
    "check_failed": "We could not fully confirm a written answer, so here are the approved documents to read.",
    "unchecked_table": "The amounts in this table have not been checked by staff yet. Please read them on the original page.",
    "insufficient": "No approved document answers this. You can send it to the right office.",
    "older_only": "Only an older document mentions this, and it is no longer valid. You can ask the office for the current rule.",
    "needs_human": "Only staff can decide this. Here is the published rule. You can send your case to the office.",
    "clarify": "The answer depends on your programme and batch.",
    "database_down": "Search is unavailable right now. You can contact the office directly.",
}
CACHE_SECONDS = {"answer": 6 * 3600, "needs_human": 6 * 3600, "insufficient": 600}
OLDER_MATCH = 0.75
OFFICES: dict[str, list] = {}  # office contacts, kept in memory for when the database is down
_local_flights: dict[str, asyncio.Future] = {}


def cache_key(campus: str, norm: str, programme=None, batch=None) -> str:
    raw = json.dumps([campus, norm, programme, batch, config.PROMPT_VERSION])
    return f"answer:{campus}:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


async def _versions(campus: str) -> dict | None:
    values = await store.call(lambda c: c.hgetall(f"versions:{campus}"))
    if not values or len(values) < len(config.TOPICS):
        try:
            async with db.campus_tx(campus) as conn:
                values = {r["topic"]: r["version"] for r in await (await conn.execute("SELECT topic, version FROM topic_versions")).fetchall()}
            await store.set_versions(campus, values)
        except Exception:
            values = await store.call(lambda c: c.hgetall(f"versions_last:{campus}"))
    return {k: int(v) for k, v in values.items()} if values else None


def _fresh(entry: dict | None, versions: dict) -> bool:
    return bool(entry) and entry["valid_until"] > time.time() and all(versions.get(t) == v for t, v in entry["versions"].items())


async def read_cache(campus: str, keys: list[str]) -> dict | None:
    versions = await _versions(campus)
    if versions is None:
        return None
    raw = await store.call(lambda c: c.mget(keys))
    if raw is None:  # Redis is down: use the copy in PostgreSQL
        try:
            async with db.campus_tx(campus) as conn:
                rows = await (await conn.execute("SELECT payload FROM answer_cache WHERE key=ANY(%s) AND valid_until>now()", (keys,))).fetchall()
            entries = [r["payload"] for r in rows]
        except Exception:
            return None
    else:
        entries = [json.loads(x) for x in raw if x]
    return next((e["payload"] for e in entries if _fresh(e, versions)), None)


async def write_cache(campus: str, key: str, payload: dict, versions: dict, valid_until: float):
    ttl = int(valid_until - time.time())
    if ttl <= 0:
        return
    entry = {"payload": payload, "versions": versions, "valid_until": valid_until}
    await store.call(lambda c: c.set(key, json.dumps(entry), ex=ttl))
    try:
        async with db.campus_tx(campus) as conn:
            await conn.execute("""INSERT INTO answer_cache VALUES (%s,%s,%s,to_timestamp(%s)) ON CONFLICT (key) DO UPDATE SET payload=excluded.payload, valid_until=excluded.valid_until""",
                               (key, campus, Jsonb(entry), valid_until))
    except Exception:
        pass


def _iso(value):
    return value.isoformat() if value else None


def _best_lines(p: dict, question: str) -> list[int]:
    """The lines that share the most words with the question, in reading order."""
    words = {w[:5] for w in rules.normalise(question).split() if len(w) > 3}
    score = {i: sum(w in l.lower() for w in words) for i, l in enumerate(p["lines"], 1) if i not in p["outdated_lines"]}
    return sorted(sorted(score, key=lambda i: -score[i])[:3])


def _source(p: dict, line_numbers: list[int] | None = None, question: str = "") -> dict:
    shown = line_numbers or _best_lines(p, question)
    return {"document_id": p["doc_id"], "passage_id": p["id"], "title": p["title"], "period": p["period"], "heading": p["heading"], "page": p["page"], "url": p["source_url"],
            "effective_from": _iso(p["effective_from"]), "effective_to": _iso(p["effective_to"]), "last_checked": _iso(p["last_checked"]), "approved_at": _iso(p["approved_at"]),
            "department_id": p["department_id"], "lines": [{"n": i, "text": p["lines"][i - 1]} for i in shown]}


def _links(passages: list[dict], question: str, limit: int = 3) -> list[dict]:
    seen, out = set(), []
    for p in passages:
        if p["doc_id"] not in seen:
            seen.add(p["doc_id"])
            out.append(_source(p, question=question))
    return out[:limit]


def build_prompt(question: str, passages: list[dict], today: datetime) -> tuple[str, dict[int, tuple[int, int]]]:
    text, where, n = [f"Today is {today:%d %B %Y}.\n\nSOURCES"], {}, 0
    for i, p in enumerate(passages):
        label = f"{p['title']}" + (f" ({p['period']})" if p["period"] else "")
        text.append(f"\nSource {chr(65 + i)}: {label}" + (f" | {p['heading']}" if p["heading"] and p["heading"] not in p["lines"] else ""))
        for j, line in enumerate(p["lines"], 1):
            if j in p["outdated_lines"]:
                continue
            n += 1
            where[n] = (i, j)
            text.append(f"[{n}] {line}")
    text.append(f"\nQUESTION\n{question}")
    return "\n".join(text), where


def _needs_group(passages: list[dict], topic: str | None, programme, batch) -> bool:
    """Ask for programme and batch when a fee question matches the same table for different groups."""
    if topic != "fees" or (programme and batch):
        return False
    groups = {(p["programme"], p["batch_from"], p["batch_to"]) for p in passages[:6] if p["programme"]}
    return len(groups) > 1


def usable_title(passages: list[dict], letter: str) -> str:
    i = ord(letter) - 65
    return passages[i]["title"] if i < len(passages) else "Another document"


async def _answer_from(question: str, passages: list[dict], decision: bool, deadline: float) -> tuple[dict | None, dict, str, str]:
    prompt, where = build_prompt(question, passages, datetime.now(timezone(timedelta(hours=5, minutes=30))))
    reason = "ai_unavailable"
    for model, share in ((config.PRIMARY_MODEL, 4.0), (config.BACKUP_MODEL, 6.0)):
        left = deadline - time.monotonic()
        if left < 0.8:
            break
        try:
            reply = await ai.complete(model, ai.SYSTEM, prompt, min(share, left))
        except ai.AIUnavailable:
            continue
        ok_lines = all(n in where for n in reply["lines"])
        used: dict[int, list[int]] = {}
        for n in reply["lines"]:
            if n in where:
                used.setdefault(where[n][0], []).append(where[n][1])
        cited = "\n".join(passages[i]["heading"] + "\n" + "\n".join(passages[i]["lines"][j - 1] for j in js) for i, js in used.items())
        context = " ".join(f"{passages[i]['title']} {passages[i]['period']}" for i in used)
        problem = rules.check_reply(reply, cited, context, question, ok_lines, decision)
        if not problem:
            # Students never see the letters used inside the prompt.
            reply["answer"] = re.sub(r"\bSource ([A-L])\b", lambda m: usable_title(passages, m[1]), reply["answer"])
            return reply, used, model, ""
        print(f"check failed ({model.split('/')[-1]}): {problem}", flush=True)
        reason = "check_failed"
    return None, {}, "", reason


async def _work_out(campus: str, question: str, programme, batch, decision: bool, topic: str | None, deadline: float) -> tuple[dict, dict, float, bool]:
    """Returns the payload, topic versions, expiry time and whether it depends on the student's group."""
    now = time.time()
    find = question
    if sum(ord(c) > 0x2FF and c.isalpha() for c in question) > 3:
        find = await ai.to_english(question) or question
        topic, decision = topic or rules.topic_of(find), decision or rules.asks_for_decision(find)
    vec = await meaning(find)
    async with db.campus_tx(campus) as conn:
        versions = {r["topic"]: r["version"] for r in await (await conn.execute("SELECT topic, version FROM topic_versions")).fetchall()}
        passages = await search(conn, find, vec, programme, batch)
        change = await (await conn.execute("""SELECT min(t) t FROM (SELECT effective_from t FROM documents WHERE status='approved' AND effective_from>now()
                                              UNION ALL SELECT effective_to FROM documents WHERE status='approved' AND effective_to>now()) x""")).fetchone()
        departments = await (await conn.execute("SELECT id,name,topics,contact FROM departments")).fetchall()
        older = []
        if passages:
            topics = {topic} if topic else set(passages[0]["topics"][:1])
        else:
            topics = {topic or "general"}
        office = _office(departments, topic, passages)
        grouped = any(p["programme"] for p in passages)
        base = {"question": question, "topic": topic or sorted(topics)[0], "office": office, "sources": [], "older": [], "conflict": False, "model": None, "answer": "", "options": None}
        for p in passages:
            topics |= set(p["topics"])
        keep = {t: versions[t] for t in topics if t in versions}
        expiry = min(now + 6 * 3600, change["t"].timestamp() if change["t"] else float("inf"))

        related = bool(passages) and (passages[0]["sim"] >= 0.60 or passages[0]["kw_rank"] is not None)
        if not related:
            return {**base, "outcome": "insufficient", "reason": "insufficient"}, keep, min(expiry, now + 600), grouped
        if _needs_group(passages, topic, programme, batch):
            rows = await (await conn.execute("SELECT DISTINCT programme, batch_from, batch_to, heading FROM passages WHERE programme IS NOT NULL AND heading NOT LIKE %s ORDER BY 1 DESC,2", ("%notes",))).fetchall()
            options = [{"programme": r["programme"], "batch": r["batch_to"], "label": r["heading"].split(" FEE STRUCTURE")[0].replace(" Already Enrolled Students ::", ":").replace("Newly Enrolled Students in", "new students,")} for r in rows]
            return {**base, "outcome": "clarify", "reason": "clarify", "options": options}, keep, expiry, True
        if passages[0]["link_only"]:
            only = [p for p in passages if p["link_only"]][:1]
            return {**base, "outcome": "links", "reason": "unchecked_table", "sources": _links(only, question)}, keep, expiry, True
        usable = [p for p in passages if not p["link_only"]]
    # The database connection is released before the slow AI call.
    reply, used, model, failure = await _answer_from(question, usable, decision, deadline)
    if failure:
        return {**base, "outcome": "links", "reason": failure, "sources": _links(usable, question)}, keep, 0, grouped
    tables = [p for p in passages if p["link_only"]]
    if reply["outcome"] == "insufficient" and tables and topic == "fees":
        return {**base, "outcome": "links", "reason": "unchecked_table", "sources": _links(tables[:1], find)}, keep, expiry, True
    if reply["outcome"] == "insufficient":
        async with db.campus_tx(campus) as conn:
            older = [p for p in await search(conn, find, vec, programme, batch, k=2, old=True) if p["sim"] >= OLDER_MATCH]
        out = {**base, "outcome": "insufficient", "reason": "older_only" if older else "insufficient", "model": model, "older": _links(older, question, 1)}
        return out, keep, min(expiry, now + 600), grouped
    human = decision or reply["outcome"] == "needs_human"
    sources = [_source(usable[i], js) for i, js in used.items()]
    out = {**base, "outcome": "needs_human" if human else "answer", "reason": "needs_human" if human else "", "answer": reply["answer"], "sources": sources,
           "conflict": reply["conflict"] and len({s["document_id"] for s in sources}) > 1, "model": model}
    return out, keep, expiry, any(usable[i]["programme"] for i in used) or grouped


def _office(departments: list[dict], topic: str | None, passages: list[dict]) -> dict:
    match = next((d for d in departments if topic and topic in d["topics"]), None)
    routed_by = "topic"
    if not match and passages and passages[0]["sim"] >= 0.68:
        match, routed_by = next((d for d in departments if d["id"] == passages[0]["department_id"]), None), "matching document"
    if not match:
        match, routed_by = next(d for d in departments if "general" in d["topics"]), "general desk"
    return {"id": match["id"], "name": match["name"], "contact": match["contact"], "routed_by": routed_by}


async def ask(campus: str, student: str, question: str, programme: str | None = None, batch: int | None = None, use_cache: bool = True) -> dict:
    began = time.monotonic()
    question = " ".join(question.split())[:500]
    clean, personal = rules.redact(question)
    decision, topic, norm = rules.asks_for_decision(clean), rules.topic_of(clean), rules.normalise(clean)
    programme, batch = rules.audience(clean, programme, batch)
    keys = [cache_key(campus, norm), cache_key(campus, norm, programme, batch)]
    cacheable = use_cache and not personal
    payload = await read_cache(campus, keys) if cacheable else None
    source = "cache"
    if payload is None:
        payload, source = await _once(campus, keys, clean, programme, batch, decision, topic, began + config.ANSWER_DEADLINE_S, cacheable)
    result = {**payload, "id": str(uuid.uuid4()), "source": source, "ms": int((time.monotonic() - began) * 1000), "note": NOTES.get(payload["reason"], ""), "personal_removed": personal}
    await _record(campus, student, norm, result)
    return result


async def _once(campus, keys, question, programme, batch, decision, topic, deadline, cacheable) -> tuple[dict, str]:
    """When many students ask the same new question together, only one of them reaches the AI."""
    async def run():
        try:
            payload, versions, expiry, grouped = await _work_out(campus, question, programme, batch, decision, topic, deadline)
        except Exception as e:
            print("answer failed:", type(e).__name__, str(e)[:200], flush=True)
            return await _offline(campus, question, topic), "fallback"
        if cacheable and payload["outcome"] in CACHE_SECONDS:
            await write_cache(campus, keys[1] if grouped else keys[0], payload, versions, min(expiry, time.time() + CACHE_SECONDS[payload["outcome"]]))
        return payload, "ai" if payload["model"] else "search"

    if not cacheable:
        return await run()
    key = keys[1]
    if config.PUBLIC_DEMO and await store.broken():  # someone testing a failure must not share their result with others
        return await run()
    return await _shared(key, keys, campus, deadline, run)


async def _shared(key, keys, campus, deadline, run) -> tuple[dict, str]:
    if key in _local_flights:
        return (await asyncio.shield(_local_flights[key]))[0], "shared"
    future = asyncio.get_running_loop().create_future()
    _local_flights[key] = future
    result = None
    try:
        lock = f"lock:{key}"
        mine = await store.call(lambda c: c.set(lock, "1", nx=True, ex=10), default=True)
        if not mine:  # another copy of the API is working on it
            while time.monotonic() < deadline - 3:
                await asyncio.sleep(0.12)
                if ready := await read_cache(campus, keys):
                    result = (ready, "shared")
                    return result
                if not await store.call(lambda c: c.exists(lock), default=0):
                    break
        result = await run()
        if mine:
            await store.call(lambda c: c.delete(lock))
        return result
    finally:
        _local_flights.pop(key, None)
        if result:
            future.set_result(result)
        else:
            future.cancel()


async def _offline(campus: str, question: str, topic: str | None) -> dict:
    departments = OFFICES.get(campus)
    if not departments:
        raw = await store.call(lambda c: c.get(f"departments:{campus}"))
        departments = json.loads(raw) if raw else [{"id": "general", "name": "Help Desk", "topics": ["general"], "contact": "Please visit the help desk"}]
    match = next((d for d in departments if topic in d["topics"]), None) or next((d for d in departments if "general" in d["topics"]), departments[0])
    return {"question": question, "topic": topic or "general", "office": {"id": match["id"], "name": match["name"], "contact": match["contact"], "routed_by": "offline"}, "sources": [], "older": [],
            "conflict": False, "model": None, "answer": "", "options": None, "outcome": "unavailable", "reason": "database_down"}


async def _record(campus: str, student: str, norm: str, r: dict):
    detail = {"ask": r["id"], "outcome": r["outcome"], "reason": r["reason"], "source": r["source"], "documents": sorted({s["document_id"] for s in r["sources"]})}
    try:
        async with db.campus_tx(campus) as conn:
            await conn.execute("INSERT INTO asks (id,campus_id,student,question,outcome,reason,source,model,topics,payload,ms) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                               (r["id"], campus, student, r["question"], r["outcome"], r["reason"], r["source"], r["model"], [r["topic"]], Jsonb(r), r["ms"]))
            if r["outcome"] == "answer" and not r["personal_removed"]:
                await conn.execute("""INSERT INTO question_stats (campus_id,norm,question,topics) VALUES (%s,%s,%s,%s)
                                      ON CONFLICT (campus_id,norm) DO UPDATE SET hits=question_stats.hits+1""", (campus, norm, r["question"], [r["topic"]]))
            await db.audit(conn, campus, student, "question.asked", detail)
            if r["conflict"]:
                from .tickets import report_conflict
                await report_conflict(conn, campus, r)
    except Exception:
        await store.push_audit({"campus": campus, "actor": student, "action": "question.asked", "detail": detail})
