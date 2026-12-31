# Pramaan

**Live demo:** https://pramaan-t710.onrender.com (free hosting, so the first visit can take a minute)

A campus helpdesk that shows its proof. Built for the CampusAssist AI case (The Unforeseen, Chubb, Elan & nVision 2027).

Every question ends in one of three outcomes: a cited answer from a document that is valid today, links to the right documents, or a ticket to the right office.

## Start

You need Docker Desktop.

**Windows**

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Reset
```

**macOS or Linux**

```sh
sh start.sh --reset
```

Open http://localhost:8080 and choose a person. The reset option loads the documents again and clears tickets. Leave it out to keep your data.

**Written answers need a key.** Set `NEBIUS_API_KEY` to a Nebius Token Factory key (on Windows, as a user variable). Without it, Pramaan still runs and shows links to the right documents. To see the full flow without a key, add `-StandIn` or `--standin`, which repeats a source line instead of writing an answer.

**Documents.** The repository includes the fictional Nilgiri Valley University. The IIT Hyderabad documents are public but not ours to republish, so download them from the official links, then start with the reset option:

```
python scripts/fetch_iith_docs.py
```

## Demo path

Steps 1 to 4 need the IIT Hyderabad documents. Steps 5 to 7 work with the sample campus alone.

1. **BTech student:** ask "Which year's ITR do I need for the scholarship?" Open the document to see the outdated line struck out.
2. Ask "How much is a duplicate grade card?" Two official documents disagree, so both are shown and the office is told.
3. Ask "Am I eligible for the MCM scholarship with a CGPA of 6.5?" The rule is shown and staff decide. Send the ticket.
4. **Help desk staff:** open the inbox, reply and resolve. The student sees the reply.
5. **Nilgiri student:** ask "What is the last date to pay the semester fee?" The answer is 8 January.
6. **Nilgiri document administrator:** publish the draft "Semester Fee Notice, January 2027 (Extended)". Ask again: 18 January.
7. **Help desk staff, Operations page:** break "All AI models". Known questions still work, and new ones get document links.

## How it is built

| Part | File |
|---|---|
| Question flow and outcomes | `app/answer.py` |
| Checks on every AI reply, personal data removal | `app/rules.py` |
| AI provider, limits, spend cap | `app/ai.py` |
| Search by keyword and meaning | `app/search.py` |
| Reading documents, publishing, outdated lines | `app/ingest.py`, `app/documents.py` |
| Tickets and background jobs | `app/tickets.py`, `app/worker.py` |
| Campus isolation in the database | `db/schema.sql` |
| Screens | `web/src` |

See `DESIGN.md` for the reasoning and `RESULTS.md` for measurements.

## Test

The system tests need the IIT Hyderabad documents. Start with the stand-in AI, which costs nothing:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -StandIn -Reset
docker compose exec -T api python -m pytest -q tests
python tests/outage.py
bash load/run.sh "50 0.7"
```

The accuracy test uses the live AI and costs about US$1:

```powershell
docker compose exec -T api python -m eval.run_eval all both
```

## Put the demo online

`render.yaml` sets up a free copy on Render: one web service, PostgreSQL and a cache. Open https://render.com/deploy?repo=https://github.com/karthik-258-code/Pramaan, sign in, and enter your Nebius key when asked. AI spending on that copy stops at US$5.

The public copy has extra limits. Uploads and document edits are off, visitors see only their own tickets, breaking a part affects only that visitor, a published fee notice returns to draft after 10 minutes, and questions and tickets are deleted after 48 hours. The free service sleeps when idle, so the first visit can take a minute or more.

## Before a real launch

- Replace the demo sign-in with the university's sign-in, and change every password in `docker-compose.yml`.
- Set `DEMO_MODE=0`, which turns off the demo sign-in and the failure switches.
- Add a standby database, backups and HTTPS.
- Connect ticket delivery to each office's real system.
- Agree a data retention period. Questions and tickets are kept until deleted.
