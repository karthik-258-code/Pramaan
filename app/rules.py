"""Rules that run in plain code, before and after the AI."""
import re
import unicodedata

PERSONAL = [re.compile(p, re.I) for p in (r"[\w.+-]+@[\w-]+\.[\w.]+", r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)", r"\b[A-Z]{2}\d{2}[A-Z]{3,6}\d{3,6}\b", r"(?<!\d)\d{4}[ -]\d{4}[ -]\d{4}(?!\d)")]
DECISION = re.compile(r"\b(am i (still )?(eligible|allowed|qualified)|do i qualify|will i (get|be given|receive) (the |a |my )?(scholarship|waiver|seat|room|admission)|can you (approve|waive|allow|excuse|grant|change my|increase my)|(please |pls |kindly )(approve|waive|allow|excuse|grant|condone)|waive my|excuse my|make an exception|should i be (given|allowed)|did i (pass|fail)|change my grade|will i be (expelled|suspended|punished|detained))", re.I)
VERDICT = re.compile(r"^\s*(yes|no)\b|\byou (are|will be|would be|do|should be) (not )?(eligible|qualif\w*|approved|allowed|rejected|entitled)|\byour (request|application|rebate|waiver) (is|will be) (not )?(approved|rejected|accepted|denied|granted)", re.I)
FILLER = re.compile(r"^(hi|hello|hey|sir|madam|please|pls|kindly|can you tell me|could you tell me|tell me|i want to know|do you know)\b[ ,]*")
TOPIC_WORDS = {
    "fees": "fee|fees|pay|payment|tuition|dues|fine|penalty|receipt|refundable|deposit|sbi",
    "registration": "register|registration|pre-registration|semester start|classes start|classes begin|vacation|academic calendar|holiday|holidays",
    "courses": "course|courses|credit|credits|elective|minor|minors|honors|honours|double major|drop|internship|segment|dual degree|thesis|guide",
    "grades": "grade|grades|gpa|cgpa|sgpa|marks|marksheet|result|results|backlog|exam|exams|feedback|percentage",
    "attendance": "attendance|absent|leave of absence|medical leave|shortage",
    "scholarships": "scholarship|scholarships|mcm|stipend|fellowship|itr|income|nsp|remission|waiver|loan|vidyalaxmi",
    "certificates": "certificate|certificates|transcript|transcripts|bonafide|noc|migration|id card|identity card|duplicate|degree|medium of instruction|attestation",
    "hostel": "hostel|room|warden|roommate|guest|visitor|heater|induction|kettle|iron box|ragging|accommodation|alcohol",
    "mess": "mess|rebate|food|dining|meal",
    "transport": "bus|shuttle|transport|miyapur|patancheru|patanchervu|route|ride",
}
TOPIC_RE = {t: re.compile(rf"\b({w})\b", re.I) for t, w in TOPIC_WORDS.items()}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
WORDS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def normalise(question: str) -> str:
    q = unicodedata.normalize("NFKC", question).lower().replace("’", "'")
    q = re.sub(r"[^\w\s/&%-]", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    while (shorter := FILLER.sub("", q)) != q and shorter:
        q = shorter
    return q


def redact(question: str) -> tuple[str, bool]:
    clean = question
    for p in PERSONAL:
        clean = p.sub("[removed]", clean)
    return clean, clean != question


def asks_for_decision(question: str) -> bool:
    return bool(DECISION.search(question))


def topic_of(question: str) -> str | None:
    scores = {t: len(set(m.lower() for m in r.findall(question))) for t, r in TOPIC_RE.items()}
    best = max(scores, key=scores.get)
    if not scores[best]:
        return None
    # A narrow topic wins over the broad word "fee": "transport fee" belongs to transport.
    narrow = [t for t in ("scholarships", "mess", "transport", "certificates", "attendance", "hostel") if scores[t]]
    return narrow[0] if narrow and scores[best] - scores[narrow[0]] <= 1 else best


def audience(question: str, programme: str | None, batch: int | None) -> tuple[str | None, int | None]:
    """The question wins over the profile: a BTech student may ask about the MTech fee."""
    named = [p for p, r in (("PhD", r"\bph\.?\s?d\b"), ("PG", r"\b(m\.?\s?tech|m\.?\s?des|m\.?\s?sc|pg|postgraduate|masters)\b"), ("UG", r"\b(b\.?\s?tech|b\.?\s?des|ug|undergraduate|bachelors)\b")) if re.search(r, question, re.I)]
    if len(named) == 1 and named[0] != programme:
        programme, batch = named[0], None
    m = re.search(r"\b(?:(jan|jul)\w* )?(20\d\d)[ -](?:(?:b\.?tech|b\.?des|m\.?tech|m\.?des|m\.?sc|ug|pg|ph\.?d|general|gen|obc|sc|st) ){0,2}(?:batch|admission|intake|entry)\b|\b(?:batch|admitted in|joined in|admission)(?: of| in)? (?:(jan|jul)\w* )?(20\d\d)", question, re.I)
    if m:
        batch = int(m[2] or m[4]) * 100 + (1 if (m[1] or m[3] or "").lower() == "jan" else 7)
    return programme, batch


def _digits(text: str) -> str:
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.digit(c, None) is not None else c for c in text)


def numbers(text: str) -> set[str]:
    text = re.sub(r"(?<=\d),(?=\d)", "", _digits(text))
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+", text)}


def _months(text: str) -> set[str]:
    return {m[:3].lower() for m in re.findall(r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b", text)} & set(MONTHS)


def _month_numbers(text: str) -> set[str]:
    return {MONTHS[int(m) - 1] for m in re.findall(r"\b\d{1,2}[./-](0?[1-9]|1[0-2])[./-]\d{2,4}\b", text)}


def check_reply(reply: dict, cited: str, context: str, question: str, valid_lines: bool, decision: bool) -> str:
    """Return an empty string when the reply is supported by its cited lines, else the reason it is not."""
    answer = reply["answer"]
    if not valid_lines:
        return "cited a line that does not exist"
    if reply["outcome"] == "insufficient":
        return ""
    if not answer.strip():
        return "" if reply["outcome"] == "needs_human" else "empty answer"
    if not cited:
        return "" if reply["outcome"] == "needs_human" and not numbers(answer) else "no source cited"
    allowed = numbers(cited) | numbers(context) | {n for n in numbers(question) if re.fullmatch(r"20\d\d", n)}
    if extra := numbers(answer) - allowed:
        return "number not in the cited lines: " + ", ".join(sorted(extra))
    low = cited.lower()
    # "Two documents give different values" counts sources. It is not a fact from a rule.
    counted = re.sub(r"\b(the )?two (different |official |approved |separate )*(documents|sources|values|amounts|figures|rates|charges|fees|prices)\b", "", answer, flags=re.I) if reply.get("conflict") else answer
    for word, digit in list(WORDS.items())[2:]:
        if re.search(rf"\b{word}\b", counted, re.I) and word not in low and digit not in allowed:
            return f"number not in the cited lines: {word}"
    if extra := _months(answer) - _months(cited) - _months(context) - _month_numbers(cited):
        return "month not in the cited lines: " + ", ".join(sorted(extra))
    for link in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]*\w|https?://[^\s)]+", answer):
        if link.lower().rstrip("/.") not in low:
            return "contact or link not in the cited lines"
    if (decision or reply["outcome"] == "needs_human") and VERDICT.search(answer):
        return "gave a personal decision"
    return ""
