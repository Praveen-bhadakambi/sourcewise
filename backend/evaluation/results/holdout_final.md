# Sourcewise evaluation results
*Generated 2026-12-04 13:15 UTC, commit 73e84ae*


## Setup

| Setting | Value |
|---|---|
| Embedding model | sentence-transformers/all-MiniLM-L6-v2 |
| Chunk size / overlap (words) | 180 / 30 |
| Passages sent to the AI (top_k) | 5 |
| Not-found cutoff (MIN_SIMILARITY) | 0.25 |
| Corpus | 8 documents, 35 passages |
| Questions | 20 answerable, 8 unanswerable |

## Retrieval: does search bring back the right passage?

| Metric | Result | Random guessing would score |
|---|---|---|
| Hit@1 | 18/20 (90%) | 3% |
| Hit@3 | 19/20 (95%) | 9% |
| Hit@5 | 19/20 (95%) | 16% |
| Hit@10 | 20/20 (100%) | 31% |
| MRR | 0.93 |  |

Hit@k = share of questions whose right passage is among the first k results. MRR = average of 1/rank of the right passage (1.00 means always first).

## By question type

| Type | Questions | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---|---|---|---|---|---|
| confusable | 4 | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) | 1.00 |
| direct | 4 | 3/4 (75%) | 3/4 (75%) | 3/4 (75%) | 4/4 (100%) | 0.79 |
| mixed | 4 | 3/4 (75%) | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) | 0.88 |
| paraphrase | 8 | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 1.00 |

## By document (which documents are hardest to search?)

| Document | Questions | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---|---|---|---|---|---|
| benefits_and_facilities | 3 | 2/3 (67%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 0.83 |
| brightwave_handbook | 4 | 3/4 (75%) | 3/4 (75%) | 3/4 (75%) | 4/4 (100%) | 0.79 |
| contractor_guidelines | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 1.00 |
| it_security_standard | 1 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1.00 |
| onboarding_guide | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 1.00 |
| performance_and_promotion | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 1.00 |
| remote_work_policy | 2 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) | 1.00 |
| travel_and_expense_policy | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 1.00 |

## The "not found" cutoff (MIN_SIMILARITY = 0.25)

| Check | Result |
|---|---|
| Answerable questions let through to the AI | 20/20 (100%) |
| Out-of-scope questions rejected by the cutoff | 4/4 (100%) |
| Near-miss questions rejected by the cutoff | 0/4 (0%)  (the AI must refuse these) |

Best-match similarity per group (min / median / max):
| Group | Min | Median | Max |
|---|---|---|---|
| answerable | 0.321 | 0.584 | 0.825 |
| out of scope | 0.082 | 0.156 | 0.245 |
| near miss | 0.378 | 0.442 | 0.535 |

Suggested cutoff: 0.28. every out-of-scope question scored below every answerable one, with a gap of 0.08 (0.24 to 0.32); suggested the middle of the gap

Answerable questions closest to the cutoff (a real question scoring lower than the cutoff would be refused):
| Question | Similarity | Margin over cutoff |
|---|---|---|
| h17: What is the most that can be spent per person on a client dinner? | 0.3211 | +0.071 |
| h06: What do I have to do if a supplier gives me an expensive gift? | 0.3592 | +0.109 |
| h11: Can my spouse and kids be covered by the company health plan? | 0.3623 | +0.112 |
| h08: Does the company contribute towards my home internet connection? | 0.3715 | +0.121 |
| h18: How long are monthly database backups retained? | 0.3755 | +0.126 |

Unanswerable questions closest to the cutoff (the highest scores; out_of_scope ones should stay below it):
| Question | Type | Similarity | Margin under cutoff |
|---|---|---|---|
| hn01: How many days of bereavement leave are allowed? | near_miss | 0.5354 | -0.285 |
| hn04: What bonus percentage does someone with a rating of 5 receive? | near_miss | 0.4567 | -0.207 |
| hn02: What is the company policy on working night shifts? | near_miss | 0.4276 | -0.178 |
| hn03: How much tuition does the company reimburse for a master's degree? | near_miss | 0.3782 | -0.128 |
| hu04: How should a company choose a new office location? | out_of_scope | 0.2449 | +0.005 |
| hu02: How do I reset my router at home? | out_of_scope | 0.1741 | +0.076 |

