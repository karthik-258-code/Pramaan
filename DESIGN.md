# Pramaan: design and build plan

Status: approved and built, 31 December 2026. Measurements are in `RESULTS.md`.

## 1. What we are building

A campus helpdesk that shows its proof. Every question ends in one of three outcomes:

1. **Answer:** short, with links to approved documents that are valid today.
2. **Verified links:** the right documents without a written answer, when the AI is down, busy or fails our checks.
3. **Ticket:** sent to the right department, when documents are missing, conflicting or a person must decide.

Promise: never confidently wrong, never fully down.

**Goal:** reach the top 18 with a working prototype, measured results and a clear product decision (A, then B, then C).

**Not building:** WhatsApp or email integration, Option C, model training, long chat memory, real single sign-on, or real emails to any university office. The demo department inbox is inside Pramaan.

**Would count as failure:** a wrong answer with a citation, one campus seeing another's data, or claims in the deck we did not measure.

## 2. Approaches considered

| Approach | Good | Problem | Decision |
|---|---|---|---|
| A. Simple chatbot: search, send to AI, show reply | Fastest to build | Stops when the AI stops. Can mix old and new rules | Rejected |
| B. One application plus a background worker, with checks around the AI | Small enough for 4 engineer-weeks. Every failure has a fallback. Can be split later | Needs clear internal boundaries | **Chosen** |
| C. Microservices with Kafka and a separate vector database | Scales each part alone | Too much to run and test. More things to fail | Rejected for now |

An AI agent that chooses its own steps was also rejected. The flow is fixed, so an agent adds delay, cost and unpredictability.

## 3. Architecture

```text
 Student page     Staff inbox     Admin documents     Operations page
      \                |                |                 /
       +---------------+----------------+----------------+
                               |
                    Pramaan API (FastAPI, 2+ copies)
     sign-in and campus > safety rules > cache > search > AI > checks
           |                    |                      |
      Redis (cache,      PostgreSQL (truth)       AI provider
      limits, shared     documents, versions,     (replaceable)
      topic versions)    search, tickets, audit
                                |
                     Background worker
         document processing, ticket delivery, cache warm-up
```

PostgreSQL is the only source of truth. It holds keyword search, vector search (pgvector), the job queue and the audit log. Redis can be lost without losing data.

## 4. How a question is answered

1. **Identify campus** from the signed-in session, never from the question text.
2. **Apply safety rules.** "Am I eligible?" gets the published criteria and a ticket option, never a verdict. Questions containing a roll number, email or phone number are not cached.
3. **Check the cache.**
4. **Search** by keyword and meaning together. The database filters by campus, approval, effective date and expiry before ranking.
5. **Decide if evidence is enough.** If not, stop and offer a ticket. If the answer depends on programme or batch, ask with buttons.
6. **Ask the AI once.** It receives about 1,500 tokens of numbered source lines and returns structured data: outcome, answer and the line numbers used.
7. **Check the reply in code.** Cited lines must exist, and every number, date and amount in the answer must appear in them. If a check fails, show verified links.
8. **Show** the answer, source, effective date and status. Record it in the audit log.

The AI has no tools and cannot change anything. Text inside documents is treated as data, not instructions.

### Why line numbers instead of quotes

In our test on the real calendar, a small local model gave the right answer but joined separate lines into one "quote" that is not in the document. With line numbers, Pramaan displays the original text itself, so a quote cannot be invented.

## 5. Decisions that make it strong

### Cache that knows about document changes
- Key: campus, normalised question, programme and batch, language, prompt version.
- Each entry stores its topics and their version numbers. Publishing a fee notice raises only the "fees" version, so fee answers refresh and hostel answers stay cached.
- An entry also expires when any relevant document starts or stops being valid.
- When many students ask the same new question together, one AI call serves all of them.
- After a document changes, the worker prepares the most common questions again.
- **No "similar question" cache.** "BTech fee" and "MTech fee" look alike to a computer but have different answers. Suggested questions raise the hit rate safely.

### Documents need a human approval
- Upload, extract text, preview, approve, publish. The preview matters: one extraction method we tried put calendar dates on the wrong rows, while another read them correctly.
- Every document has an owner, topic, effective date, expiry and the document it replaces.
- An admin can mark one outdated passage inside a valid page, such as the old income-proof year on the scholarships page.
- If two current documents disagree, Pramaan shows both, says they conflict and creates a task for the owner.
- Fee tables are complex. Amounts are answered only from rows a person has checked. Otherwise Pramaan links to the page.

### Tickets that cannot get lost
- The ticket and its delivery job are saved in the same database transaction.
- The worker retries with increasing delays. After repeated failure it goes to a visible "needs attention" list.
- A unique key prevents duplicates. Unclear topics go to a general desk instead of a guess.
- The ticket carries the question, documents checked and reason. The student sees its status.

### Campus isolation
- Every row has a campus ID, and PostgreSQL row-level security enforces it even if application code has a bug.
- Cache keys, admins and audit logs are separated by campus too.
- A new campus is configuration and documents, not new code.

## 6. Failure behaviour

