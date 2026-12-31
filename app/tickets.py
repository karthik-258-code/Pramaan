"""Tickets and their delivery job are saved together, so neither can exist without the other."""
from psycopg.types.json import Jsonb

from . import db, store

MAX_ATTEMPTS = 6


async def create(conn, campus: str, student: str | None, question: str, note: str, reason: str, office: dict, evidence: list, idem: str, kind: str = "question") -> dict:
    row = await (await conn.execute(
        """INSERT INTO tickets (campus_id,kind,student,question,note,reason,evidence,department_id,routed_by,idem_key) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (campus_id, idem_key) DO NOTHING RETURNING id, number, status""",
        (campus, kind, student, question, note, reason, Jsonb(evidence), office["id"], office["routed_by"], idem))).fetchone()
    if not row:
        return await (await conn.execute("SELECT id, number, status FROM tickets WHERE idem_key=%s", (idem,))).fetchone()
    await conn.execute("INSERT INTO jobs (campus_id,kind,payload) VALUES (%s,'deliver_ticket',%s)", (campus, Jsonb({"ticket": row["id"]})))
    await db.audit(conn, campus, student or "system", "ticket.created", {"ticket": row["number"], "office": office["id"], "kind": kind})
    return row


async def report_conflict(conn, campus: str, r: dict):
    docs = sorted({s["document_id"] for s in r["sources"]})
    titles = " and ".join(sorted({s["title"] for s in r["sources"]}))
    evidence = [{"title": s["title"], "document_id": s["document_id"], "lines": [l["text"] for l in s["lines"]]} for s in r["sources"]]
    await create(conn, campus, None, f"Two approved documents disagree: {titles}", f"Found while answering: {r['question']}", "conflict", r["office"], evidence, f"conflict:{r['topic']}:{docs}", "document_issue")


async def deliver(conn, campus: str, ticket_id: int):
    """In this prototype the department inbox is inside Pramaan. A real connector would be called here."""
    owner = await (await conn.execute("SELECT student FROM tickets WHERE id=%s", (ticket_id,))).fetchone()
    store.visitor.set((owner["student"] or "")[-8:] if owner else "")
    if "ticket_routing" in await store.broken():
        raise RuntimeError("Ticket routing is unavailable")
    row = await (await conn.execute("UPDATE tickets SET status='delivered', updated_at=now() WHERE id=%s AND status IN ('saved','needs_attention') RETURNING number, department_id", (ticket_id,))).fetchone()
    if row:
        await db.audit(conn, campus, "worker", "ticket.delivered", {"ticket": row["number"], "office": row["department_id"]})
