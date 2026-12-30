"""Does search bring back a passage with the expected fact? No AI cost."""
import asyncio, json, sys
from app import config, db, rules, search
from eval.run_eval import WHO, has
async def main():
    await db.open_pool(config.DATABASE_URL)
    cases = [c for c in json.load(open("eval/questions.json", encoding="utf-8")) if c["kind"] in ("fact", "conflict") and c["q"].isascii() and (c["form"] == "original" or "all" in sys.argv)]
    for k, per in [(9, 9), (9, 4), (12, 4), (12, 5), (14, 4), (16, 5)]:
        search.PER_DOCUMENT = per; hit, miss, size = 0, [], 0
        for c in cases:
            camp, prog, batch = WHO[c["who"]]; prog, batch = rules.audience(c["q"], prog, batch); v = await search.meaning(c["q"])
            async with db.campus_tx(camp) as conn: ps = await search.search(conn, c["q"], v, prog, batch, k)
            text = " ".join(" ".join(p["lines"]) for p in ps); size += len(text)
            if all(has(text, m) for m in c["must"].split("&") if m[0] != "!"): hit += 1
            else: miss.append(c["q"][:60] + " | " + c["must"])
        print(k, per, f"{hit}/{len(cases)}", size // len(cases), "chars"); 
        if k in (12, 16): print("   ", "\n    ".join(miss[:14]))
asyncio.run(main())