Sweep: what each possible cutoff would do on these questions
| Cutoff | Answerable let through | Out-of-scope rejected | Near-miss rejected |
|---|---|---|---|
| 0.10 | 20/20 (100%) | 1/4 (25%) | 0/4 (0%) |
| 0.15 | 20/20 (100%) | 2/4 (50%) | 0/4 (0%) |
| 0.20 | 20/20 (100%) | 3/4 (75%) | 0/4 (0%) |
| 0.25 | 20/20 (100%) | 4/4 (100%) | 0/4 (0%) |
| 0.30 | 20/20 (100%) | 4/4 (100%) | 0/4 (0%) |
| 0.35 | 19/20 (95%) | 4/4 (100%) | 0/4 (0%) |
| 0.40 | 14/20 (70%) | 4/4 (100%) | 1/4 (25%) |
| 0.45 | 13/20 (65%) | 4/4 (100%) | 2/4 (50%) |
| 0.50 | 12/20 (60%) | 4/4 (100%) | 3/4 (75%) |
| 0.55 | 11/20 (55%) | 4/4 (100%) | 4/4 (100%) |
| 0.60 | 10/20 (50%) | 4/4 (100%) | 4/4 (100%) |

## Right passage found, but not ranked first

- h19 (rank 2), expected benefits_and_facilities: How many wellness days do employees get on top of annual leave?
    ranked first instead: brightwave_handbook Annual Leave (similarity 0.682) "Full-time employees receive 22 days of paid annual leave per calendar year. Leave must be ..."

## Misses: right passage not in the top 5

- h01 [direct] What time does the standard working day start and end?
  expected: brightwave_handbook; found at rank 6
    got: brightwave_handbook Annual Leave (similarity 0.394) "Full-time employees receive 22 days of paid annual leave per calendar year. Leave must be ..."
    got: remote_work_policy Hybrid Schedule (similarity 0.444) "Employees may work remotely up to two days per week, agreed with their manager. Tuesday is..."
    got: brightwave_handbook Probation and Notice Period (similarity 0.306) "New employees serve a probation period of six months. During probation, either side can en..."

## Full pipeline with the AI (openai/gpt-oss-20b)

| Result | Count |
|---|---|
| Answerable: correct answer with the right source | 19/20 (95%) |
| Answerable: answer text wrong | 0/20 (0%) |
| Answerable: right text but the expected document was not cited | 0/20 (0%) |
| Answerable: wrongly refused | 1/20 (5%) |
| Unanswerable: correctly refused | 8/8 (100%) |
| Unanswerable: answered anyway (made-up answer) | 0/8 (0%) |
| Errors (e.g. rate limit) | 0 |

How the unanswerable questions were refused:
| Refused by | Count | What it shows |
|---|---|---|
| The similarity cutoff | 4 | never reached the AI |
| The AI said 'not found' | 4 | the AI refuses on its own (this is the real test) |
| The citation rule | 0 | the AI tried to answer; only the rule stopped it |

Wrongly refused because: the AI said not found (1)
(If most are 'below the cutoff', lower MIN_SIMILARITY. If they are 'the AI said not found', look at retrieval and the prompt instead.)

Problems:
- h01 wrongly_refused [model_said_not_found]: What time does the standard working day start and end? -> "I couldn't find this in the documents you have access to."

## How to read these numbers

- This run used 20 answerable questions over 35 passages. One question moves a percentage by about 5.0 points, so small differences are noise.
- Retrieval numbers do not involve the AI. They measure the search alone. Because the AI receives the top 5 passages, Hit@5 tells you whether the evidence reached it; Hit@1 tells you how sharply the search ranks.
- Similarity cannot tell a near-miss question from a real one: near-miss questions can score as high as real ones, because they share vocabulary with the documents. Only the AI can refuse them, so test that with --with-llm.
- A small or invented corpus is easier than real documents. Compare against the random-guessing column, and re-run on your own documents before quoting a number.
- Quote results together with the setup: corpus size, question count, chunk size and model.
