"""Create the database and load both campuses. Run with --reset to start again."""
import asyncio
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

from . import config, db, store
from .documents import publish
from .ingest import store_document

IST = ZoneInfo("Asia/Kolkata")
IITH, NVU = "iith", "nilgiri"
W = "https://iith.ac.in/academics/assets/files"

# campus: name, short name, notice, folder in data/
CAMPUSES = {
    IITH: ("IIT Hyderabad", "IITH", "Prototype using public IIT Hyderabad documents. Not an official IIT Hyderabad service.", "iith"),
    NVU: ("Nilgiri Valley University", "NVU", "Fictional campus with sample documents.", "sample-campus"),
}


def day(text: str | None):
    return datetime.fromisoformat(text).replace(tzinfo=IST) if text else None


DEPARTMENTS = {
    IITH: [("academic", "Academic Office", ["registration", "courses", "grades", "attendance", "certificates"], "office.acad@iith.ac.in"),
           ("accounts", "Student Accounts", ["fees"], "students.accounts@iith.ac.in"),
           ("scholarships", "Scholarships Desk", ["scholarships"], "office.acad@iith.ac.in"),
           ("hostel", "Hostel Office", ["hostel", "mess"], "office.hostel@iith.ac.in"),
           ("transport", "Transport Desk", ["transport"], "See the campus bus page"), ("general", "General Help Desk", ["general"], "office.acad@iith.ac.in")],
    NVU: [("academic", "Academic Office", ["registration", "courses", "grades", "attendance", "certificates"], "Academic counter, Main Block"),
          ("accounts", "Finance Office", ["fees"], "Finance counter, Main Block"), ("scholarships", "Scholarship Office", ["scholarships"], "Room 12, Main Block"),
          ("hostel", "Hostel Office", ["hostel", "mess"], "Hostel Block A"), ("transport", "Transport Office", ["transport"], "Main Gate"), ("general", "Student Help Desk", ["general"], "Main Block lobby")],
}
# key, file, title, period, topics, department, from, to, source, replaces, final status, reader
DOCS = {
    IITH: [
        ("cal_old", "academic-calendar-jul-nov-2026.pdf", "Academic Calendar Jul-Nov 2026", "Jul-Nov 2026", ["registration", "courses", "grades", "fees"], "academic", "2026-07-01", None, f"{W}/calendars/academic_calendar_2026_27_jul_nov_2026.pdf", None, "approved", "auto"),
        ("cal", "academic-calendar-jan-apr-2027.pdf", "Academic Calendar Jan-Apr 2027", "Jan-Apr 2027", ["registration", "courses", "grades", "fees"], "academic", "2026-12-01", "2027-07-31", f"{W}/calendars/IITH-Academic-Calendar-Jan-Apr-2027.pdf", "cal_old", "approved", "auto"),
        ("fees", "fee-structure-jan-jun-2027.pdf", "Fee Structure January-June 2027", "Jan-Jun 2027", ["fees"], "accounts", "2026-12-01", "2027-06-30", f"{W}/fee/2027/Fee_Structure_Jan-Jun_2027_Semester_v2.pdf", None, "approved", "fees"),
        ("schol", "scholarships.html", "Institute Scholarships", "2026-27", ["scholarships"], "scholarships", "2026-07-01", None, "https://iith.ac.in/academics/scholarshipFAQ/", None, "approved", "auto"),
        ("faq", "academic-faq.html", "Academic Matters FAQ", "", ["registration", "courses", "grades", "certificates", "scholarships", "fees"], "academic", None, None, "https://docs.google.com/document/d/e/2PACX-1vTY3UqQ_B8COc-dDLUtEajb7JFc9qTVj9cloe2zE-VyITq3fWgpqwSnpn0QTTH6PQ/pub", None, "approved", "auto"),
        ("cert", "certificate-charges.pdf", "Charges for Issue of Certificates", "", ["certificates"], "academic", None, None, f"{W}/pdf/Charges-for-Issue-of-Various-Certificates.pdf", None, "approved", "auto"),
        ("mess", "mess-rebate-refund-guidelines.pdf", "Mess Rebate and Refund Guidelines", "", ["mess", "hostel"], "hostel", None, None, "https://hostel.iith.ac.in/forms/mess-refund-rebate-guidelines.pdf", None, "approved", "auto"),
        ("messform", "mess-rebate-form-2021.pdf", "Mess Charges Rebate Form", "2021 form", ["mess"], "hostel", None, None, f"{W}/forms/hostel/Mess_Rebate_Form_05_10_2021.pdf", None, "approved", "auto"),
        ("hostelfaq", "hostel-dining-faq-2023.pdf", "Hostel and Dining FAQ, 2023 batch", "2023", ["hostel", "mess"], "hostel", "2023-08-01", "2024-07-31", "https://iith.ac.in/assets/files/pdf/FAQ's%20for%20BTech%202023%20Hostel%20Accomodation%20&%20Dining.pdf", None, "approved", "auto"),
        ("hostel", "hostel-rules.html", "Hostel Rules and Regulations", "", ["hostel"], "hostel", None, None, "https://hostel.iith.ac.in/rules-and-regulations/index.html", None, "approved", "auto"),
        ("bus", "bus-schedule.html", "Campus Bus Schedule", "", ["transport"], "transport", None, None, "https://iith.ac.in/bus_schedule/", None, "approved", "bus_sheet"),
        ("miyapur", "miyapur-bus-guidelines.pdf", "Miyapur Bus Guidelines", "", ["transport"], "transport", None, None, "https://docs.google.com/document/d/1WVzP8fbyNMjgt_815Ik4TP6EqmRP_xcY/edit", None, "approved", "auto"),
        ("patan", "patancheru-bus-guidelines.pdf", "Patancheru Bus Guidelines", "Revised 31 August 2024", ["transport"], "transport", "2024-08-31", None, "https://docs.google.com/document/d/1PoMo_Vw-68yaOcXgzygvwqXV3CLiMAoN/edit", None, "approved", "auto"),
        ("hb_old", "academic-handbook-2022.pdf", "Academic Handbook 2022", "50th Senate", ["courses", "grades", "attendance", "registration"], "academic", None, None, "https://gymkhana.iith.ac.in/documents/Academic%20Handbook%202022%20(50th%20senate).pdf", None, "approved", "auto"),
        ("hb", "academic-handbook-62nd-senate.pdf", "Academic Handbook, 62nd Senate", "Updated 2 July 2025", ["courses", "grades", "attendance", "registration"], "academic", "2025-07-02", None, "https://es.iith.ac.in/pdfs/Academic_Handbook_62nd_Senate.pdf", "hb_old", "approved", "auto"),
    ],
    NVU: [
        ("att_old", "attendance-correction-2025.pdf", "Attendance Correction Procedure 2025", "2025", ["attendance"], "academic", "2025-07-15", None, "", None, "approved", "auto"),
        ("att", "attendance-correction-2026.pdf", "Attendance Correction Procedure (Revised)", "2026", ["attendance"], "academic", "2026-08-01", None, "", "att_old", "approved", "auto"),
        ("bus", "transport-pass-2026-27.pdf", "Student Transport Pass 2026-27", "2026-27", ["transport"], "transport", "2026-08-01", None, "", None, "approved", "auto"),
        ("fee", "fee-notice-jan-2027.pdf", "Semester Fee Notice, January 2027", "January 2027", ["fees"], "accounts", "2026-12-01", None, "", None, "approved", "auto"),
        ("fee_new", "fee-notice-jan-2027-revised.pdf", "Semester Fee Notice, January 2027 (Extended)", "January 2027", ["fees"], "accounts", "2026-12-30", None, "", "fee", "draft", "auto"),
        ("schol", "scholarship-notice-2026-27.pdf", "Merit and Need Scholarship 2026-27", "2026-27", ["scholarships"], "scholarships", "2026-09-01", None, "", None, "approved", "auto"),
        ("hostel", "hostel-notice-2026-27.pdf", "Hostel Application and Mess Rebate 2026-27", "2026-27", ["hostel", "mess"], "hostel", "2026-07-01", None, "", None, "approved", "auto"),
    ],
}
# Old text left inside pages that are otherwise current.
OUTDATED = {IITH: [("schol", "For the Academic year 2023-24"), ("faq", "for the AY 2020-21")]}


