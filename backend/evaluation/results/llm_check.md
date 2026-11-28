# Sourcewise evaluation results
*Generated 2026-11-28 06:22 UTC, commit 33618d9*


## Setup

| Setting | Value |
|---|---|
| Embedding model | sentence-transformers/all-MiniLM-L6-v2 |
| Chunk size / overlap (words) | 180 / 30 |
| Passages sent to the AI (top_k) | 5 |
| Not-found cutoff (MIN_SIMILARITY) | 0.3 |
| Corpus | 8 documents, 35 passages |
| Questions | 34 answerable, 11 unanswerable |

## Retrieval: does search bring back the right passage?

| Metric | Result | Random guessing would score |
|---|---|---|
| Hit@1 | 31/34 (91%) | 3% |
| Hit@3 | 34/34 (100%) | 9% |
| Hit@5 | 34/34 (100%) | 15% |
| Hit@10 | 34/34 (100%) | 29% |
| MRR | 0.95 |  |

Hit@k = share of questions whose right passage is among the first k results. MRR = average of 1/rank of the right passage (1.00 means always first).

## By question type

| Type | Questions | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---|---|---|---|---|---|
| confusable | 8 | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 1.00 |
| direct | 8 | 7/8 (88%) | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 0.94 |
| mixed | 8 | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 1.00 |
| paraphrase | 10 | 8/10 (80%) | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) | 0.88 |

## By document (which documents are hardest to search?)

| Document | Questions | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR |
|---|---|---|---|---|---|---|
| benefits_and_facilities | 4 | 3/4 (75%) | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) | 0.83 |
| brightwave_handbook | 8 | 7/8 (88%) | 8/8 (100%) | 8/8 (100%) | 8/8 (100%) | 0.94 |
| contractor_guidelines | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 1.00 |
| it_security_standard | 7 | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) | 1.00 |
| onboarding_guide | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 1.00 |
| performance_and_promotion | 3 | 2/3 (67%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 0.83 |
| remote_work_policy | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 1.00 |
| travel_and_expense_policy | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 1.00 |

## The "not found" cutoff (MIN_SIMILARITY = 0.3)

| Check | Result |
|---|---|
| Answerable questions let through to the AI | 34/34 (100%) |
| Out-of-scope questions rejected by the cutoff | 5/5 (100%) |
| Near-miss questions rejected by the cutoff | 2/6 (33%)  (the AI must refuse these) |

Best-match similarity per group (min / median / max):
| Group | Min | Median | Max |
|---|---|---|---|
| answerable | 0.308 | 0.522 | 0.843 |
| out of scope | 0.043 | 0.139 | 0.185 |
| near miss | 0.216 | 0.339 | 0.534 |

Suggested cutoff: 0.25. every out-of-scope question scored below every answerable one (gap 0.19 to 0.31); suggested the middle of the gap

Sweep: what each possible cutoff would do on these questions
| Cutoff | Answerable let through | Out-of-scope rejected | Near-miss rejected |
|---|---|---|---|
| 0.10 | 34/34 (100%) | 2/5 (40%) | 0/6 (0%) |
| 0.15 | 34/34 (100%) | 3/5 (60%) | 0/6 (0%) |
| 0.20 | 34/34 (100%) | 5/5 (100%) | 0/6 (0%) |
| 0.25 | 34/34 (100%) | 5/5 (100%) | 1/6 (17%) |
| 0.30 | 34/34 (100%) | 5/5 (100%) | 2/6 (33%) |
| 0.35 | 32/34 (94%) | 5/5 (100%) | 4/6 (67%) |
| 0.40 | 27/34 (79%) | 5/5 (100%) | 4/6 (67%) |
| 0.45 | 21/34 (62%) | 5/5 (100%) | 5/6 (83%) |
| 0.50 | 19/34 (56%) | 5/5 (100%) | 5/6 (83%) |
| 0.55 | 13/34 (38%) | 5/5 (100%) | 6/6 (100%) |
| 0.60 | 12/34 (35%) | 5/5 (100%) | 6/6 (100%) |

## Right passage found, but not ranked first

- d08 (rank 2): When are performance reviews held?
- p01 (rank 2): How long is maternity leave?
- p08 (rank 3): What time does the office bus run?

## Misses: right passage not in the top 5

None.

## Full pipeline with the AI (openai/gpt-oss-20b)

| Result | Count |
|---|---|
| Answerable: correct answer with the right source | 10/10 (100%) |
| Answerable: answer text wrong | 0/10 (0%) |
| Answerable: right text but the expected document was not cited | 0/10 (0%) |
| Answerable: wrongly refused | 0/10 (0%) |
| Unanswerable: correctly refused | n/a |
| Unanswerable: answered anyway (made-up answer) | n/a |
| Errors (e.g. rate limit) | 0 |

## How to read these numbers

- This run used 34 answerable questions over 35 passages. One question moves a percentage by about 2.9 points, so small differences are noise.
- Retrieval numbers do not involve the AI. They measure the search alone.
- A small or invented corpus is easier than real documents. Compare against the random-guessing column, and re-run on your own documents before quoting a number.
- Quote results together with the setup: corpus size, question count, chunk size and model.
