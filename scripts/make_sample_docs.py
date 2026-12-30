"""Create the sample documents for the fictional second campus."""
import sys
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CAMPUS = "Nilgiri Valley University"
NOTE = "SAMPLE DOCUMENT - fictional campus, created for the Pramaan prototype"

# file name: (title, reference, issued, effective, status, office, rules, table)
DOCS = {
    "attendance-correction-2025.pdf": (
        "Attendance Correction Procedure", "NVU/ACAD/2025/11", "10 July 2025", "15 July 2025",
        "Replaced by NVU/ACAD/2026/18 from 1 August 2026", "Academic Office",
        ["A student may request a correction within 10 working days of the class.",
         "Submit the printed form, signed by the course instructor, at the Academic Office counter.",
         "The office updates the record within 7 working days."], None),
    "attendance-correction-2026.pdf": (
        "Attendance Correction Procedure (Revised)", "NVU/ACAD/2026/18", "20 July 2026", "1 August 2026",
        "Current. Replaces NVU/ACAD/2025/11", "Academic Office",
        ["A student may request a correction within 5 working days of the class.",
         "Submit the request on the student portal under Attendance > Request correction. Printed forms are no longer accepted.",
         "Attach proof: medical certificate, event duty letter, or instructor confirmation.",
         "The course instructor approves or rejects the request within 3 working days.",
         "The Academic Office updates approved requests within 2 working days.",
         "This procedure corrects recording errors. Requests to excuse a shortage of attendance are decided by the Department Committee."], None),
    "transport-pass-2026-27.pdf": (
        "Student Transport Pass 2026-27", "NVU/TRANS/2026/04", "5 July 2026", "1 August 2026",
        "Current", "Transport Office",
        ["Apply on the student portal under Services > Transport pass.",
         "Upload a photograph, student ID and fee receipt.",
         "Passes are issued within 3 working days and are valid for one semester.",
         "A lost pass is replaced for Rs. 150.",
         "A refund is available only if the pass is cancelled within 15 days of issue."],
        [["Route", "Stops", "Fee per semester"],
         ["Route 1", "Town Bus Stand - Main Gate", "Rs. 3,200"],
         ["Route 2", "Railway Station - Lake Road - Main Gate", "Rs. 4,500"],
         ["Route 3", "Hill View - Main Gate", "Rs. 2,800"]]),
    "fee-notice-jan-2027.pdf": (
        "Semester Fee Payment, January 2027", "NVU/FIN/2026/31", "1 December 2026", "1 December 2026",
        "Current", "Finance Office",
        ["The last date to pay the semester fee is 8 January 2027.",
         "A late fee of Rs. 200 per day applies from 9 January to 15 January 2027.",
         "After 15 January 2027, payment needs approval from the Finance Office.",
         "Pay on the student portal and save the receipt."], None),
    "fee-notice-jan-2027-revised.pdf": (
        "Semester Fee Payment, January 2027 (Extended)", "NVU/FIN/2026/36", "30 December 2026", "30 December 2026",
        "Current. Replaces NVU/FIN/2026/31", "Finance Office",
        ["The last date to pay the semester fee is extended to 18 January 2027.",
         "A late fee of Rs. 200 per day applies from 19 January to 25 January 2027.",
         "After 25 January 2027, payment needs approval from the Finance Office.",
         "Pay on the student portal and save the receipt."], None),
    "scholarship-notice-2026-27.pdf": (
        "Merit and Need Scholarship 2026-27", "NVU/SCH/2026/09", "1 September 2026", "1 September 2026",
        "Closed. Applications ended on 15 October 2026", "Scholarship Office",
        ["Applications were open from 1 September to 15 October 2026.",
         "Required documents: income certificate, latest grade card, student ID and bank details.",
         "The Scholarship Committee decides eligibility and awards. The helpdesk cannot confirm eligibility.",
         "Dates for 2027-28 have not been announced."], None),
    "hostel-notice-2026-27.pdf": (
        "Hostel Application and Mess Rebate 2026-27", "NVU/HOS/2026/07", "15 June 2026", "1 July 2026",
        "Current", "Hostel Office",
        ["Apply for a hostel room on the student portal under Hostel > New application.",
         "Rooms are allotted by the Hostel Office after fee payment.",
         "Mess rebate needs at least 4 consecutive days of absence.",
         "Submit the rebate request at least 3 days before leaving.",
         "The maximum rebate is 12 days per semester."], None),
}


def footer(canvas, doc):
    canvas.setFont("Helvetica-Oblique", 8)
    canvas.drawCentredString(A4[0] / 2, 28, NOTE)


def main(out):
    s = getSampleStyleSheet()
    for name, (title, ref, issued, effective, status, office, rules, table) in DOCS.items():
        body = [Paragraph(NOTE, s["Italic"]), Paragraph(CAMPUS, s["Title"]), Paragraph(title, s["Heading2"])]
        meta = [["Reference", ref], ["Issued", issued], ["Effective from", effective],
                ["Status", status], ["Issued by", office]]
        for rows in [meta] + ([table] if table else []):
            t = Table(rows, hAlign="LEFT")
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
            body += [t, Spacer(1, 12)]
        body += [Paragraph(f"{i}. {r.replace('>', '&gt;')}", s["BodyText"]) for i, r in enumerate(rules, 1)]
        SimpleDocTemplate(str(out / name), pagesize=A4, title=title, author=CAMPUS + " (fictional)").build(
            body, onFirstPage=footer, onLaterPages=footer)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
