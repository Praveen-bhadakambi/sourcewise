"""Turns an evaluation report (a dict) into text for the screen or a Markdown file."""
from __future__ import annotations

from evaluation.harness import HIT_LEVELS


def pct(count: int, total: int) -> str:
    return f"{count}/{total} ({round(100 * count / total)}%)" if total else "n/a"


def _table(headers: list[str], rows: list[list[str]], markdown: bool) -> str:
    if markdown:
        lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
        lines += ["| " + " | ".join(str(c).replace("|", "/") for c in row) + " |" for row in rows]
        return "\n".join(lines)
    widths = [max(len(str(x)) for x in [h] + [r[i] for r in rows]) for i, h in enumerate(headers)]
    fmt = "  ".join("{:<%d}" % w for w in widths)
    return "\n".join(["  " + fmt.format(*headers).rstrip(), "  " + "  ".join("-" * w for w in widths)]
                     + ["  " + fmt.format(*[str(c) for c in r]).rstrip() for r in rows])


def _hit_row(label: str, block: dict) -> list[str]:
    n = block["questions"]
    return [label, str(n)] + [pct(block[f"hit@{k}"], n) for k in HIT_LEVELS] + [f"{block['mrr']:.2f}"]


def render(report: dict, markdown: bool = False) -> str:
    h1 = (lambda t: f"# {t}") if markdown else (lambda t: f"=== {t} ===")
    h2 = (lambda t: f"\n## {t}\n") if markdown else (lambda t: f"\n{t}\n" + "-" * len(t))
    out: list[str] = []

    s, corpus, qs = report["settings"], report["corpus"], report["questions"]
    out.append(h1("Sourcewise evaluation results"))
    stamp = f"Generated {report['generated_at']}" + (f", commit {report['git_commit']}" if report.get("git_commit") else "")
    out.append(f"*{stamp}*\n" if markdown else stamp)
    out.append(h2("Setup"))
    out.append(_table(["Setting", "Value"], [
        ["Embedding model", s["embedding_model"]],
        ["Chunk size / overlap (words)", f"{s['chunk_words']} / {s['chunk_overlap_words']}"],
        ["Passages sent to the AI (top_k)", s["top_k"]],
        ["Not-found cutoff (MIN_SIMILARITY)", s["min_similarity"]],
        ["Corpus", f"{corpus['documents']} documents, {corpus['passages']} passages"],
        ["Questions", f"{qs['answerable']} answerable, {qs['unanswerable']} unanswerable"],
    ], markdown))

    r = report["retrieval"]
    n = r["questions"]
    out.append(h2("Retrieval: does search bring back the right passage?"))
    rows = [[f"Hit@{k}", pct(r[f"hit@{k}"], n), f"{round(100 * r['chance'].get(f'hit@{k}', 0))}%" if r.get("chance") else ""]
            for k in HIT_LEVELS]
    rows.append(["MRR", f"{r['mrr']:.2f}", ""])
    out.append(_table(["Metric", "Result", "Random guessing would score"], rows, markdown))
    out.append("")
    out.append("Hit@k = share of questions whose right passage is among the first k results. "
               "MRR = average of 1/rank of the right passage (1.00 means always first).")
    if r["gold_missing"]:
        out.append(f"\nWARNING: for {r['gold_missing']} question(s) no passage contains the evidence phrase "
                   "(it may be split across two passages at this chunk size). They count as misses.")

    headers = ["", "Questions"] + [f"Hit@{k}" for k in HIT_LEVELS] + ["MRR"]
    out.append(h2("By question type"))
    out.append(_table(["Type"] + headers[1:], [_hit_row(k, v) for k, v in r["by_category"].items()], markdown))
    out.append(h2("By document (which documents are hardest to search?)"))
    out.append(_table(["Document"] + headers[1:], [_hit_row(k, v) for k, v in r["by_document"].items()], markdown))

    g = report["gate"]
    c, at = g["counts"], g["at_threshold"]
    out.append(h2(f"The \"not found\" cutoff (MIN_SIMILARITY = {g['threshold']})"))
    out.append(_table(["Check", "Result"], [
        ["Answerable questions let through to the AI", pct(at["answerable_kept"], c["answerable"])],
        ["Out-of-scope questions rejected by the cutoff", pct(at["out_of_scope_rejected"], c["out_of_scope"])],
        ["Near-miss questions rejected by the cutoff", pct(at["near_miss_rejected"], c["near_miss"]) + "  (the AI must refuse these)"],
    ], markdown))
    out.append("")
    sim = g["similarity"]
    out.append("Best-match similarity per group (min / median / max):")
    out.append(_table(["Group", "Min", "Median", "Max"], [
        [name.replace("_", " "), *(str(v[k]) for k in ("min", "median", "max"))] if (v := sim[name]) else [name, "-", "-", "-"]
        for name in ("answerable", "out_of_scope", "near_miss")], markdown))
    out.append(f"\nSuggested cutoff: {g['suggestion'].get('value')}. {g['suggestion'].get('reason', '')}")
    out.append("\nAnswerable questions closest to the cutoff (a real question scoring lower than the cutoff would be refused):")
    out.append(_table(["Question", "Similarity", "Margin over cutoff"], [
        [f"{x['id']}: {x['question']}", x["similarity"], f"{x['similarity'] - g['threshold']:+.3f}"]
        for x in g["lowest_answerable"]], markdown))
    out.append("\nUnanswerable questions closest to the cutoff (the highest scores; out_of_scope ones should stay below it):")
    out.append(_table(["Question", "Type", "Similarity", "Margin under cutoff"], [
        [f"{x['id']}: {x['question']}", x["category"], x["similarity"], f"{g['threshold'] - x['similarity']:+.3f}"]
        for x in g["highest_unanswerable"]], markdown))
    out.append("\nSweep: what each possible cutoff would do on these questions")
    out.append(_table(["Cutoff", "Answerable let through", "Out-of-scope rejected", "Near-miss rejected"], [
        [f"{x['threshold']:.2f}", pct(x["answerable_kept"], c["answerable"]),
         pct(x["out_of_scope_rejected"], c["out_of_scope"]), pct(x["near_miss_rejected"], c["near_miss"])]
        for x in g["sweep"]], markdown))

    out.append(h2("Right passage found, but not ranked first"))
    def slip_line(x):
        first = x.get("ranked_first")
        line = f"- {x['id']} (rank {x['rank']}), expected {x['expected_doc']}: {x['question']}"
        if first:
            place = f"page {first['page']}" if first["page"] is not None else (first["section"] or "")
            line += f"\n    ranked first instead: {first['title']} {place} (similarity {first['similarity']}) \"{first['text']}...\""
        return line
    out.append("\n".join(slip_line(x) for x in report["slips"]) or "None.")

    out.append(h2("Misses: right passage not in the top 5"))
    if not report["failures"]:
        out.append("None.")
    for f in report["failures"]:
        where = "not in the top 10" if f["first_gold_rank"] is None else f"found at rank {f['first_gold_rank']}"
        out.append(f"- {f['id']} [{f['category']}] {f['question']}\n  expected: {f['expected_doc']}; {where}"
                   + ("; no passage contains the evidence phrase" if f["gold_chunks"] == 0 else ""))
        for t in f["top"]:
            place = f"page {t['page']}" if t["page"] is not None else (t["section"] or "")
            out.append(f"    got: {t['title']} {place} (similarity {t['similarity']}) \"{t['text']}...\"")

    e2e = report.get("end_to_end")
    if e2e:
        out.append(h2(f"Full pipeline with the AI ({e2e['model']})"))
        cnt = e2e["counts"]
        a, u = e2e["answerable_total"], e2e["unanswerable_total"]
        out.append(_table(["Result", "Count"], [
            ["Answerable: correct answer with the right source", pct(cnt.get("correct", 0), a)],
            ["Answerable: answer text wrong", pct(cnt.get("wrong_answer", 0), a)],
            ["Answerable: right text but the expected document was not cited", pct(cnt.get("wrong_source", 0), a)],
            ["Answerable: wrongly refused", pct(cnt.get("wrongly_refused", 0), a)],
            ["Unanswerable: correctly refused", pct(cnt.get("correctly_refused", 0), u)],
            ["Unanswerable: answered anyway (made-up answer)", pct(cnt.get("answered_anyway", 0), u)],
            ["Errors (e.g. rate limit)", str(cnt.get("error", 0))],
        ], markdown))
        by = e2e.get("unanswerable_refused_by")
        if by and any(by.values()):
            cutoff, said, blocked = by.get("cutoff", 0), by.get("ai_said_not_found", 0), by.get("uncited_answer_blocked", 0)
            out.append("\nHow the unanswerable questions were refused:")
            out.append(_table(["Refused by", "Count", "What it shows"], [
                ["The similarity cutoff", str(cutoff), "never reached the AI"],
                ["The AI said 'not found'", str(said), "the AI refuses on its own (this is the real test)"],
                ["The citation rule", str(blocked), "the AI tried to answer; only the rule stopped it"],
            ], markdown))
            if blocked:
                out.append(f"\nThe {blocked} blocked answer(s) mean the AI would have answered. Read them below.")
        if e2e.get("blocked_answers"):
            out.append("\nAnswers the citation rule blocked (the AI tried to answer an unanswerable question):")
            for b in e2e["blocked_answers"]:
                out.append(f"- {b['id']}: {b['question']}\n    the AI wrote: \"{(b.get('raw_answer') or '')[:300]}\"")
        if e2e.get("refusal_reasons"):
            plain = {"low_retrieval_confidence": "best match below the cutoff", "no_matching_content": "nothing retrievable",
                     "model_said_not_found": "the AI said not found", "answer_had_no_valid_citations": "the answer cited no source"}
            out.append("\nWrongly refused because: " + "; ".join(
                f"{plain.get(reason, reason)} ({count})" for reason, count in sorted(e2e["refusal_reasons"].items())))
            out.append("(If most are 'below the cutoff', lower MIN_SIMILARITY. If they are 'the AI said not found', "
                       "look at retrieval and the prompt instead.)")
        if e2e["problems"]:
            out.append("\nProblems:")
            for p in e2e["problems"]:
                why = f" [{p['reason']}]" if p.get("reason") else ""
                out.append(f"- {p['id']} {p['outcome']}{why}: " + (p.get("question", "") + f" -> \"{p.get('answer', '')[:140]}\"" if "answer" in p else p.get("detail", "")))
                if p.get("raw_answer") is not None:
                    out.append(f"    what the AI actually wrote: \"{p['raw_answer'][:300]}\"" if p["raw_answer"] else "    what the AI actually wrote: (nothing: an empty answer)")

    out.append(h2("How to read these numbers"))
    one = round(100 / qs["answerable"], 1) if qs["answerable"] else 0
    out.append(
        f"- This run used {qs['answerable']} answerable questions over {corpus['passages']} passages. "
        f"One question moves a percentage by about {one} points, so small differences are noise.\n"
        "- Retrieval numbers do not involve the AI. They measure the search alone. Because the AI receives the top "
        f"{report['settings']['top_k']} passages, Hit@{report['settings']['top_k']} tells you whether the evidence reached it; "
        "Hit@1 tells you how sharply the search ranks.\n"
        "- Similarity cannot tell a near-miss question from a real one: near-miss questions can score as high as real "
        "ones, because they share vocabulary with the documents. Only the AI can refuse them, so test that with "
        "--with-llm.\n"
        "- A small or invented corpus is easier than real documents. Compare against the random-guessing column, "
        "and re-run on your own documents before quoting a number.\n"
        "- Quote results together with the setup: corpus size, question count, chunk size and model.")
    return "\n".join(out) + "\n"