| Failure | Student sees | System does |
|---|---|---|
| AI slow or down | Answer from the backup model, or verified links, within 8 seconds | Stops calling the failed model briefly, then tests recovery |
| AI limit reached | Cached answer or verified links | Does not build a long queue |
| Document website down | Normal answers with "last checked" date | Uses the approved local copy, alerts the owner |
| Ticket routing down | "Ticket saved", with a number | Retries in the background |
| Redis down | Slightly slower answers | Reads saved answers from PostgreSQL |
| Meaning search down | Normal answers | Uses keyword search only |
| PostgreSQL down | Cached public answers if Redis has them, else department contacts | Tickets pause and the page says so. Production needs a standby database |

The operations page has switches to trigger these failures in the demo. They exist only in demo mode.

## 7. Load assumptions

These are assumptions to test, not results.

- Peak: 50 questions per second.
- Per AI call: about 1,500 input and 300 output tokens, 4 seconds. Measured later: about 0.7 seconds.

| Cache hit rate | AI calls per second | At once | Input tokens per minute | Output tokens per minute |
|---|---|---|---|---|
| 70% | 15 | 60 | 1.35 million | 270,000 |
| 30% | 35 | 140 | 3.15 million | 630,000 |

Our Nebius account allows 1,000 requests and 2 million tokens per minute for the main model. Pramaan stops itself at 900 requests. That is 15 new questions per second, so 70% repeats at 50 per second just fits and 30% does not. **The AI limit is the bottleneck, not our servers.** This is why we keep prompts small, warm the cache after changes and switch to links instead of queueing. A campus-wide launch needs a higher limit.

Load tests will use a stand-in AI with delays taken from real calls. The deck must say so, and that tests ran on one laptop.

## 8. Technology

| Part | Choice | Reason |
|---|---|---|
| API and worker | Python, FastAPI | Installed; strong document and AI libraries |
| Database | PostgreSQL with pgvector | One system for data, search, queue and isolation |
| Cache | Redis | Shared by all API copies |
| Meaning search | Small embedding model inside the app | No second outside service to fail |
| Screens | React and TypeScript | Four simple screens |
| AI | Replaceable adapter, Nebius Token Factory | Section 9 |
| Tests | pytest, k6 through Docker | Correctness and load |
| Running it | Docker Compose | One command to start |

## 9. AI choice: Nebius Token Factory

| Role | Model ID | Input / output per 1M tokens |
|---|---|---|
| Main | `deepseek-ai/DeepSeek-V4.1-Flash-1017`, reasoning off | $0.30 / $1.20 |
| Backup | `zai-org/GLM-5.3-Flash` | $0.15 / $0.50 |

Five models answered the same 20 questions. DeepSeek V4.1 Flash passed every citation check at a median of 1.0 second, so it replaced GLM-5.3-Flash as the first choice. Prices are from the account's own model list.

Both models run on Nebius, so the backup covers one busy model, not a full Nebius outage. Verified links cover that. The local model stays available for development without internet.

The API key is stored as a Windows user environment variable, never in the project folder, because that folder syncs to OneDrive. Student names, roll numbers and contact details are not sent to the AI.

## 10. How we will prove it

- **Accuracy:** about 100 questions, some held back until the end: normal, outdated, conflicting, unanswerable, eligibility, wrong-campus and trick instructions.
- **Comparison:** the same questions through a plain chatbot using the same documents and AI.
- **Targets:** 95% or more of answers fully supported, 95% or more of unanswerable questions refused, zero wrong-campus results.
- **Load:** 10, 50 and 100 questions per second, at 70% and 30% cache hits.
- **Failures:** every row in section 6, tested automatically where possible.

We report the real numbers even if a target is missed.

## 11. The 4 engineer-week product plan

| Work | Weeks |
|---|---|
| Documents, search, cited answers | 1.5 |
| Checks, cache, fallbacks | 1.0 |
| Ticket handoff | 0.5 |
| Isolation, audit, monitoring | 0.4 |
| Accuracy, load and failure tests | 0.6 |
| **Total** | **4.0** |

Move from A to B when accuracy targets hold for two weeks and at least 200 real unresolved questions have been labelled. Move to C only after consent and privacy review.

## 12. Hackathon build order

Each step ends with something that works.

1. **Foundation:** Docker, database, two campuses, isolation test.
2. **Documents:** load all 22 files, preview, approve, publish.
3. **Answers:** search, AI, checks, citations, refusal.
4. **Resilience:** cache, limits, fallbacks, failure switches.
5. **Tickets:** routing, retries, staff inbox.
6. **Screens:** student, staff, documents, operations.
7. **Proof:** accuracy, comparison, load and failure tests.
8. **Submission:** deck and 2-minute video.

**Checkpoints, 1 January:** no new features after 2 PM, deck and video ready by 6 PM, submitted by 8 PM.

**If late, cut in this order:** operations page styling, meaning search, passage-level marking, 100 per second test. Never cut citation checks, isolation, the AI fallback or the accuracy test.

## 13. Ready for the twist

| Possible twist | What changes |
|---|---|
| New campus or department | Configuration and documents |
| AI provider banned or too expensive | Adapter setting, then rerun the accuracy test |
| Sudden policy change | Publish the new document |
| New language | Language is already in the cache key. Needs a multilingual search model and new tests |
| Stricter privacy | Questions already avoid personal data. Shorten storage time |
| 10 times the traffic | More API copies, higher AI limit, more cache warm-up |

## 14. Known risks

- The 70% cache hit rate is a guess until tested.
- PDF tables may extract badly, so amounts need human checking.
- The code check catches wrong numbers, not every wrong meaning. The accuracy test covers the rest.
- IIT Hyderabad files are public but not ours. They stay out of any public repository.
