import asyncio
import base64
import hashlib
import hmac
import json
import re
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import psycopg
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field

from . import ai, answer, config, db, documents, ingest, store, tickets

# Demo sign-in. A real launch replaces this with the university's own sign-in.
PEOPLE = {
    "iith-student": {"campus": "iith", "role": "student", "name": "BTech student, July 2025 batch", "programme": "UG", "batch": 202507},
    "iith-guest": {"campus": "iith", "role": "student", "name": "Student, programme not set", "programme": None, "batch": None},
    "iith-staff": {"campus": "iith", "role": "staff", "name": "Help desk staff"},
    "iith-admin": {"campus": "iith", "role": "admin", "name": "Document administrator"},
    "nilgiri-student": {"campus": "nilgiri", "role": "student", "name": "BA student, 2025 batch", "programme": "UG", "batch": 202507},
    "nilgiri-staff": {"campus": "nilgiri", "role": "staff", "name": "Help desk staff"},
    "nilgiri-admin": {"campus": "nilgiri", "role": "admin", "name": "Document administrator"},
}


@asynccontextmanager
async def lifespan(_):
    await db.open_pool(config.DATABASE_URL, 20)
    await ai.start()
    keep = asyncio.create_task(_share_departments())
    await asyncio.to_thread(ingest.embed_passages, ["warm up"])
    jobs = asyncio.create_task(_start_worker()) if config.RUN_WORKER else None
    yield
    keep.cancel()
    if jobs:
        jobs.cancel()


async def _start_worker():
    from . import worker
    await worker.loop()


async def _share_departments():
    """Keep office contacts in Redis, so they can be shown even when the database is down."""
    while True:
        try:
            async with db.pool.connection() as conn:
                campuses = [r["id"] for r in await (await conn.execute("SELECT id FROM campuses")).fetchall()]
            for campus in campuses:
                async with db.campus_tx(campus) as conn:
                    rows = await (await conn.execute("SELECT id,name,topics,contact FROM departments")).fetchall()
                answer.OFFICES[campus] = rows
                await store.call(lambda c: c.set(f"departments:{campus}", json.dumps(rows)))
        except Exception:
            pass
        await asyncio.sleep(60)


