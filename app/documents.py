"""Publishing rules. A document reaches students only after a person approves it."""
from psycopg.types.json import Jsonb

from . import db


class NotAllowed(Exception):
    pass


async def bump_topics(conn, campus: str, topics: list[str]) -> dict:
    """Raise topic versions, so cached answers on these topics stop being used."""
    cur = await conn.execute("UPDATE topic_versions SET version=version+1 WHERE topic=ANY(%s) RETURNING topic, version", (topics,))
    return {r["topic"]: r["version"] for r in await cur.fetchall()}


async def publish(conn, campus: str, doc_id: int, actor: str) -> dict:
    doc = await (await conn.execute("SELECT * FROM documents WHERE id=%s FOR UPDATE", (doc_id,))).fetchone()
    if not doc:
        raise NotAllowed("Document not found on this campus.")
    if doc["status"] != "draft":
        raise NotAllowed("Only a draft can be published.")
    await conn.execute("UPDATE documents SET status='approved', approved_by=%s, approved_at=now() WHERE id=%s", (actor, doc_id))
    topics = set(doc["topics"])
    if doc["supersedes_id"]:
        old = await (await conn.execute("UPDATE documents SET status='superseded' WHERE id=%s RETURNING topics", (doc["supersedes_id"],))).fetchone()
        topics |= set(old["topics"] if old else [])
    versions = await bump_topics(conn, campus, sorted(topics))
    await db.audit(conn, campus, actor, "document.published", {"document": doc_id, "title": doc["title"], "replaces": doc["supersedes_id"]})
    if actor != "setup":
        await conn.execute("INSERT INTO jobs (campus_id,kind,payload) VALUES (%s,'warm_cache',%s)", (campus, Jsonb({"topics": sorted(topics)})))
    return versions


async def restore_demo_notice(conn, campus: str) -> dict:
    """Public demo only: ten minutes after someone publishes the extended fee notice, make it a draft again."""
    doc = await (await conn.execute("""UPDATE documents SET status='draft', approved_by=NULL, approved_at=NULL
        WHERE title LIKE 'Semester Fee Notice%%(Extended)' AND status='approved' AND approved_at<now()-interval '10 minutes' RETURNING supersedes_id, topics""")).fetchone()
    if not doc:
        return {}
    await conn.execute("UPDATE documents SET status='approved' WHERE id=%s", (doc["supersedes_id"],))
    await db.audit(conn, campus, "demo", "demo.notice_restored", {})
    return await bump_topics(conn, campus, doc["topics"])


async def archive(conn, campus: str, doc_id: int, actor: str) -> dict:
    doc = await (await conn.execute("UPDATE documents SET status='archived' WHERE id=%s AND status<>'archived' RETURNING topics,title", (doc_id,))).fetchone()
    if not doc:
        raise NotAllowed("Document not found, or already archived.")
    await db.audit(conn, campus, actor, "document.archived", {"document": doc_id, "title": doc["title"]})
    return await bump_topics(conn, campus, doc["topics"])


async def mark_line(conn, campus: str, passage_id: int, line: int, outdated: bool, actor: str) -> dict:
    row = await (await conn.execute("SELECT p.*, d.topics FROM passages p JOIN documents d ON d.id=p.document_id WHERE p.id=%s FOR UPDATE OF p", (passage_id,))).fetchone()
    if not row or not 1 <= line <= len(row["lines"]):
        raise NotAllowed("Line not found on this campus.")
    marked = set(row["outdated_lines"]) | {line} if outdated else set(row["outdated_lines"]) - {line}
    await conn.execute("UPDATE passages SET outdated_lines=%s WHERE id=%s", (sorted(marked), passage_id))
    await db.audit(conn, campus, actor, "line.marked_outdated" if outdated else "line.restored", {"passage": passage_id, "line": line, "text": row["lines"][line - 1][:200]})
    return await bump_topics(conn, campus, row["topics"])
