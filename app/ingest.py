"""Turn an approved file into numbered lines grouped into passages."""
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

from .embed import embed_passages

MAX_CHARS = 650
HEADING = re.compile(r"^(?:Note: |[A-G]-Q\s?\d+\s*:|\d+(?:\.\d+)+\.?\s+[A-Z]|\d\)\s+[A-Z]|For Mess |Terms:|Conditions:|Important Notes)|^[A-Z][A-Z &/|-]{5,60}$")
TOC_LINE = re.compile(r"\D[ .]+\d{1,3}$")
BLOCKS = ["p", "li", "div", "h1", "h2", "h3", "h4", "h5", "tr", "table", "ul", "ol", "br", "section"]


@dataclass
class Passage:
    heading: str
    lines: list[str]
    page: int | None = None
    link_only: bool = False
    programme: str | None = None
    batch_from: int | None = None
    batch_to: int | None = None


def clean(line: str) -> str:
    return re.sub(r"\s+", " ", line.replace("\u00a0", " ").replace("\x00", "")).strip()


def group(lines: list[tuple[int | None, str]], default: str = "") -> list[Passage]:
    out: list[Passage] = []
    heading, current, page = default, [], None

    def flush():
        nonlocal current
        if current and (len(current) > 1 or len(current[0]) > 25):
            out.append(Passage(heading, current, page))
        current = []

    for number, line in split_long(lines):
        is_heading = bool(HEADING.match(line)) or (line.endswith("?") and len(line) < 160)
        if is_heading or sum(map(len, current)) + len(line) > MAX_CHARS:
            flush()
            page = number
        if is_heading:
            heading = line[:200]
        if not current:
            page = number
        current.append(line)
    flush()
    return out


def split_long(lines):
    """Drop lines without words, and cut long paragraphs at sentence ends so citations stay short."""
    for number, line in lines:
        if not re.search(r"\w", line) or line.startswith("SAMPLE DOCUMENT -"):
            continue
        part = ""
        for sentence in re.split(r"(?<=[a-z\d)]\.) (?=[A-Z])", line):
            if part and len(part) + len(sentence) > 260:
                yield number, part
                part = sentence
            else:
                part = f"{part} {sentence}".strip()
        yield number, part


