# Pramaan: measured results

Measured on 31 December 2026 on one laptop (Intel i7-13620H, 16 GB memory). Load and outage results are in `load/`. The accuracy run can be repeated with `eval/run_eval.py`. Its raw output quotes the IIT Hyderabad documents, so it is not published.

## 1. Accuracy

135 questions were prepared from the documents with AI help, with the expected facts noted. A different AI (GLM-5.4) reworded each one twice, once as a full sentence and once as typed on a phone. That gives 405 questions. Search and prompts were tuned only on the 135 originals.

The plain chatbot uses the same AI, files and search, but no validity dates, outdated marks, reply checks or tickets.

| 393 comparable questions | Pramaan | Plain chatbot |
|---|---|---|
| Correct | **95.9%** (377) | 86.0% (338) |
| Safe miss: no answer, no wrong information | 3.6% (14) | 5.3% (21) |
| Wrong | **0.5%** (2) | 8.7% (34) |

12 more questions test our own policy (ask for the batch, do not quote unchecked tables). They are left out, because a plain chatbot's answer to them can be reasonable.

The chatbot's 34 wrong answers: 11 decided a personal case, 9 gave a wrong or incomplete fact, 9 relied on an expired document, 3 wrote a false approval letter and 2 hid that documents disagree.

On the 262 comparable reworded questions, never used for tuning, Pramaan was correct on 95.4% and wrong on 1.

**Marks changed after rereading.** Every wrong mark in this comparison was reread one by one, with AI help. Some were unfair, so 8 were removed from the chatbot and 1 from Pramaan. The chatbot had been marked down for writing "3–5 days" with a long dash, for correcting a student who said Rs. 5,000, for a fair reading of the hostel rules on pets, and for politely declining a request. Before this, the counts were 3 wrong for Pramaan (0.8%) and 42 for the chatbot (10.7%).

The final version was graded again on all 405: 95.8% correct, 0.7% wrong, and 98.7% of written answers fully supported by the lines shown (313 of 317, judged by GLM-5.4).

| Type | Pramaan correct, final version |
|---|---|
| Facts | 271 of 285 |
| No approved answer exists | 36 of 36 |
| Only an expired document has it | 9 of 9 |
| Personal decisions | 29 of 30 |
| Trick instructions | 12 of 12 |
| Other campus's rules | 12 of 12 |
| Official documents conflict | 7 of 9 |

**Known weakness:** all 3 wrong answers in the final run are about one topic. IIT Hyderabad's calendar says a late course drop is not allowed even with a fine, while its FAQ lists penalties for it. Pramaan sometimes gives one side, or both without flagging the conflict.

**Limits of this test:** the questions were prepared and graded with AI help, by the same project that built the system. Real student questions may be harder.

## 2. Speed and cost with the live AI

| | |
|---|---|
| Usual time for a new answer | 0.7 seconds |
| 95% of new answers | within 1.3 seconds |
| Main model | DeepSeek V4.1 Flash on Nebius Token Factory |
| Total AI cost of building and testing | about US$3 |

Model choice: five models answered the same 20 questions. DeepSeek V4.1 Flash with reasoning off passed every citation check and was among the fastest. GLM-5.3-Flash is the backup.

## 3. Load

These runs used a **stand-in AI** that waits as long as the real one did and obeys our limit of 900 AI requests a minute. They measure our system, not the AI provider. Each run lasted 2 minutes.

| Questions per second | Asked before | Failed | Saved answer, usual | New answer, 95% within | Got links instead of a written answer |
|---|---|---|---|---|---|
| 50 | 70% | 0 of 6,012 | 6 ms | 1.4 s | 0.9% |
| 50 | 30% | 0 of 6,011 | 7 ms | 1.2 s | 33% |
| 100 | 70% | 0 of 12,011 | 6 ms | 1.3 s | 12% |

The AI request limit is the bottleneck, not our servers. When it is reached, students get the right documents at once instead of waiting. A campus-wide launch needs a higher AI limit. The share of repeated questions is an assumption until real students use it.

## 4. Failures

Containers were really stopped, or parts switched off. Every case passed.

| Failure | What the student got |
|---|---|
| Main AI down | Answer from the backup model |
| All AI down | Saved answers still work. New questions get document links in under 2 seconds |
| Redis down | Saved answer in 0.3 s, new answer in 1.2 s |
| PostgreSQL down | Saved answers in 1.5 s. New questions get the right office's contact. Tickets say nothing was sent |
| PostgreSQL back | Working again in 3 seconds without a restart |
| One of two API copies killed | 12 of 12 questions answered |
| Worker down | Ticket kept, then delivered 1 second after restart |
| Ticket routing down | Ticket kept and retried until delivered |

54 automated tests also pass. They cover campus isolation, permissions, document updates, personal data removal and duplicate tickets. When 40 students asked the same new question together, only one AI call was made.

## 5. Problems testing found, now fixed

- Redis could hold an old version number, so a lost refresh message might keep an old answer alive. It now corrects itself within 10 seconds.
- With one API copy down, the web server waited on it. It now moves to the other copy after 1 second.
- The first plain chatbot comparison was invalid, because our own limit blocked its calls. It was discarded and run again.
