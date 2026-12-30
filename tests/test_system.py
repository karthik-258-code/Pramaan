"""Runs against the live local stack with the stand-in AI, so it costs nothing."""
import asyncio, io, os, time, uuid
import httpx, psycopg, pytest, redis
from app import config

API = os.environ.get("API", "http://localhost:8000")
r = redis.from_url(config.REDIS_URL, decode_responses=True)


def person(name):
    c = httpx.Client(base_url=API, timeout=30)
    assert c.post("/api/session", json={"person": name}).status_code == 200
    return c


def ask(c, q, **kw):
    res = c.post("/api/ask", json={"question": q, **kw})
    assert res.status_code == 200, res.text
    return res.json()


def rows(url, sql, campus=None):
    with psycopg.connect(url) as c:
        if campus:
            c.execute("SELECT set_config('app.campus', %s, false)", (campus,))
        return c.execute(sql).fetchall()


def wait(check, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.3)
    return False


# Campus isolation
def test_no_campus_means_no_rows():
    for t in ("documents", "passages", "tickets", "asks", "audit_log", "jobs", "answer_cache"):
        assert rows(config.DATABASE_URL, f"SELECT * FROM {t}") == []


def test_database_blocks_other_campus():
    assert {x[0] for x in rows(config.DATABASE_URL, "SELECT DISTINCT campus_id FROM documents", "nilgiri")} == {"nilgiri"}
    with psycopg.connect(config.DATABASE_URL) as c:
        c.execute("SELECT set_config('app.campus','nilgiri',false)")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("INSERT INTO audit_log (campus_id,actor,action) VALUES ('iith','x','x')")


def test_api_blocks_other_campus():
    doc = rows(config.ADMIN_DATABASE_URL, "SELECT id FROM documents WHERE campus_id='iith' AND status='approved' LIMIT 1")[0][0]
    assert person("iith-student").get(f"/api/documents/{doc}").status_code == 200
    n = person("nilgiri-admin")
    assert n.get(f"/api/documents/{doc}").status_code == 404
    assert n.get(f"/api/documents/{doc}/file").status_code == 404
    assert n.post(f"/api/admin/documents/{doc}/archive").status_code == 400


def test_same_question_has_separate_answers():
    q = f"mess rebate days {uuid.uuid4().hex[:5]}"
    ask(person("iith-student"), q)
    n = ask(person("nilgiri-student"), q)
    assert n["source"] != "cache"
    allowed = {x[0] for x in rows(config.ADMIN_DATABASE_URL, "SELECT id FROM documents WHERE campus_id='nilgiri'")}
    assert {s["document_id"] for s in n["sources"]} <= allowed


# Access
def test_roles_and_forged_session():
    s = person("iith-student")
    for path in ("/api/staff/tickets", "/api/admin/documents", "/api/ops"):
        assert s.get(path).status_code == 403
    assert person("iith-staff").get("/api/admin/documents").status_code == 403
    assert httpx.get(API + "/api/me").status_code == 401
    good = s.cookies["pramaan"]
    assert httpx.get(API + "/api/me", cookies={"pramaan": good[:-4] + "0000"}).status_code == 401


def test_audit_log_cannot_be_changed():
    for sql in ("UPDATE audit_log SET actor='x'", "DELETE FROM audit_log"):
        with psycopg.connect(config.DATABASE_URL) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("SELECT set_config('app.campus','iith',false)")
            c.execute(sql)


# Cache and publishing
def test_cache_and_publish_refreshes_only_that_topic():
    c, admin = person("nilgiri-student"), person("nilgiri-admin")
    tag = uuid.uuid4().hex[:5]
    fee, hostel = f"last date to pay semester fee {tag}", f"mess rebate absence days {tag}"
    ask(c, fee), ask(c, hostel)
    assert ask(c, fee)["source"] == ask(c, hostel)["source"] == "cache"
    up = admin.post("/api/admin/documents", files={"file": ("n.txt", io.BytesIO(b"Transport helpline\nThe route 9 bus stop has moved to the north gate from today."))}, data={"title": f"Bus stop note {tag}", "topics": "transport", "office": "transport"})
    assert up.status_code == 200, up.text
    q = f"where is the route 9 bus stop {tag}"
    before = ask(c, q)
    assert up.json()["id"] not in {s["document_id"] for s in before["sources"]}, "a draft must stay hidden"
    assert c.get(f"/api/documents/{up.json()['id']}").status_code == 404
    assert admin.post(f"/api/admin/documents/{up.json()['id']}/publish").status_code == 200
    after = ask(c, q)
    assert after["source"] != "cache" and up.json()["id"] in {s["document_id"] for s in after["sources"]}
    assert admin.post(f"/api/admin/documents/{up.json()['id']}/publish").status_code == 400
    assert admin.post(f"/api/admin/documents/{up.json()['id']}/archive").status_code == 200
    assert up.json()["id"] not in {s["document_id"] for s in ask(c, q)["sources"]}
    r.flushdb()  # versions must come back from the database
    assert ask(c, q)["outcome"]


