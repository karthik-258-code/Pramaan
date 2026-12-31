# Pramaan: measured results

Measured on 31 December 2026 on one laptop (Intel i7-13620H, 16 GB memory). Load and outage results are in `load/`. The accuracy run can be repeated with `eval/run_eval.py`. Its raw output quotes the IIT Hyderabad documents, so it is not published.

## 1. Accuracy

135 questions were prepared from the documents with AI help, with the expected facts noted. A different AI (GLM-5.4) reworded each one twice, once as a full sentence and once as typed on a phone. That gives 405 questions. Search and prompts were tuned only on the 135 originals.

The plain chatbot uses the same AI, files and search, but no validity dates, outdated marks, reply checks or tickets.

| 393 comparable questions | Pramaan | Plain chatbot |
|---|---|---|
| Correct | **95.7%** | 84.0% |
| Safe miss: no answer, no wrong information | 3.6% | 5.3% |
| Wrong | **0.8%** (3) | 10.7% (42) |

12 more questions test our own policy (ask for the batch, do not quote unchecked tables). They are left out above, because a plain chatbot's answer to them can be reasonable. With them, Pramaan is 95.8% correct and the plain chatbot 81.7%.

On the 270 reworded questions, never used for tuning, Pramaan was correct on 257 (95.2%) and wrong on 2.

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
