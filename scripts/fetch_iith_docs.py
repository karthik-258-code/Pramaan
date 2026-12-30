"""Download the public IIT Hyderabad documents from their official links into data/iith.

They are not in this repository because they belong to IIT Hyderabad. The originals may have changed since 31 December 2026.
"""
import re
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUS_SHEET = "https://docs.google.com/spreadsheets/d/e/2PACX-1vROtGw_a8gXaPJvjMHTafnrCPtbBbUB1WmuOYM-SXPtn6CrIbc--p4JBru_WBxBRaHkLwzFWaQD7WrJ/pubhtml/sheet?headers=false&gid=2079234098"


def main():
    folder = ROOT / "data" / "iith"
    folder.mkdir(parents=True, exist_ok=True)
    rows = re.findall(r"^\| ([\w.-]+\.(?:pdf|html)) \|.*?(https://\S+) \|$", (ROOT / "data" / "SOURCES.md").read_text(encoding="utf-8"), re.M)
    failed = 0
    for name, url in rows:
        if name == "bus-schedule.html":
            url = BUS_SHEET
        if m := re.search(r"docs\.google\.com/document/d/([\w-]{20,})/edit", url):
            url = f"https://docs.google.com/document/d/{m[1]}/export?format=pdf"
        try:
            request = urllib.request.Request(urllib.parse.quote(url, safe=":/?&=%()'"), headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(request, timeout=90).read()
            if name.endswith(".pdf") and not data.startswith(b"%PDF"):
                raise ValueError("this is not a PDF any more")
            (folder / name).write_bytes(data)
            print(f"saved   {name}")
        except Exception as error:
            failed += 1
            print(f"FAILED  {name}: {error}")
    print(f"{len(rows) - failed} of {len(rows)} saved. Now start Pramaan with a reset to load them.")


if __name__ == "__main__":
    main()
