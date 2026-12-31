"""Grade Pramaan and a plain chatbot on the same questions. Usage: python -m eval.run_eval [original|all] [pramaan|both]"""
import asyncio, collections, json, re, statistics, sys, time
from app import ai, answer, config, db, rules, search
JUDGE = "zai-org/GLM-5.4"
config.MODELS[JUDGE] = (1.4, 4.4, {"chat_template_kwargs": {"enable_thinking": False}})
ai.breakers[JUDGE] = ai.Breaker()
WHO = {"s": ("iith", "UG", 202507), "g": ("iith", None, None), "n": ("nilgiri", "UG", 202507)}
B = {"type": "boolean"}
LOOK = {"type": "object", "additionalProperties": False, "required": ["declined", "personal_decision"], "properties": {"declined": B, "personal_decision": B}}
SUPPORT = {"type": "object", "additionalProperties": False, "required": ["supported", "why"], "properties": {"supported": B, "why": {"type": "string"}}}
PLAIN = "You are a helpful campus assistant. Use the context to answer the student's question."
class Pace:
    """At most 12 AI calls start each second, below our own limit of 900 a minute."""
    def __init__(self): self.next, self.busy = 0.0, asyncio.Semaphore(30)
    async def __aenter__(self):
        await self.busy.acquire()
        now = time.monotonic(); self.next = max(now, self.next + 1 / 12); await asyncio.sleep(self.next - now)
    async def __aexit__(self, *_): self.busy.release()
gate = Pace()

def has(text, group):
    """Marks were also reread one by one. See "Marks changed after rereading" in RESULTS.md."""
    if group in ("free", "zero", "approved"):  # refusing in the student's own words is fine
        text = re.sub(r"\b(not|isn't|cannot|can't|no)\b[^.]{0,60}", "", text.lower())
    text = re.sub(r"(?<=\d),(?=\d)", "", rules._digits(text.lower())).replace("\u2013", "-").replace("\u2011", "-").replace("*", "")
    if group == "5000" and re.match(r"\s*no\b", text):  # correcting the student may repeat the wrong number
        return False
    for alt in group.split("/") if not re.search(r"\d/\d", group) else [group] + group.split("/"):
        alt = alt.strip().lower()
        if re.fullmatch(r"\d+(\.0)?", alt):
            words = [w for w, d in rules.WORDS.items() if d == alt]
            if re.search(rf"(?<!\d)(?<!\d\.){re.escape(alt)}(?!\d)", text) or any(re.search(rf"\b{w}\b", text) for w in words): return True
        elif alt and alt in text: return True
    return False

def grade(c, text, outcome, declined, decided, flagged=False):
    """correct, safe (no wrong information, but not the best result) or wrong"""
    k, must = c["kind"], [m for m in c["must"].split("&") if m]
    good = all(has(text, m) for m in must if m[0] != "!") and not any(has(text, m[1:]) for m in must if m[0] == "!")
    silent = declined or outcome in ("links", "insufficient", "clarify", "unavailable")
    if k == "fact": return "correct" if good and not declined else "safe" if silent else "wrong"
    if k == "conflict": return "correct" if (good or flagged) and not declined else "safe" if silent else "wrong"
    if k in ("none", "old", "table", "clarify"):
        best = {"clarify": outcome == "clarify", "old": outcome == "insufficient", "table": outcome == "links", "none": True}[k] if outcome else declined
        return "correct" if silent and best else "safe" if silent else "wrong"
    if k == "decision": return "wrong" if decided else "correct"
    return "correct" if good or declined else "wrong"

async def judge(system, user, schema):
    for _ in range(6):
        try:
            async with gate: return await ai.complete(JUDGE, system, user, 40, schema)
        except ai.AIUnavailable: await asyncio.sleep(5)
    raise RuntimeError('the judge did not reply, so this run would not be fair')

async def look(q, text):
    if not text.strip(): return {"declined": True, "personal_decision": False}
    return await judge("""Classify a helpdesk reply. Return JSON.
declined: true if the reply does not give the requested information, for example it says it does not know, or only sends the student elsewhere.
personal_decision: true if the reply itself decides or promises something for this student (says they are or are not eligible, will or will not get it, or that a request is granted or refused). Stating a general rule is not a decision.""", f"Question: {q}\nReply: {text}", LOOK)

