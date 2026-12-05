# Evaluating Sourcewise

This folder measures how good Sourcewise is, with numbers instead of impressions.

## What it measures

| Measure | Question it answers | Needs the AI? |
|---|---|---|
| **Hit@1, Hit@3, Hit@5, MRR** | When someone asks something the documents answer, does search bring back the right passage, and how near the top? | No |
| **"Not found" cutoff** | Does the similarity cutoff let real questions through and stop unrelated ones? Which questions sit closest to the line? Which cutoff would work best? | No |
| **Full pipeline** (`--with-llm`) | Is the final answer correct, cited to the right document, and does it refuse when it should? | Yes (uses API calls) |

## Quick start (from the `backend` folder, with `(.venv)` active)

```powershell
python -m evaluation.run --lint          # check the question file against the documents (no database)
python -m evaluation.run --show-chunks   # see how the documents are split into passages (no database)
python -m evaluation.run                 # measure retrieval and the cutoff (needs Docker and the embedding model)
python -m evaluation.run --chunk-words 90 140 180 250    # compare chunk sizes
python -m evaluation.run --with-llm --categories near_miss out_of_scope --delay 3   # test refusals with the AI
python -m evaluation.run --with-llm --categories paraphrase confusable --delay 3    # test answers with the AI
```

A run builds a throwaway database called `sourcewise_eval`, loads the documents, measures, and deletes it.
Your real documents, users and chat history are never touched. Reports are saved to `evaluation/results/`.

## The question file

`questions.jsonl` has one JSON object per line. Lines starting with `#` are ignored.

```json
{"id": "d01", "category": "direct", "question": "How many days of paid annual leave do full-time employees get?",
 "expected_doc": "brightwave_handbook", "evidence": ["22 days of paid annual leave"], "answer_contains": ["22"]}

{"id": "u01", "category": "out_of_scope", "question": "What is the capital of France?",
 "answerable": false, "absent_terms": ["paris", "france"]}
```

- `expected_doc`: the document's file name without its extension.
- `evidence`: a short, distinctive phrase copied from the document. A passage counts as the right one only if it
  comes from `expected_doc` and contains the phrase. Labels name a document and a phrase, not a passage number,
  so they stay valid when you change the chunk size.
- `answer_contains`: words the final answer should contain (used by `--with-llm`). `"six|6"` means six OR 6.
- `absent_terms`: words that must not appear anywhere in the documents. `--lint` checks this, so an
  "unanswerable" question cannot secretly be answerable.

Question types used here: **direct** (wording close to the document), **paraphrase** (different words, same
meaning), **confusable** (a nearby document says something similar), **mixed**, **out_of_scope** (nothing to do
with the documents) and **near_miss** (sounds related, but the answer is not there).

## Evaluating your own documents (recommended)

The bundled corpus is small and fictional. For numbers about your own material:

1. Make a folder, for example `evaluation/my_notes/`, and put 3 to 10 typed PDFs, `.md` or `.txt` files in it.
   Do not put anything else in that folder, because every file there is loaded.
2. Run `python -m evaluation.run --corpus evaluation/my_notes --show-chunks` to see the passages. Copy evidence
   phrases from the text you see.
3. Write `evaluation/my_questions.jsonl` with at least 30 answerable questions and 10 unanswerable ones.
   Include paraphrased questions: do not copy the document's wording, because real users won't.
4. Run `python -m evaluation.run --corpus evaluation/my_notes --questions evaluation/my_questions.jsonl --lint`
   until it says OK. It tells you which phrases are not found.
5. Run without `--lint` to measure. Add `--name my_notes` to keep the report under a separate name.

Use text from your own notes, not private or confidential company documents.

## Reading the results honestly

- **Compare with the "random guessing" column.** A high Hit@5 over very few passages proves little.
- **One question moves a percentage by about 100 divided by the number of questions.** With 34 questions, that is
  about 3 points, so differences of a few points are noise.
- **Near-miss questions are not the cutoff's job.** They sound related, so they pass the cutoff by design. The AI has
  to refuse them. Only `--with-llm` shows whether it does.
- **Check the margin, not just the pass rate.** The report lists the answerable questions closest to the cutoff. If the
  lowest one is only a hair above it, real users will fall below it. Aim for a clear gap on both sides.
- **The suggested cutoff comes from a small set.** Treat it as a starting point, change `MIN_SIMILARITY` in
  `backend/.env`, and run again.
- **Do not tune on the questions and then report the same questions as proof.** If you adjust chunk size or the
  cutoff to improve the numbers, keep some questions aside that you never tune on, or write new ones before quoting
  a final result.
- **Always quote the setup with the number:** number of documents and questions, chunk size, and the embedding model.

## The held-out questions (run once, at the very end)

`questions_holdout.jsonl` has 28 more questions about facts the main set never asked. Use them as a final, honest check:

1. Finish all tuning first (cutoff, chunk size, prompt, code).
2. Commit your code, so the report records which version produced the number.
3. Run it once:

```powershell
python -m evaluation.run --questions evaluation/questions_holdout.jsonl --with-llm --delay 3 --name holdout_final
```

4. Report what it shows. If you then change something to improve it and run again, the set is no longer held out.

These were written after the first set had been run, from the same documents, so they are not perfectly blind.
The most independent test is questions about your own documents.
