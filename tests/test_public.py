"""Rules for the public demo. Runs only when PUBLIC_DEMO=1, against a running copy."""
import io, os, time, uuid
import httpx, psycopg, pytest
from app import config

pytestmark = pytest.mark.skipif(not config.PUBLIC_DEMO, reason="only for the public demo")
API = os.environ.get("API", "http://localhost:10000")


def visitor():
    return httpx.Client(base_url=API, timeout=60)


def become(c, name):
    assert c.post("/api/session", json={"person": name}).status_code == 200
    return c


def ask(c, q):
    r = c.post("/api/ask", json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()


def test_page_and_headers():
    r = visitor().get("/")
    assert r.status_code == 200 and "Pramaan" in r.text and r.headers["x-frame-options"] == "DENY"


def test_documents_cannot_be_added_or_changed():
    c = become(visitor(), "nilgiri-admin")
    doc = next(d for d in c.get("/api/admin/documents").json()["documents"] if d["status"] == "approved")
    passage = c.get(f"/api/documents/{doc['id']}").json()["passages"][0]["id"]
    assert c.post("/api/admin/documents", files={"file": ("a.txt", io.BytesIO(b"x"))}, data={"title": "abc", "topics": "fees", "office": "accounts"}).status_code == 403
    assert c.post(f"/api/admin/documents/{doc['id']}/archive").status_code == 403
    assert c.post(f"/api/admin/passages/{passage}/mark", json={"line": 1, "outdated": True}).status_code == 403
    assert c.get(f"/api/documents/{doc['id']}/file").status_code == 404


def test_tickets_belong_to_one_visitor():
    a, b = visitor(), visitor()
    become(a, "nilgiri-student")
    n = a.post("/api/tickets", json={"ask_id": ask(a, f"library card {uuid.uuid4().hex[:6]}")["id"], "note": "private words"}).json()["number"]
    mine = next(t for t in become(a, "nilgiri-staff").get("/api/staff/tickets").json()["tickets"] if t["number"] == n)
    become(b, "nilgiri-staff")
    assert "private words" not in b.get("/api/staff/tickets").text
    assert b.post(f"/api/staff/tickets/{mine['id']}", json={"status": "resolved", "reply": "x"}).status_code == 404
    assert a.post(f"/api/staff/tickets/{mine['id']}", json={"status": "resolved", "reply": "Done"}).status_code == 200
    assert become(a, "nilgiri-student").get("/api/tickets").json()[0]["reply"] == "Done"


def test_breaking_the_ai_affects_only_that_visitor():
    a, b = visitor(), visitor()
    become(a, "nilgiri-staff").post("/api/ops/switch", json={"name": "ai_all", "broken": True})
    time.sleep(1)
    assert a.get("/api/ops").json()["switches"]["ai_all"] and not become(b, "nilgiri-staff").get("/api/ops").json()["switches"]["ai_all"]
    q = f"transport pass refund {uuid.uuid4().hex[:6]}"
    assert ask(a, q)["reason"] == "ai_unavailable"
    assert ask(b, q)["reason"] != "ai_unavailable"


def test_isolation_holds_with_one_database_user():
    with psycopg.connect(config.DATABASE_URL) as c:
        assert not c.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()[0]
        for t in ("documents", "tickets", "asks", "audit_log"):
            assert c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 0
        c.execute("SELECT set_config('app.campus','nilgiri',false)")
        assert {r[0] for r in c.execute("SELECT DISTINCT campus_id FROM documents")} == {"nilgiri"}
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute("UPDATE audit_log SET actor='x'")


def test_question_limit():
    c = become(visitor(), "nilgiri-student")
    codes = [c.post("/api/ask", json={"question": "fee last date"}, headers={"x-forwarded-for": "203.0.113.9"}).status_code for _ in range(20)]
    assert codes[0] == 200 and 429 in codes