def html_lines(path: Path) -> list[str]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    root = soup.find(id="contents") or soup.main or soup.body
    for cell in root.find_all(["td", "th"]):
        for tag in cell.find_all(BLOCKS):
            tag.insert_after(" ")
            tag.unwrap()
        cell.append(" | ")
    for tag in root.find_all(BLOCKS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    # Newlines inside the page source are spaces. Only block tags start a new line.
    text = "".join(s if s == "\n" else re.sub(r"\s+", " ", s) for s in root.strings)
    lines = [clean(l).strip("| ").strip() for l in text.split("\n")]
    return [l for l in lines if l]


def fee_page(page: int, lines: list[str]) -> list[Passage]:
    """Undergraduate fee pages have three amounts per row. Read a page only if its totals add up."""
    title = next((l for l in lines if "::" in l or l.startswith(("PG Newly", "PhD Newly"))), "")
    programme = title.split(" ")[0] if title else None
    batch_from, batch_to = batch_range(title)
    base = dict(page=page, programme=programme, batch_from=batch_from, batch_to=batch_to)
    if programme == "UG":
        rows, label = [], ""
        for line in lines[lines.index(title) + 1:]:
            if line.startswith("Notes"):
                break
            m = re.match(r"^(.*?)\s*((?:\d[\d,]*\s+){2}\d[\d,]*)$", line)
            if m and not re.match(r"^\d\.\s", line):
                name = re.sub(r"^\d\.\d\s*", "", clean(label + " " + m[1])).strip(" *#")
                rows.append((name, m[2].split()))
                label = ""
            elif re.match(r"^2\.2|^Registration fee", line):
                label = clean(label + " " + line)
            elif label:
                label = clean(label + " " + line)
        amount = lambda s: int(s.replace(",", ""))
        parts = [r for r in rows if not r[0].upper().startswith(("TOTAL", "GRAND"))]
        grand = next((r for r in rows if r[0].upper().startswith("GRAND")), None)
        if grand and all(sum(amount(r[1][i]) for r in parts) == amount(grand[1][i]) for i in range(3)):
            text = [title.replace("::", "-")] + [
                f"{n}: GEN/OBC Rs. {a}; SC/ST/PH Rs. {b}; Foreign Nationals Rs. {c}" for n, (a, b, c) in rows]
            notes = lines[next(i for i, l in enumerate(lines) if l.startswith("Notes")):]
            return [Passage(title, text, **base), Passage(title + " notes", [title.replace("::", "-")] + notes, **base)]
    return [Passage(title or "Fee guidelines", lines[:60], link_only=bool(title), **base)]


def batch_range(title: str) -> tuple[int | None, int | None]:
    months = {"January": 1, "Jan": 1, "July": 7, "Jul": 7}
    found = [int(y) * 100 + months[m] for m, y in re.findall(r"\b(January|Jan|July|Jul) (\d{4})", title)]
    if not found:
        return None, None
    return (0 if "Up to" in title else min(found)), max(found)


def bus_sheet(path: Path) -> list[Passage]:
    rows = [[clean(td.get_text(" ")) for td in tr.find_all("td")] for tr in BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser").find_all("tr")]
    find = lambda text: next(r for r in rows if text in r)
    week = next(r for r in rows if any(c.startswith("Working days") for c in r))
    end = next(r for r in rows if any(c.startswith("On Saturday") for c in r))
    miyapur = ["Miyapur bus timings", f"{week[-3]}: Miyapur to IITH {week[-2]}, IITH to Miyapur {week[-1]}",
               f"{end[-3]}: IITH to Miyapur {end[-2]}, Miyapur to IITH {end[-1]}",
               next(c for r in rows for c in r if c.startswith("*Miyapur bus is not available"))]
    start = rows.index(find("PTC to IITH"))
    trips = [r[-2:] for r in rows[start + 1:start + 7]]
    patancheru = ["Patancheru (Patanchervu) bus timings, on all days", "Patancheru to IITH: " + ", ".join(t[0] for t in trips),
                  "IITH to Patancheru: " + ", ".join(t[1] for t in trips), next(c for r in rows for c in r if c.startswith("No Service"))]
    out = [Passage("Miyapur bus schedule", miyapur), Passage("Patancheru bus schedule", patancheru)]
    for route, label in (("Maingate-Hospital-Hostel Circle", "Main gate to Hostel Circle through the hospital"), ("Hostel Circle-Hospital-Maingate", "Hostel Circle to Main gate through the hospital")):
        times = sorted({t[:-3].zfill(5) for r in rows if r and r[0] == route for t in r[1:5] if re.match(r"^\d{1,2}:\d\d:00$", t)}, key=lambda t: ((int(t[:2]) - 4) % 24, t))
        blocks = {"Morning": times_in(times, 4, 12), "Afternoon": times_in(times, 12, 17), "Evening": times_in(times, 17, 21), "Night": times_in(times, 21, 28)}
        out.append(Passage("Campus bus: " + label, [f"Campus bus (inside IITH), {label}"] + [f"{k} departures: " + ", ".join(v) for k, v in blocks.items() if v]))
    return out


def times_in(times: list[str], start: int, end: int) -> list[str]:
    return [t for t in times if start <= (int(t[:2]) - 4) % 24 + 4 < end]


def extract(path: Path, kind: str = "auto") -> list[Passage]:
    if kind == "bus_sheet":
        return bus_sheet(path)
    if path.suffix.lower() in (".html", ".htm"):
        lines = html_lines(path)
        first = next((i for i, l in enumerate(lines) if re.match(r"^A-Q1\s*:", l)), 0)
        return group([(None, l) for l in lines[first:]])
    if path.suffix.lower() in (".txt", ".md"):
        return group([(None, clean(l)) for l in path.read_text(encoding="utf-8").splitlines() if clean(l)])
    pages = [[l for l in map(clean, (p.extract_text() or "").splitlines()) if l] for p in PdfReader(path).pages]
    if not any(pages):
        raise ValueError("No readable text found. The file may be a scan.")
    if kind == "fees":
        return [p for n, lines in enumerate(pages, 1) if n > 1 for p in fee_page(n, lines)]
    kept = []
    for n, lines in enumerate(pages, 1):
        if len(pages) > 8 and lines and sum(bool(TOC_LINE.search(l)) for l in lines) > 0.4 * len(lines):
            continue  # contents page
        kept += [(n, l) for l in lines if not re.fullmatch(r"\d{1,3}|Page \d+ of \d+", l)]
    return group(kept)


def prepare(path: Path, kind: str, title: str) -> tuple[list[Passage], list[str]]:
    passages = extract(path, kind)
    return passages, embed_passages([f"{title}. {p.heading}\n" + "\n".join(p.lines) for p in passages])


PREPARED = Path(os.environ.get("PREPARED_DIR", "/srv/prepared"))


def prepared_file(path: Path, kind: str, title: str) -> Path:
    return PREPARED / (hashlib.sha256(path.read_bytes() + f"{kind}:{title}".encode()).hexdigest() + ".json")


def prepared(path: Path, kind: str, title: str):
    """Small servers load documents that were read while the image was built."""
    file = prepared_file(path, kind, title)
    if not file.is_file():
        return None
    data = json.loads(file.read_text(encoding="utf-8"))
    return [Passage(**p) for p in data["passages"]], data["vectors"]


async def store_document(conn, campus: str, meta: dict, path: Path, actor: str, kind: str = "auto") -> int:
    passages, vectors = prepared(path, kind, meta["title"]) or prepare(path, kind, meta["title"])
    cur = await conn.execute(
        """INSERT INTO documents (campus_id,title,period,topics,department_id,effective_from,effective_to,source_url,file_path,sha256,supersedes_id,created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (campus, meta["title"], meta.get("period", ""), meta["topics"], meta["department_id"], meta.get("effective_from"), meta.get("effective_to"),
         meta.get("source_url", ""), str(path), hashlib.sha256(path.read_bytes()).hexdigest(), meta.get("supersedes_id"), actor))
    doc = (await cur.fetchone())["id"]
    async with conn.cursor() as c:
        await c.executemany(
            """INSERT INTO passages (campus_id,document_id,ordinal,page,heading,lines,link_only,programme,batch_from,batch_to,embedding,tsv)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, setweight(to_tsvector('english',%s),'A')||setweight(to_tsvector('english',%s),'B')||to_tsvector('english',%s))""",
            [(campus, doc, i, p.page, p.heading, p.lines, p.link_only, p.programme, p.batch_from, p.batch_to, v, meta["title"], p.heading, "\n".join(p.lines))
             for i, (p, v) in enumerate(zip(passages, vectors))])
    return doc