def test_lost_refresh_message_heals_itself():
    c, q = person("nilgiri-student"), f"transport pass refund {uuid.uuid4().hex[:5]}"
    ask(c, q)
    assert ask(c, q)["source"] == "cache"
    with psycopg.connect(config.ADMIN_DATABASE_URL) as d:  # the database changes, but Redis is never told
        d.execute("UPDATE topic_versions SET version=version+1 WHERE campus_id='nilgiri' AND topic='transport'")
    assert wait(lambda: ask(c, q)["source"] != "cache", 14)


def test_personal_questions_are_not_stored_or_cached():
    c, tag = person("iith-student"), uuid.uuid4().hex[:5]
    q = f"my roll number is CS25BTECH11023 when do classes start {tag}"
    a, b = ask(c, q), ask(c, q)
    assert a["personal_removed"] and b["source"] != "cache" and "CS25BTECH11023" not in str(b)
    assert not rows(config.ADMIN_DATABASE_URL, "SELECT 1 FROM asks WHERE question LIKE '%CS25BTECH11023%'")


def test_many_students_share_one_ai_call():
    q = f"minimum leave for mess rebate {uuid.uuid4().hex[:5]}"
    cookies = dict(person("iith-student").cookies)

    async def go():
        async with httpx.AsyncClient(base_url=API, cookies=cookies, timeout=30) as c:
            return [x.json()["source"] for x in await asyncio.gather(*(c.post("/api/ask", json={"question": q}) for _ in range(40)))]
    sources = asyncio.run(go())
    assert sources.count("ai") == 1, sources


# Tickets
def test_ticket_once_delivered_and_private():
    c = person("iith-student")
    a = ask(c, f"hostel room cooler repair {uuid.uuid4().hex[:5]}")
    first, second = (c.post("/api/tickets", json={"ask_id": a["id"], "note": "please help"}).json() for _ in range(2))
    assert first["number"] == second["number"]
    assert wait(lambda: any(t["number"] == first["number"] and t["status"] == "delivered" for t in c.get("/api/tickets").json()))
    assert person("iith-student").get("/api/tickets").json() == []
    assert person("iith-student").post("/api/tickets", json={"ask_id": a["id"]}).status_code == 404
    staff = person("iith-staff")
    t = next(t for t in staff.get("/api/staff/tickets").json()["tickets"] if t["number"] == first["number"])
    assert t["department_id"] == "hostel"
    assert staff.post(f"/api/staff/tickets/{t['id']}", json={"status": "resolved"}).status_code == 400
    assert staff.post(f"/api/staff/tickets/{t['id']}", json={"status": "resolved", "reply": "Fixed."}).status_code == 200
    assert c.get("/api/tickets").json()[0]["reply"] == "Fixed."


# Failures
@pytest.fixture
def switch():
    staff = person("iith-staff")
    used = []

    def flip(name, broken=True):
        used.append(name)
        assert staff.post("/api/ops/switch", json={"name": name, "broken": broken}).status_code == 200
        time.sleep(0.7)
    yield flip
    for n in set(used):
        flip(n, False)


def test_ai_down_gives_links_and_cache_still_works(switch):
    c, tag = person("iith-student"), uuid.uuid4().hex[:5]
    known = f"mess rebate minimum days {tag}"
    ask(c, known)
    switch("ai_all")
    assert ask(c, known)["source"] == "cache"
    a = ask(c, f"mess refund after semester {tag}")
    assert a["outcome"] == "links" and a["reason"] == "ai_unavailable" and a["sources"] and a["ms"] < 2000
    switch("ai_all", False)
    assert ask(c, f"mess refund after semester {tag}")["outcome"] == "answer", "a failure must not be cached"


def test_backup_model_takes_over(switch):
    switch("ai_primary")
    assert ask(person("iith-student"), f"mess rebate form {uuid.uuid4().hex[:5]}")["model"] == config.BACKUP_MODEL


def test_meaning_search_down(switch):
    switch("meaning_search")
    a = ask(person("iith-student"), f"mess rebate consecutive days {uuid.uuid4().hex[:5]}")
    assert a["outcome"] == "answer" and any("Mess" in s["title"] for s in a["sources"])


def test_routing_down_keeps_ticket_and_retries(switch):
    c = person("iith-student")
    switch("ticket_routing")
    a = ask(c, f"warden contact {uuid.uuid4().hex[:5]}")
    n = c.post("/api/tickets", json={"ask_id": a["id"]}).json()["number"]
    time.sleep(3)
    status = lambda: next(t["status"] for t in c.get("/api/tickets").json() if t["number"] == n)
    assert status() == "saved"
    switch("ticket_routing", False)
    assert wait(lambda: status() == "delivered", 40)
