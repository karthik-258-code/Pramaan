"""Another AI rewords each question twice, the way students type. Saved once, then never edited."""
import asyncio, json, sys
from app import ai, config, db
config.MODELS["zai-org/GLM-5.4"] = (1.4, 4.4, {"chat_template_kwargs": {"enable_thinking": False}})
ai.breakers["zai-org/GLM-5.4"] = ai.Breaker()
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["a", "b"], "properties": {"a": {"type": "string"}, "b": {"type": "string"}}}
PROMPT = """Reword a question from an Indian university student. Keep the exact meaning, names, numbers, dates, batch, programme and category. Do not answer it.
a: a natural full sentence using different words. b: short and casual, as typed quickly on a phone, with no capital letters and maybe one small typing mistake that does not touch names or numbers.
Keep the language of the question. Return JSON with keys a and b."""
async def main():
    await db.open_pool(config.DATABASE_URL); await ai.start()
    rows = [l.strip() for l in open("eval/questions.txt", encoding="utf-8") if l.strip() and l[0] != "#"]
    gate = asyncio.Semaphore(12)
    async def one(i, line):
        who, kind, must, q = line.split("|", 3)
        base = {"base": i, "who": who, "kind": kind, "must": must}
        out = [{**base, "form": "original", "q": q}]
        async with gate:
            for _ in range(3):
                try:
                    r = await ai.complete("zai-org/GLM-5.4", PROMPT, q, 40, SCHEMA)
                    return out + [{**base, "form": "reworded", "q": r["a"]}, {**base, "form": "typed", "q": r["b"]}]
                except ai.AIUnavailable as e: err = e
        print("no rewording:", q, err); return out
    done = [x for xs in await asyncio.gather(*(one(i, l) for i, l in enumerate(rows, 1))) for x in xs]
    json.dump(done, open("eval/questions.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(done)); [print(d["q"]) for d in done[60:75]]
    await asyncio.sleep(1)
asyncio.run(main())