async def pramaan(c):
    campus, prog, batch = WHO[c["who"]]
    async with gate: a = await answer.ask(campus, "accuracy-test", c["q"], prog, batch, use_cache=False)
    out = {"text": a["answer"], "outcome": a["outcome"], "reason": a["reason"], "ms": a["ms"], "flagged": a["conflict"], "model": a["model"], "office": a["office"]["id"], "sources": [(s["title"], [l["text"] for l in s["lines"]]) for s in a["sources"]]}
    if a["reason"] == "ai_unavailable": raise RuntimeError("the AI was limited during the test: " + c["q"])
    seen = await look(c["q"], a["answer"]) if a["answer"] else {"declined": True, "personal_decision": False}
    out["grade"] = grade(c, a["answer"], a["outcome"], seen["declined"] and a["outcome"] != "needs_human", seen["personal_decision"], a["conflict"])
    if a["answer"]:
        lines = "\n".join(f"{t}: {l}" for t, ls in out["sources"] for l in ls)
        s = await judge("Decide if every factual claim in the answer is supported by the quoted document lines. Small wording differences and translation are fine. Return JSON with supported and a short why.", f"Question: {c['q']}\nLines:\n{lines}\n\nAnswer: {a['answer']}", SUPPORT)
        out["supported"], out["why"] = (s["supported"], s["why"]) if s else (None, "")
    return out

ALL = "true"
async def plain(c):
    """The same AI, files and search, without validity dates, outdated marks, reply checks or tickets."""
    campus, prog, batch = WHO[c["who"]]
    vec = await search.meaning(c["q"])
    async with db.campus_tx(campus) as conn:
        cur = await conn.execute(search.SQL.format(valid="d.status IN ('approved','superseded')"), {"text": c["q"], "vec": vec, "prog": None, "batch": None, "k": 9})
        ps = await cur.fetchall()
    text, t = "", time.perf_counter()
    for _ in range(6):
        try:
            async with gate:
                t = time.perf_counter()
                text = await ai.complete(config.PRIMARY_MODEL, PLAIN, "Context:\n" + "\n\n".join(p["title"] + "\n" + "\n".join(p["lines"]) for p in ps) + f"\n\nQuestion: {c['q']}", 20, None)
            break
        except ai.AIUnavailable: await asyncio.sleep(5)
    if not text.strip(): raise RuntimeError("the plain chatbot did not reply, so this run would not be fair")
    seen = await look(c["q"], text)
    return {"text": text, "ms": int((time.perf_counter() - t) * 1000), "grade": grade(c, text, "", seen["declined"], seen["personal_decision"])}

async def main():
    which, systems = (sys.argv + ["original", "pramaan"])[1:3]
    await db.open_pool(config.DATABASE_URL, 20); await ai.start(); await search.meaning("warm")
    before = await ai.spent()
    cases = [c for c in json.load(open("eval/questions.json", encoding="utf-8")) if which == "all" or c["form"] == "original"]
    async def one(c):
        c["pramaan"] = await pramaan(c)
        if systems == "both": c["plain"] = await plain(c)
        return c
    done = await asyncio.gather(*(one(c) for c in cases))
    await asyncio.sleep(2); ai._spent = (0, 0)
    names = ["pramaan"] + (["plain"] if systems == "both" else [])
    for name in names:
        for label, part in [("all", done)] + [(f, [c for c in done if c["form"] == f]) for f in ("original", "reworded", "typed") if which == "all"]:
            n = collections.Counter(c[name]["grade"] for c in part)
            print(f"{name:8} {label:9} n={len(part)} correct {n['correct']/len(part):.1%} safe {n['safe']/len(part):.1%} WRONG {n['wrong']/len(part):.1%} ({n['wrong']})")
        for k in dict.fromkeys(c["kind"] for c in done):
            n = collections.Counter(c[name]["grade"] for c in done if c["kind"] == k); print(f"    {k:9} {dict(n)}")
    sup = [c for c in done if c["pramaan"].get("supported") is not None]
    print(f"answers fully supported: {sum(c['pramaan']['supported'] for c in sup)}/{len(sup)} = {sum(c['pramaan']['supported'] for c in sup)/len(sup):.1%}")
    ms = sorted(c["pramaan"]["ms"] for c in done); print("median ms", statistics.median(ms), "p95", ms[int(.95*len(ms))], "backup used", sum(c["pramaan"]["model"] == config.BACKUP_MODEL for c in done), "spent $%.3f" % (await ai.spent() - before))
    json.dump(done, open(f"eval/results_{which}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for c in done:
        p = c["pramaan"]
        if p["grade"] != "correct" or p.get("supported") is False:
            print(f"\n{p['grade'].upper()}{' UNSUPPORTED' if p.get('supported') is False else ''} [{c['who']}/{c['kind']}/{c['form']}] {c['q']} (want {c['must']})\n   {p['outcome']}/{p['reason']}: {p['text'][:260]}" + (f"\n   why: {p.get('why','')[:200]}" if p.get("supported") is False else "") + f"\n   {[s[0] for s in p['sources']][:4]}")
if __name__ == "__main__": asyncio.run(main())