def render_sweep(reports: list[dict], markdown: bool = False) -> str:
    rows = []
    for rep in reports:
        r, g, s = rep["retrieval"], rep["gate"], rep["settings"]
        n, c = r["questions"], g["counts"]
        low = (g["similarity"]["answerable"] or {}).get("min")
        high = (g["similarity"]["out_of_scope"] or {}).get("max")
        rows.append([f"{s['chunk_words']}/{s['chunk_overlap_words']}", str(rep["corpus"]["passages"]),
                     pct(r["hit@1"], n), pct(r["hit@3"], n), pct(r["hit@5"], n), f"{r['mrr']:.2f}",
                     pct(g["at_threshold"]["answerable_kept"], c["answerable"]),
                     pct(g["at_threshold"]["out_of_scope_rejected"], c["out_of_scope"]),
                     "-" if low is None else f"{low:.3f}", "-" if high is None else f"{high:.3f}",
                     "-" if low is None or high is None else f"{low - high:+.3f}"])
    title = "# Chunk size comparison\n" if markdown else "=== Chunk size comparison ==="
    table = _table(["Chunk/overlap", "Passages", "Hit@1", "Hit@3", "Hit@5", "MRR", "Let through", "Out-of-scope rejected",
                    "Lowest real", "Highest unrelated", "Gap"], rows, markdown)
    note = ("Gap = the lowest similarity among real questions minus the highest among unrelated ones. "
            "A bigger positive gap means the cutoff has more room; near zero or negative means the groups overlap.")
    return f"{title}\n{table}\n\n{note}\n"
