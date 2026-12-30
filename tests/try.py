"""Ask a few questions and print what a student would see. Usage: python -m tests.try < questions"""
import asyncio, sys
from app import ai, answer, config, db, search
async def main():
    await db.open_pool(config.DATABASE_URL); await ai.start(); await search.meaning('warm')
    rows = [l.strip().split("|") for l in sys.stdin if l.strip()]
    async def one(r):
        who = {"s": ("iith", "UG", 202507), "g": ("iith", None, None), "n": ("nilgiri", "UG", 202507)}[r[0]]
        return r, await answer.ask(who[0], "try", r[1], who[1], who[2], use_cache=False)
    for r, a in await asyncio.gather(*(one(r) for r in rows)):
        print(f"\n[{r[0]}] {r[1]}\n  {a['outcome']}{'/' + a['reason'] if a['reason'] else ''} {'CONFLICT' if a['conflict'] else ''} {a['ms']}ms office={a['office']['name']} model={(a['model'] or '-').split('/')[-1]}\n  {a['answer']}")
        for s in a["sources"][:3] + a["older"]: print("    -", s["title"], "p", s["page"], [l["text"][:110] for l in s["lines"]][:3])
    await asyncio.sleep(1)
asyncio.run(main())
