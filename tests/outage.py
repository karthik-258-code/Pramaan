"""Really stops containers and checks what a student gets. Run on the host: python tests/outage.py (needs the stand-in AI)."""
import json, subprocess, sys, time, urllib.request, uuid, http.cookiejar
API = "http://127.0.0.1:8080/api"
def docker(*a): subprocess.run(["docker", *a], check=True, capture_output=True)
def person(name):
    o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def call(path, body=None):
        req = urllib.request.Request(API + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"})
        t = time.perf_counter()
        try: r = o.open(req, timeout=25); out, code = json.loads(r.read()), r.status
        except urllib.error.HTTPError as e: out, code = json.loads(e.read() or b"{}"), e.code
        return code, out, int((time.perf_counter() - t) * 1000)
    call("/session", {"person": name}); return call
ok = True
def check(name, passed, detail):
    global ok; ok &= passed; print("PASS" if passed else "FAIL", name, "|", detail, flush=True)
s = person("iith-student"); tag = uuid.uuid4().hex[:5]
known = f"mess rebate minimum days {tag}"; s("/ask", {"question": known}); time.sleep(1)
ask = lambda q: s("/ask", {"question": q})

docker("stop", "-t", "1", "pramaan-redis-1")
c, a, ms = ask(known); check("cache down, known question", c == 200 and a["source"] == "cache", f"{a.get('source')} from PostgreSQL copy, {ms} ms")
c, a, ms = ask(f"mess refund semester {tag}"); check("cache down, new question", c == 200 and a["outcome"] == "answer", f"{a.get('outcome')}, {ms} ms")
docker("start", "pramaan-redis-1"); time.sleep(5); ask(known)

docker("stop", "-t", "1", "pramaan-db-1")
c, a, ms = ask(known); check("database down, known question", c == 200 and a["source"] == "cache", f"{a.get('source')}, {ms} ms")
c, a, ms = ask(f"hostel guest rule {tag}"); check("database down, new question", c == 200 and a["outcome"] == "unavailable" and "@" in a["office"]["contact"], f"shows {a.get('office', {}).get('contact')}, {ms} ms")
c, b, ms = s("/tickets", {"ask_id": str(uuid.uuid4())}); check("database down, ticket", c == 503 and "Nothing was sent" in b["detail"], b.get("detail", ""))
docker("start", "pramaan-db-1"); t = time.time(); good = False
while time.time() - t < 40 and not good: time.sleep(1); c, a, _ = ask(f"hostel guest rule {tag} {time.time()}"); good = c == 200 and a["outcome"] == "answer"
check("database back", good, f"recovered in {time.time()-t:.0f} s without a restart")
t, streak, seen = time.time(), 0, set()
while time.time() - t < 40 and streak < 20:
    code = s("/tickets")[0]; seen.add(code); streak = streak + 1 if code == 200 else 0
    if code != 200: time.sleep(0.5)
check("both API copies reconnect", streak == 20 and seen <= {200, 503}, f"steady after {time.time()-t:.0f} s, only clear 'try again' replies before that")
docker("stop", "-t", "1", "pramaan-api-2"); codes = [ask(f"bus timing {tag} {i}")[0] for i in range(12)]
check("one API copy killed", codes.count(200) == 12, f"{codes.count(200)} of 12 answered"); docker("start", "pramaan-api-2")

docker("stop", "-t", "1", "pramaan-worker-1")
_, a, _ = ask(f"warden room repair {tag}"); c, tk, _ = s("/tickets", {"ask_id": a["id"]}); time.sleep(2)
status = lambda: next(x["status"] for x in s("/tickets")[1] if x["number"] == tk["number"])
before = status(); docker("start", "pramaan-worker-1"); t = time.time()
while time.time() - t < 30 and status() != "delivered": time.sleep(1)
check("worker down, ticket kept", before == "saved" and status() == "delivered", f"{before}, then {status()} {time.time()-t:.0f} s after restart")
sys.exit(not ok)