async def main():
    files = {c: Path(config.DATA_DIR) / CAMPUSES[c][3] for c in CAMPUSES}
    found = [c for c in CAMPUSES if any((files[c] / d[1]).is_file() for d in DOCS[c])]
    if IITH not in found:
        print("IIT Hyderabad files are not here, so only the sample campus is loaded. Run scripts/fetch_iith_docs.py to add them.")
    async with await psycopg.AsyncConnection.connect(config.ADMIN_DATABASE_URL, autocommit=True) as admin:
        exists = (await (await admin.execute("SELECT to_regclass('public.campuses')")).fetchone())[0]
        finished = (await (await admin.execute("SELECT to_regclass('public.setup_finished')")).fetchone())[0]
        if finished and "--reset" not in sys.argv:
            print("Database already has data. Use --reset to start again.")
            return
        # Keep the running AI cost, so a reset never hides money already spent.
        spent = (await (await admin.execute("SELECT coalesce(sum(cost_usd),0), coalesce(sum(tokens_in),0), coalesce(sum(tokens_out),0) FROM ai_calls")).fetchone()) if exists else (0, 0, 0)
        if exists:  # also clears a first start that was interrupted
            await admin.execute("DROP SCHEMA public CASCADE")
            await admin.execute("CREATE SCHEMA public")
        await admin.execute(Path("/srv/db/schema.sql").read_text())
        await admin.execute("INSERT INTO ai_calls (model,ok,cost_usd,tokens_in,tokens_out,ms,at) VALUES ('before last reset',true,%s,%s,%s,0,now()-interval '1 day')", spent)
        for campus in found:
            await admin.execute("INSERT INTO campuses VALUES (%s,%s,%s,%s)", (campus, *CAMPUSES[campus][:3]))
    await db.open_pool(config.DATABASE_URL)
    for campus in found:
        async with db.campus_tx(campus) as conn:
            for d in DEPARTMENTS[campus]:
                await conn.execute("INSERT INTO departments (campus_id,id,name,topics,contact) VALUES (%s,%s,%s,%s,%s)", (campus, *d))
            for t in config.TOPICS:
                await conn.execute("INSERT INTO topic_versions (campus_id,topic) VALUES (%s,%s)", (campus, t))
            ids = {}
            for key, file, title, period, topics, dept, start, end, url, old, status, kind in DOCS[campus]:
                if not (files[campus] / file).is_file():
                    print(f"{campus:8} missing, skipped: {file}")
                    continue
                meta = dict(title=title, period=period, topics=topics, department_id=dept, effective_from=day(start), effective_to=day(end), source_url=url, supersedes_id=ids.get(old))
                ids[key] = await store_document(conn, campus, meta, files[campus] / file, "setup", kind)
                if status == "approved":
                    await publish(conn, campus, ids[key], "setup")
                n = (await (await conn.execute("SELECT count(*) n FROM passages WHERE document_id=%s", (ids[key],))).fetchone())["n"]
                print(f"{campus:8} {n:4} passages  {title}")
            for key, text in OUTDATED.get(campus, []):
                if key not in ids:
                    continue
                cur = await conn.execute("""UPDATE passages p SET outdated_lines = ARRAY(SELECT i::int FROM unnest(p.lines) WITH ORDINALITY u(l,i) WHERE l ILIKE %s)
                                            WHERE document_id=%s AND array_to_string(lines,' ') ILIKE %s""", (f"%{text}%", ids[key], f"%{text}%"))
                print(f"  marked outdated text in {cur.rowcount} passage(s): {text}")
    async with await psycopg.AsyncConnection.connect(config.ADMIN_DATABASE_URL, autocommit=True) as admin:
        await admin.execute("CREATE TABLE setup_finished (at timestamptz NOT NULL DEFAULT now())")
    await store.call(lambda c: c.flushdb())
    await db.pool.close()


if __name__ == "__main__":
    asyncio.run(main())
