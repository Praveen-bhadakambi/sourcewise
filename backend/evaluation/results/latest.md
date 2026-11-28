# Sourcewise evaluation results
*Generated 2026-11-28 16:35 UTC, commit a300750*


## Setup

| Setting | Value |
|---|---|
| Embedding model | sentence-transformers/all-MiniLM-L6-v2 |
| Chunk size / overlap (words) | 180 / 30 |
| Passages sent to the AI (top_k) | 5 |
| Not-found cutoff (MIN_SIMILARITY) | 0.3 |
| Corpus | 8 documents, 35 passages |
| Questions | 34 answerable, 21 unanswerable |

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
| Out-of-scope questions rejected by the cutoff | 14/15 (93%) |
| Near-miss questions rejected by the cutoff | 2/6 (33%)  (the AI must refuse these) |

Best-match similarity per group (min / median / max):
| Group | Min | Median | Max |
|---|---|---|---|
| answerable | 0.308 | 0.522 | 0.843 |
| out of scope | 0.043 | 0.176 | 0.304 |
| near miss | 0.216 | 0.339 | 0.534 |

Suggested cutoff: 0.31. every out-of-scope question scored below every answerable one (gap 0.30 to 0.31); suggested the middle of the gap

Answerable questions closest to the cutoff (a real question scoring lower than the cutoff would be refused):
| Question | Similarity | Margin over cutoff |
|---|---|---|
| m08: Can I use a USB stick to copy files from my work laptop? | 0.3081 | +0.008 |
| p08: What time does the office bus run? | 0.3484 | +0.048 |
| m02: What is the sum insured under the group health insurance? | 0.3581 | +0.058 |
| m04: How much does lunch cost in the cafeteria? | 0.3895 | +0.090 |
| m01: When is the annual bonus paid? | 0.3911 | +0.091 |

Unanswerable questions closest to the cutoff (the highest scores; out_of_scope ones should stay below it):
| Question | Type | Similarity | Margin under cutoff |
|---|---|---|---|
| n02: How many weeks of sabbatical can employees take? | near_miss | 0.5345 | -0.234 |
| n06: How much is the relocation allowance when moving to another city? | near_miss | 0.4198 | -0.120 |
| n03: What is the stock option vesting schedule? | near_miss | 0.3436 | -0.044 |
| n01: What dental insurance coverage do employees have? | near_miss | 0.3351 | -0.035 |
| u15: How should employees invest their savings? | out_of_scope | 0.3044 | -0.004 |
| n04: Are pets allowed in the office? | near_miss | 0.2563 | +0.044 |

Sweep: what each possible cutoff would do on these questions
| Cutoff | Answerable let through | Out-of-scope rejected | Near-miss rejected |
|---|---|---|---|
| 0.10 | 34/34 (100%) | 2/15 (13%) | 0/6 (0%) |
| 0.15 | 34/34 (100%) | 5/15 (33%) | 0/6 (0%) |
| 0.20 | 34/34 (100%) | 10/15 (67%) | 0/6 (0%) |
| 0.25 | 34/34 (100%) | 13/15 (87%) | 1/6 (17%) |
| 0.30 | 34/34 (100%) | 14/15 (93%) | 2/6 (33%) |
| 0.35 | 32/34 (94%) | 15/15 (100%) | 4/6 (67%) |
| 0.40 | 27/34 (79%) | 15/15 (100%) | 4/6 (67%) |
| 0.45 | 21/34 (62%) | 15/15 (100%) | 5/6 (83%) |
| 0.50 | 19/34 (56%) | 15/15 (100%) | 5/6 (83%) |
| 0.55 | 13/34 (38%) | 15/15 (100%) | 6/6 (100%) |
| 0.60 | 12/34 (35%) | 15/15 (100%) | 6/6 (100%) |

## Right passage found, but not ranked first

- d08 (rank 2), expected performance_and_promotion: When are performance reviews held?
    ranked first instead: performance_and_promotion  (similarity 0.617) "rated 2 or lower is placed on a performance improvement plan lasting 60 days, with check-i..."
- p01 (rank 2), expected brightwave_handbook: How long is maternity leave?
    ranked first instead: brightwave_handbook Annual Leave (similarity 0.531) "Full-time employees receive 22 days of paid annual leave per calendar year. Leave must be ..."
- p08 (rank 3), expected benefits_and_facilities: What time does the office bus run?
    ranked first instead: remote_work_policy Home Office Support (similarity 0.306) "Employees receive a one-time home office allowance of 12,000 rupees after confirmation. Th..."

## Misses: right passage not in the top 5

None.

## How to read these numbers

- This run used 34 answerable questions over 35 passages. One question moves a percentage by about 2.9 points, so small differences are noise.
- Retrieval numbers do not involve the AI. They measure the search alone.
- A small or invented corpus is easier than real documents. Compare against the random-guessing column, and re-run on your own documents before quoting a number.
- Quote results together with the setup: corpus size, question count, chunk size and model.
