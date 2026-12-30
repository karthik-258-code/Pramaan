"""Find passages by keyword and by meaning, using only documents that are valid now."""
from . import store
from .embed import embed_query

PASSAGES, PER_DOCUMENT = 12, 5
VALID = "d.status='approved' AND (d.effective_from IS NULL OR d.effective_from<=now()) AND (d.effective_to IS NULL OR d.effective_to>now())"
OLD = "(d.status='superseded' OR (d.status='approved' AND d.effective_to<=now()))"
SYNONYMS = {"itr": "income tax return", "mcm": "merit cum means scholarship", "wifi": "wi-fi internet", "summer break": "vacation", "marksheet": "grade card", "mark sheet": "grade card",
            "bonafide": "bonafide certificate", "patancheru": "patanchervu", "kettle": "heating element appliance", "heater": "heating element", "late fee": "penalty fine late registration", "sem": "semester",
            "last date": "deadline", "begin": "commence", "start": "commence", "id card": "identity card", "online": "financial registration sbi collect", "not solve": "escalation chain resolved dean", "not resolved": "escalation chain", "maximum time": "maximum permissible time", "ticket": "fare"}
SQL = """
WITH q AS (SELECT to_tsquery('english', coalesce(nullif(replace(plainto_tsquery('english', %(text)s)::text, '&', '|'), ''), 'zzzz')) tq, %(vec)s::vector v),
pool AS (SELECT p.id, p.tsv, p.embedding FROM passages p JOIN documents d ON d.id=p.document_id
         WHERE {valid} AND (p.programme IS NULL OR %(prog)s::text IS NULL OR p.programme=%(prog)s)
           AND (p.batch_from IS NULL OR %(batch)s::int IS NULL OR %(batch)s BETWEEN p.batch_from AND p.batch_to)),
kw AS (SELECT id, row_number() OVER (ORDER BY ts_rank(tsv, tq, 1) DESC, id) n FROM pool, q WHERE tsv @@ tq ORDER BY n LIMIT 30),
me AS (SELECT id, 1-(embedding <=> v) sim, row_number() OVER (ORDER BY embedding <=> v, id) n FROM pool, q WHERE v IS NOT NULL ORDER BY n LIMIT 30)
SELECT s.id, p.heading, p.lines, p.outdated_lines, p.page, p.link_only, p.programme, p.batch_from, p.batch_to, coalesce(me.sim, 0)::float sim, kw.n AS kw_rank,
       d.id doc_id, d.title, d.period, d.topics, d.department_id, d.source_url, d.effective_from, d.effective_to, d.last_checked, d.approved_at, d.status
FROM (SELECT id, coalesce(1.0/(50+kw.n),0)+coalesce(1.3/(50+me.n),0) score FROM kw FULL JOIN me USING (id)) s
JOIN passages p ON p.id=s.id JOIN documents d ON d.id=p.document_id LEFT JOIN kw ON kw.id=s.id LEFT JOIN me ON me.id=s.id
ORDER BY s.score DESC, s.id LIMIT %(k)s"""


async def meaning(question: str) -> str | None:
    """Computed before a database connection is taken, so slow work never holds one."""
    if "meaning_search" in await store.broken():
        return None
    try:
        return await embed_query(question)
    except Exception:
        return None


async def search(conn, question: str, vec: str | None, programme: str | None, batch: int | None, k: int = PASSAGES, old: bool = False) -> list[dict]:
    low = question.lower()
    text = question + " " + " ".join(v for w, v in SYNONYMS.items() if w in low)
    cur = await conn.execute(SQL.format(valid=OLD if old else VALID), {"text": text, "vec": vec, "prog": programme, "batch": batch, "k": 40})
    rows, per_doc = [], {}
    for row in await cur.fetchall():  # one long handbook must not push out every other document
        per_doc[row["doc_id"]] = per_doc.get(row["doc_id"], 0) + 1
        if per_doc[row["doc_id"]] <= PER_DOCUMENT and len(rows) < k:
            rows.append(row)
    return rows