app = FastAPI(title="Pramaan", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.exception_handler(PoolTimeout)
@app.exception_handler(psycopg.OperationalError)
async def database_away(_, __):
    return JSONResponse({"detail": "Pramaan is reconnecting to its database. Nothing was changed. Try again in a few seconds."}, 503)


def _sign(data: str) -> str:
    return hmac.new(config.SESSION_SECRET.encode(), data.encode(), hashlib.sha256).hexdigest()


async def me(request: Request) -> dict:
    data, _, sig = request.cookies.get("pramaan", "").partition(".")
    if not data or not hmac.compare_digest(sig, _sign(data)):
        raise HTTPException(401, "Please choose who you are.")
    user = json.loads(base64.urlsafe_b64decode(data))
    if user["exp"] < time.time():
        raise HTTPException(401, "Your session has ended. Please choose who you are again.")
    store.visitor.set(user["id"][-8:])
    return user


def need(*roles):
    def check(user: dict = Depends(me)):
        if user["role"] not in roles:
            raise HTTPException(403, "You do not have access to this page.")
        return user
    return check


staff, admin = need("staff", "admin"), need("admin")


class SignIn(BaseModel):
    person: str


@app.get("/api/people")
async def people(response: Response):
    response.headers["X-Public-Demo"] = "1" if config.PUBLIC_DEMO else "0"
    async with db.pool.connection() as conn:
        loaded = {r["id"] for r in await (await conn.execute("SELECT id FROM campuses")).fetchall()}
    return [{"id": k, **{f: v[f] for f in ("campus", "role", "name")}} for k, v in PEOPLE.items() if v["campus"] in loaded]


@app.post("/api/session")
async def sign_in(body: SignIn, request: Request, response: Response):
    if not config.DEMO_MODE or body.person not in PEOPLE:
        raise HTTPException(400, "Unknown person.")
    known = request.cookies.get("visitor", "")
    visitor = known if re.fullmatch(r"[0-9a-f]{8}", known) else uuid.uuid4().hex[:8]
    https = request.headers.get("x-forwarded-proto", "").startswith("https")
    response.set_cookie("visitor", visitor, httponly=True, samesite="strict", secure=https, max_age=30 * 86400)
    user = {**PEOPLE[body.person], "id": f"{body.person}-{visitor}", "exp": time.time() + 12 * 3600}
    data = base64.urlsafe_b64encode(json.dumps(user).encode()).decode()
    response.set_cookie("pramaan", f"{data}.{_sign(data)}", httponly=True, samesite="strict", secure=https, max_age=12 * 3600)
    return await _profile(user)


async def _profile(user):
    async with db.pool.connection() as conn:
        campus = await (await conn.execute("SELECT * FROM campuses WHERE id=%s", (user["campus"],))).fetchone()
    return {"id": user["id"], "name": user["name"], "role": user["role"], "campus": campus, "programme": user.get("programme"), "batch": user.get("batch"), "demo": config.DEMO_MODE, "public": config.PUBLIC_DEMO}


@app.get("/api/me")
async def whoami(user=Depends(me)):
    return await _profile(user)


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    programme: str | None = Field(None, pattern="^(UG|PG|PhD)$")
    batch: int | None = Field(None, ge=200000, le=210012)


@app.post("/api/ask")
async def ask(body: Ask, request: Request, user=Depends(me)):
    limit = await store.call(lambda c: _per_minute(c, f"asks:{user['id']}"))
    if config.PUBLIC_DEMO:
        address = request.headers.get("x-forwarded-for", request.client.host if request.client else "").split(",")[0].strip()
        limit = max(limit or 0, (await store.call(lambda c: _per_minute(c, "address:" + hashlib.sha256(address.encode()).hexdigest()[:16])) or 0) // 4)
    if limit and limit > (15 if config.PUBLIC_DEMO else 30) and (config.AI_MODE == "live" or config.PUBLIC_DEMO):
        raise HTTPException(429, "That is a lot of questions. Please wait a minute and try again.")
    if body.programme:
        programme, batch = body.programme, body.batch
    else:
        programme, batch = user.get("programme"), user.get("batch")
    return await answer.ask(user["campus"], user["id"], body.question, programme, batch)


async def _per_minute(c, name):
    key = f"{name}:{int(time.time() // 60)}"
    n = await c.incr(key)
    if n == 1:
        await c.expire(key, 90)
    return n


STARTERS = {
    "iith": ["Which year's ITR do I need for the scholarship?", "How many days of leave do I need for a mess rebate?", "What is my total semester fee?", "When does the last bus leave for Patancheru?", "How much is a duplicate grade card?", "What fine do I pay if I register late?"],
    "nilgiri": ["What is the last date to pay the semester fee?", "How do I correct my attendance?", "How many days of leave do I need for a mess rebate?", "How much is a transport pass for Route 2?"],
}


@app.get("/api/suggestions")
async def suggestions(user=Depends(me)):
    return STARTERS[user["campus"]]


class NewTicket(BaseModel):
    ask_id: uuid.UUID
    note: str = Field("", max_length=1000)


@app.post("/api/tickets")
async def new_ticket(body: NewTicket, user=Depends(me)):
    try:
        async with db.campus_tx(user["campus"]) as conn:
            row = await (await conn.execute("SELECT * FROM asks WHERE id=%s AND student=%s", (body.ask_id, user["id"]))).fetchone()
            if not row:
                raise HTTPException(404, "We could not find that question.")
            p = row["payload"]
            evidence = [{"title": s["title"], "document_id": s["document_id"], "lines": [l["text"] for l in s["lines"]]} for s in p["sources"]]
            return await tickets.create(conn, user["campus"], user["id"], row["question"], body.note.strip(), p["reason"] or "student_request", p["office"], evidence, f"ask:{body.ask_id}")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Tickets are paused right now. Nothing was sent. Please try again soon or contact the office.")


@app.get("/api/tickets")
async def my_tickets(user=Depends(me)):
    async with db.campus_tx(user["campus"]) as conn:
        return await (await conn.execute("""SELECT t.number,t.question,t.note,t.status,t.reply,t.created_at,t.updated_at,d.name office FROM tickets t JOIN departments d ON d.id=t.department_id AND d.campus_id=t.campus_id
                                            WHERE t.student=%s ORDER BY t.id DESC LIMIT 50""", (user["id"],))).fetchall()


@app.get("/api/documents/{doc_id}")
async def document(doc_id: int, user=Depends(me)):
    async with db.campus_tx(user["campus"]) as conn:
        doc = await (await conn.execute("SELECT id,title,period,topics,department_id,status,effective_from,effective_to,source_url,last_checked,approved_at,supersedes_id FROM documents WHERE id=%s", (doc_id,))).fetchone()
        if not doc or (user["role"] == "student" and doc["status"] in ("draft", "archived")):
            raise HTTPException(404, "Document not found.")
        doc["passages"] = await (await conn.execute("SELECT id,page,heading,lines,outdated_lines,link_only FROM passages WHERE document_id=%s ORDER BY ordinal", (doc_id,))).fetchall()
        return doc


@app.get("/api/documents/{doc_id}/file")
async def document_file(doc_id: int, user=Depends(me)):
    if config.PUBLIC_DEMO:
        raise HTTPException(404, "Please open the document from its official link.")
    async with db.campus_tx(user["campus"]) as conn:
        doc = await (await conn.execute("SELECT file_path,status FROM documents WHERE id=%s", (doc_id,))).fetchone()
    if not doc or (user["role"] == "student" and doc["status"] in ("draft", "archived")):
        raise HTTPException(404, "Document not found.")
    path = Path(doc["file_path"])
    if path.suffix.lower() != ".pdf":
        raise HTTPException(404, "This source is a web page. Please open its original link.")
    return FileResponse(path, media_type="application/pdf", content_disposition_type="inline", filename=path.name)


# Staff inbox
@app.get("/api/staff/tickets")
async def staff_tickets(user=Depends(staff)):
    async with db.campus_tx(user["campus"]) as conn:
        rows = await (await conn.execute("""SELECT t.*, d.name office FROM tickets t JOIN departments d ON d.id=t.department_id AND d.campus_id=t.campus_id
                                            WHERE NOT %s OR t.student IS NULL OR right(t.student,8)=%s
                                            ORDER BY (t.status='resolved'), t.id DESC LIMIT 200""", (config.PUBLIC_DEMO, user["id"][-8:]))).fetchall()
        offices = await (await conn.execute("SELECT id,name FROM departments ORDER BY name")).fetchall()
    for r in rows:
        r.pop("idem_key"), r.pop("campus_id")
        if config.PUBLIC_DEMO and r["kind"] == "document_issue":
            r["note"] = ""  # it quotes the question of whoever found the conflict
    return {"tickets": rows, "offices": offices}


class TicketUpdate(BaseModel):
    status: str | None = Field(None, pattern="^(in_progress|resolved)$")
    reply: str | None = Field(None, max_length=2000)
    office: str | None = None


@app.post("/api/staff/tickets/{ticket_id}")
async def update_ticket(ticket_id: int, body: TicketUpdate, user=Depends(staff)):
    if body.status == "resolved" and not (body.reply or "").strip():
        raise HTTPException(400, "Write a reply before resolving the ticket.")
    async with db.campus_tx(user["campus"]) as conn:
        if body.office and not await (await conn.execute("SELECT 1 FROM departments WHERE id=%s", (body.office,))).fetchone():
            raise HTTPException(400, "Unknown office.")
        row = await (await conn.execute("""UPDATE tickets SET status=coalesce(%s,status), reply=coalesce(%s,reply), department_id=coalesce(%s,department_id),
                                           routed_by=CASE WHEN %s::text IS NULL THEN routed_by ELSE 'staff' END, updated_at=now()
                                           WHERE id=%s AND (NOT %s OR right(student,8)=%s) RETURNING number,status""",
                                        (body.status, body.reply, body.office, body.office, ticket_id, config.PUBLIC_DEMO, user["id"][-8:]))).fetchone()
        if not row:
            raise HTTPException(404, "Ticket not found.")
        await db.audit(conn, user["campus"], user["id"], "ticket.updated", {"ticket": row["number"], "status": body.status, "office": body.office})
        return row


def not_public():
    if config.PUBLIC_DEMO:
        raise HTTPException(403, "This is turned off on the public demo. It works when you run Pramaan yourself.")


# Documents
@app.get("/api/admin/documents")
async def all_documents(user=Depends(admin)):
    async with db.campus_tx(user["campus"]) as conn:
        docs = await (await conn.execute("""SELECT d.id,d.title,d.period,d.topics,d.status,d.effective_from,d.effective_to,d.source_url,d.approved_by,d.approved_at,d.supersedes_id,d.last_checked,o.name office,
            (d.effective_to IS NOT NULL AND d.effective_to<=now()) expired, (SELECT count(*) FROM passages p WHERE p.document_id=d.id) passages FROM documents d JOIN departments o ON o.id=d.department_id AND o.campus_id=d.campus_id ORDER BY (d.status<>'draft'), d.id DESC""")).fetchall()
        offices = await (await conn.execute("SELECT id,name FROM departments ORDER BY name")).fetchall()
        log = await (await conn.execute("SELECT actor,action,detail,at FROM audit_log WHERE action NOT LIKE 'question.%%' ORDER BY id DESC LIMIT 30")).fetchall()
    return {"documents": docs, "offices": offices, "topics": config.TOPICS, "log": log}


@app.post("/api/admin/documents", dependencies=[Depends(not_public)])
async def upload(file: UploadFile = File(...), title: str = Form(..., min_length=3, max_length=200), topics: str = Form(...), office: str = Form(...), period: str = Form("", max_length=60),
                 effective_from: str = Form(""), effective_to: str = Form(""), source_url: str = Form("", max_length=500), supersedes: int | None = Form(None), user=Depends(admin)):
    chosen = [t for t in topics.split(",") if t in config.TOPICS]
    suffix = Path(file.filename or "").suffix.lower()
    if not chosen:
        raise HTTPException(400, "Choose at least one topic.")
    if suffix not in (".pdf", ".html", ".txt"):
        raise HTTPException(400, "Upload a PDF, HTML or text file.")
    if source_url and not re.match(r"^https?://", source_url):
        raise HTTPException(400, "The source link must start with http:// or https://.")
    data = await file.read(15_000_001)
    if len(data) > 15_000_000:
        raise HTTPException(400, "The file is larger than 15 MB.")
    try:
        start, end = (datetime.fromisoformat(d + "T00:00:00+05:30") if d else None for d in (effective_from, effective_to))
    except ValueError:
        raise HTTPException(400, "Enter dates as YYYY-MM-DD.")
    folder = Path(config.DATA_DIR) / "uploads" / user["campus"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (uuid.uuid4().hex + suffix)
    path.write_bytes(data)
    meta = dict(title=title, period=period, topics=chosen, department_id=office, effective_from=start, effective_to=end, source_url=source_url, supersedes_id=supersedes)
    try:
        async with db.campus_tx(user["campus"]) as conn:
            if supersedes and not await (await conn.execute("SELECT 1 FROM documents WHERE id=%s", (supersedes,))).fetchone():
                raise HTTPException(400, "The document to replace was not found.")
            if not await (await conn.execute("SELECT 1 FROM departments WHERE id=%s", (office,))).fetchone():
                raise HTTPException(400, "Unknown office.")
            doc = await ingest.store_document(conn, user["campus"], meta, path, user["id"])
            await db.audit(conn, user["campus"], user["id"], "document.uploaded", {"document": doc, "title": title})
    except HTTPException:
        path.unlink(missing_ok=True)
        raise
    except Exception:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "We could not read this file. It may be a scan or damaged.")
    return {"id": doc}


async def _change(user, action):
    try:
        async with db.campus_tx(user["campus"]) as conn:
            versions = await action(conn)
    except documents.NotAllowed as e:
        raise HTTPException(400, str(e))
    await store.set_versions(user["campus"], versions)  # after the change is saved
    return {"ok": True}


@app.post("/api/admin/documents/{doc_id}/publish")
async def publish(doc_id: int, user=Depends(admin)):
    return await _change(user, lambda c: documents.publish(c, user["campus"], doc_id, user["id"]))


@app.post("/api/admin/documents/{doc_id}/archive", dependencies=[Depends(not_public)])
async def archive(doc_id: int, user=Depends(admin)):
    return await _change(user, lambda c: documents.archive(c, user["campus"], doc_id, user["id"]))


class Mark(BaseModel):
    line: int
    outdated: bool


@app.post("/api/admin/passages/{passage_id}/mark", dependencies=[Depends(not_public)])
async def mark(passage_id: int, body: Mark, user=Depends(admin)):
    return await _change(user, lambda c: documents.mark_line(c, user["campus"], passage_id, body.line, body.outdated, user["id"]))


# Operations
@app.get("/api/ops")
async def operations(user=Depends(staff)):
    switches = await store.call(lambda c: c.mget([store.switch_key(s) for s in store.SWITCHES]))
    beat = await store.call(lambda c: c.get("worker:beat"))
    out = {"redis": switches is not None, "worker": bool(beat), "demo": config.DEMO_MODE, "ai_mode": config.AI_MODE, "switches": {s: bool(v) for s, v in zip(store.SWITCHES, switches or [None] * 4)}, "database": True}
    try:
        async with db.campus_tx(user["campus"]) as conn:
            q = lambda sql: conn.execute(sql)
            out["hour"] = await (await q("""SELECT count(*) questions, count(*) FILTER (WHERE source IN ('cache','shared')) cached, percentile_cont(0.5) WITHIN GROUP (ORDER BY ms)::int p50,
                percentile_cont(0.95) WITHIN GROUP (ORDER BY ms)::int p95 FROM asks WHERE at>now()-interval '1 hour' AND student<>'cache-warmer'""")).fetchone()
            out["outcomes"] = await (await q("SELECT outcome, reason, count(*) n FROM asks WHERE at>now()-interval '1 hour' AND student<>'cache-warmer' GROUP BY 1,2 ORDER BY 3 DESC")).fetchall()
            out["tickets"] = await (await q("SELECT status, count(*) n FROM tickets GROUP BY 1")).fetchall()
            out["jobs"] = await (await q("SELECT kind,status,attempts,last_error,run_at FROM jobs WHERE status IN ('ready','running','dead') ORDER BY id DESC LIMIT 10")).fetchall()
            out["ai"] = await (await q("""SELECT model, count(*) calls, count(*) FILTER (WHERE NOT ok) failed, percentile_cont(0.5) WITHIN GROUP (ORDER BY ms)::int p50, sum(cost_usd)::float cost
                FROM ai_calls WHERE at>now()-interval '1 hour' GROUP BY 1 ORDER BY 2 DESC""")).fetchall()
            out["log"] = await (await q("SELECT actor,action,detail,at FROM audit_log ORDER BY id DESC LIMIT 15")).fetchall()
    except Exception:
        out["database"] = False
    return out


class Switch(BaseModel):
    name: str
    broken: bool


@app.post("/api/ops/switch")
async def switch(body: Switch, user=Depends(staff)):
    if not config.DEMO_MODE or body.name not in store.SWITCHES:
        raise HTTPException(400, "This switch is not available.")
    key = store.switch_key(body.name)
    await store.call(lambda c: c.set(key, "1", ex=1800) if body.broken else c.delete(key))
    async with db.campus_tx(user["campus"]) as conn:
        await db.audit(conn, user["campus"], user["id"], "demo.switch", {"part": body.name, "broken": body.broken})
    return {"ok": True}


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.middleware("http")
async def safe_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin"})
    return response


if config.WEB_DIR and Path(config.WEB_DIR).is_dir():
    app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True))
