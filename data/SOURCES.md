# Data sources

The files in `iith/` are copies of public IIT Hyderabad pages, collected on 31 December 2026. They are not in the repository.
Run `python scripts/fetch_iith_docs.py` to download them from the official links.
They are used as sample data for a competition prototype. Pramaan is not an official IIT Hyderabad service.

| File | Topic | Period shown | Source |
|---|---|---|---|
| academic-calendar-jan-apr-2027.pdf | Registration, late fines, add/drop | Jan-Apr 2027 | https://iith.ac.in/academics/assets/files/calendars/IITH-Academic-Calendar-Jan-Apr-2027.pdf |
| academic-calendar-jul-nov-2026.pdf | Previous semester calendar | Jul-Nov 2026 | https://iith.ac.in/academics/assets/files/calendars/academic_calendar_2026_27_jul_nov_2026.pdf |
| fee-structure-jan-jun-2027.pdf | Fees by programme and batch | Jan-Jun 2027 | https://iith.ac.in/academics/assets/files/fee/2027/Fee_Structure_Jan-Jun_2027_Semester_v2.pdf |
| scholarships.html | Institute scholarships and NSP | 2026-27 note, with older text | https://iith.ac.in/academics/scholarshipFAQ/ |
| academic-faq.html | Academic FAQ, contacts, escalation, turnaround times | None shown | https://docs.google.com/document/d/e/2PACX-1vTY3UqQ_B8COc-dDLUtEajb7JFc9qTVj9cloe2zE-VyITq3fWgpqwSnpn0QTTH6PQ/pub |
| certificate-charges.pdf | Transcript, grade card and certificate charges | Check in file | https://iith.ac.in/academics/assets/files/pdf/Charges-for-Issue-of-Various-Certificates.pdf |
| mess-rebate-refund-guidelines.pdf | Mess rebate and refund rules | None shown | https://hostel.iith.ac.in/forms/mess-refund-rebate-guidelines.pdf |
| mess-rebate-form-2021.pdf | Mess rebate form | 2021, from the file name | https://www.iith.ac.in/academics/assets/files/forms/hostel/Mess_Rebate_Form_05_10_2021.pdf |
| hostel-dining-faq-2023.pdf | Hostel and dining FAQ | 2023 batch | https://iith.ac.in/assets/files/pdf/FAQ's%20for%20BTech%202023%20Hostel%20Accomodation%20&%20Dining.pdf |
| hostel-rules.html | Hostel rules | None shown | https://hostel.iith.ac.in/rules-and-regulations/index.html |
| bus-schedule.html | Campus, Miyapur and Patancheru bus timings | None shown | Sheet embedded in https://iith.ac.in/bus_schedule/ |
| miyapur-bus-guidelines.pdf | Miyapur bus stops, fare and terms. Contains a payment QR code, so do not show it publicly | None shown | https://docs.google.com/document/d/1WVzP8fbyNMjgt_815Ik4TP6EqmRP_xcY/edit |
| patancheru-bus-guidelines.pdf | Patancheru bus fare, times and terms | Revised from 31 August 2024 | https://docs.google.com/document/d/1PoMo_Vw-68yaOcXgzygvwqXV3CLiMAoN/edit |
| academic-handbook-62nd-senate.pdf | Academic rules, including attendance (3.4.1) | Updated 2 July 2025 | https://es.iith.ac.in/pdfs/Academic_Handbook_62nd_Senate.pdf |
| academic-handbook-2022.pdf | Older academic handbook | 2022, 50th Senate | https://gymkhana.iith.ac.in/documents/Academic%20Handbook%202022%20(50th%20senate).pdf |

## Differences between documents, useful as test cases

1. **Continuing student registration, Jan-Apr 2027.** The Jul-Nov 2026 calendar lists 21-22 December. The newer Jan-Apr 2027 calendar lists financial registration on 23 December 2026.
2. **Income proof year for scholarships.** The scholarships page has a note requiring Assessment Year 2026-27, while its own FAQ still mentions 2023-24. The academic FAQ mentions AY 2020-21 for the SC/ST scholarship.
3. **Late course drop.** The Jan-Apr 2027 calendar says no dropping after the period, even with a fine. The academic FAQ lists penalties for late add/drop.
4. **Course feedback portal.** The Jul-Nov 2026 calendar names AIMS. The Jan-Apr 2027 calendar names DISHA.
5. **Patancheru bus break.** The bus sheet says no service from 11:40 to 16:00. The guidelines say 11:40 to 14:00, although their own timetable also has no bus until 16:00.

## Sample campus

The files in `sample-campus/` are invented for "Nilgiri Valley University", a fictional second campus.
Every page is marked as a sample. They are created by `scripts/make_sample_docs.py`.

- Attendance correction: 2025 version and its 2026 replacement
- Transport pass
- Fee notice and its revised version, for the live document-replacement demo
- Scholarship notice (closed)
- Hostel and mess notice, with rules that differ from IIT Hyderabad's, to test campus isolation

## Gaps in the IIT Hyderabad set

- No public attendance-correction procedure was found. The handbook covers only the attendance policy.
- No bus pass document was found. The current guidelines describe payment per ride.
