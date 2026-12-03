#!/usr/bin/env python3
"""Run the RAG-baseline half of the memory-as-model comparison.

This script measures the baseline only. It does NOT implement a memory
model, and it does not pretend to. The point of the baseline is to set the
bar a memory model must beat: if the memory model cannot beat a keyword
retrieval baseline on the same questions, with the same scoring, it has
not earned its place.

Input: a JSONL fact set, one object per line:
    {"question": "...", "answer": "...", "facts": ["...", "..."],
     "split": "train" | "held_out"}

A question may instead list facts from two documents:
    {"question": "...", "answer": "...",
     "documents": [{"doc": "prescriptions", "facts": ["..."]},
                   {"doc": "clinics", "facts": ["...", "..."]}],
     "split": "train" | "held_out"}

"split" is optional. Items without it are split deterministically: every
5th item (index 4, 9, 14, ...) is held out, the rest are train. Each
single-document question's answer must appear verbatim in one of its
facts. Each multi-document question's answer must appear in NO single
fact, only in the combination of facts from two documents — otherwise a
retriever can pass it without combining anything.

Method: for each held-out question, rank every fact in the file by Jaccard
similarity between the question tokens and the fact tokens (lowercase
alphanumeric words, stopwords dropped), and take the top-k facts. The
baseline's output is those top-k facts joined together. One shared rule
scores the final answer for both systems (see answer_matches): the
expected answer, normalised, appears verbatim in the output. A
single-document question is correct when that rule holds on its top-1
fact. A multi-document question is correct only when BOTH supporting
documents appear among the retrieved facts AND the rule holds on the
joined output: a joined string that happens to contain the answer with
only one supporting document retrieved earns no credit, because adjoining
strings are not evidence that either document supports the answer.
Top-1 accuracy scores the same rule against the top fact alone, so a
multi-document question fails at top-1 by construction.

The report gives three separate numbers, each with its own denominator
— never one pooled figure. Single-document answer accuracy is correct
single-document answers at top-1 over single-document questions.
Multi-document answer accuracy is correct multi-document answers at
top-k over multi-document questions. Source coverage is the share of
multi-document questions where BOTH supporting documents were retrieved,
whether or not the answer matched. Pooling them would let
multi-document questions that fail at top-1 drag the single-document
figure down, so the reported score would describe neither kind of
question. Source coverage is reported per system: the baseline's
coverage comes from its retrieved documents; a memory model's coverage
comes from the documents it cites with its answer (see
score_generated_answer), reported in the same shape. This runner
measures the baseline only — source_coverage.memory_model is null until
a memory-model run fills it in. A system that answers well without
covering both sources has not demonstrated the advantage it claims, and
the separate numbers show that instead of hiding it.

The script scores the frozen set exactly as given. It never selects or
filters questions by baseline performance: a question the baseline fails
stays in the set and counts against it, and no question is admitted
because the baseline passes it. An earlier version of the skill admitted
only questions the baseline passed, which made the baseline 100% by
construction and the adoption test impossible — that rule is gone, and
this script does not implement it.

Usage:
    python3 scripts/memory-eval.py facts.jsonl
    python3 scripts/memory-eval.py facts.jsonl --top-k 3
    python3 scripts/memory-eval.py facts.jsonl --json

There is no --strict flag: this script is a baseline runner, not a
checker. It reports numbers and gives no pass/fail verdict, so a flag
that makes warnings fail would be dishonest. --json prints the same
report as JSON instead of text.

Standard library only. No model calls, no network.
"""

import argparse
import json
import re
import sys

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "which", "who",
    "whom", "whose", "when", "where", "how", "does", "do", "did", "of",
    "in", "on", "at", "to", "for", "by", "with", "and", "or", "as",
}

TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text):
    return {
        t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS
    }


def normalize(text):
    return " ".join(TOKEN_RE.findall(text.lower()))


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def answer_matches(output, expected_answer):
    """The shared final-answer rule for BOTH systems in the comparison.

    The expected answer, normalised, appears verbatim in the output.
    The baseline's output is its retrieved facts joined together; a
    memory model's output is its generated answer. One function scores
    both — the memory model is never scored by a looser rule than the
    baseline, and the baseline is never scored by a looser rule than the
    memory model. Answer correctness and source coverage are separate
    numbers: this function says only whether the answer matches, never
    whether the sources were shown.
    """
    return normalize(expected_answer) in normalize(output)


def score_generated_answer(answer, item, docs_cited):
    """The specified scorer for the memory-model half of the comparison.

    answer: the model's generated answer (a string).
    item: the fact-set item, with "answer" and, for a multi-document
    question, "documents" listing the supporting documents.
    docs_cited: the document names the model cited alongside its answer
    (a list, possibly empty).

    Returns {"answer_correct": bool, "both_docs_cited": bool|None,
    "source_covered": bool|None}. answer_correct uses answer_matches —
    the same verbatim rule the baseline's joined output is scored by.
    For a multi-document question, source_covered is True only when
    both supporting documents are among docs_cited. A correct answer
    with no citations, or with only one document cited, is still
    correct as an answer, but it does not demonstrate source coverage:
    a verbatim match is not evidence that both sources support the
    answer, because a model can repeat a composite answer it memorised
    without combining anything. Report the two numbers separately.

    This runner does not call this function: there is no memory model
    here. Any memory-model run must score its answers with this rule and
    fill source_coverage.memory_model with the same shape as the
    baseline's — n, both_docs_cited, coverage — so the two systems are
    compared on the same axes.
    """
    answer_correct = answer_matches(answer, item["answer"])
    if not is_multi_doc(item):
        return {
            "answer_correct": answer_correct,
            "both_docs_cited": None,
            "source_covered": None,
        }
    supporting = sorted({d["doc"] for d in item["documents"]})
    both_cited = set(supporting) <= set(docs_cited)
    return {
        "answer_correct": answer_correct,
        "both_docs_cited": both_cited,
        "source_covered": both_cited,
    }


def load_factset(path):
    """Read a JSONL fact set. Returns a list of item dicts.

    Each item keeps its file line number so bad lines fail loudly.
    """
    items = []
    with open(path, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{line_no}: invalid JSON: {exc}")
            for field in ("question", "answer"):
                if field not in obj:
                    raise SystemExit(
                        f"{path}:{line_no}: missing field {field!r}"
                    )
            if "documents" in obj:
                docs = obj["documents"]
                if not isinstance(docs, list) or not docs:
                    raise SystemExit(
                        f"{path}:{line_no}: 'documents' must be a non-empty list"
                    )
                flat = []
                for d in docs:
                    if not isinstance(d, dict) or "doc" not in d or "facts" not in d:
                        raise SystemExit(
                            f"{path}:{line_no}: each document needs 'doc' and 'facts'"
                        )
                    if not isinstance(d["facts"], list) or not d["facts"]:
                        raise SystemExit(
                            f"{path}:{line_no}: document {d['doc']!r} has no facts"
                        )
                    flat.extend(d["facts"])
                obj["facts"] = flat
            else:
                if "facts" not in obj:
                    raise SystemExit(
                        f"{path}:{line_no}: missing field 'facts' (or 'documents')"
                    )
                if not isinstance(obj["facts"], list) or not obj["facts"]:
                    raise SystemExit(
                        f"{path}:{line_no}: 'facts' must be a non-empty list"
                    )
            obj["_line"] = line_no
            items.append(obj)
    if not items:
        raise SystemExit(f"{path}: no items found")
    return items


def is_multi_doc(item):
    """True when the item lists facts from two or more documents."""
    docs = item.get("documents")
    return isinstance(docs, list) and len({d["doc"] for d in docs}) >= 2


def fact_docs(item):
    """Map each fact of the item to its document name (None for a flat
    'facts' list)."""
    mapping = {}
    for d in item.get("documents") or []:
        for fact in d["facts"]:
            mapping[fact] = d["doc"]
    return mapping


def split_items(items, held_out_every=5):
    """Return (train, held_out). Explicit 'split' wins; otherwise every
    Nth item (index N-1, 2N-1, ...) is held out, deterministically."""
    train, held_out = [], []
    for i, item in enumerate(items):
        split = item.get("split")
        if split == "held_out" or (split is None and (i + 1) % held_out_every == 0):
            held_out.append(item)
        else:
            train.append(item)
    return train, held_out


def retrieve(question, corpus, top_k):
    """Rank corpus facts by Jaccard similarity with the question.

    Corpus entries are (fact_text, fact_tokens, doc_name). Stable order:
    ties keep the earlier fact first, so results are reproducible.
    Returns the top-k entries, not just their text, so the caller can
    report which documents the retrieved facts came from.
    """
    q_tokens = tokenize(question)
    scored = sorted(
        ((jaccard(q_tokens, entry[1]), idx, entry) for idx, entry in enumerate(corpus)),
        key=lambda s: (-s[0], s[1]),
    )
    return [entry for _, _, entry in scored[:top_k]]


def run_baseline(items, top_k=3, held_out_every=5):
    """Score the keyword baseline on the held-out split.

    The baseline's output is its top-k retrieved facts joined together.
    A single-document question is correct when the shared final-answer
    rule (answer_matches) holds on its top-1 fact. A multi-document
    question is correct only when BOTH supporting documents appear among
    the retrieved facts AND the rule holds on the joined output — a
    joined string that contains the answer with only one supporting
    document retrieved scores 0. Top-1 accuracy scores the same rule
    against the top fact alone. The frozen set is scored exactly as
    given: the script never drops a question the baseline fails, and
    never admits one because the baseline passes it. Returns the three
    separate numbers, each with its own denominator — single-document
    answer accuracy, multi-document answer accuracy, source coverage —
    plus per-question results. There is deliberately no pooled accuracy:
    a pooled figure would let multi-document questions that fail at
    top-1 drag the single-document figure down.
    """
    _, held_out = split_items(items, held_out_every)
    corpus = []
    seen = set()
    for item in items:
        docs = fact_docs(item)
        for fact in item["facts"]:
            if fact not in seen:
                seen.add(fact)
                corpus.append((fact, tokenize(fact), docs.get(fact)))
    results = []
    for item in held_out:
        top = retrieve(item["question"], corpus, top_k)
        top1_ok = bool(top) and answer_matches(top[0][0], item["answer"])
        output = " ".join(text for text, _, _ in top)
        docs = []
        for _, _, doc in top:
            if doc is not None and doc not in docs:
                docs.append(doc)
        multi = is_multi_doc(item)
        if multi:
            supporting = sorted({d["doc"] for d in item["documents"]})
            both_retrieved = set(supporting) <= set(docs)
            topk_ok = both_retrieved and answer_matches(output, item["answer"])
        else:
            supporting = []
            both_retrieved = None
            topk_ok = answer_matches(output, item["answer"])
        results.append({
            "question": item["question"],
            "answer": item["answer"],
            "multi_doc": multi,
            "supporting_docs": supporting,
            "both_docs_retrieved": both_retrieved,
            "top1_fact": top[0][0] if top else "",
            "output": output,
            "docs": docs,
            "top1_correct": top1_ok,
            "topk_correct": topk_ok,
        })
    n = len(results)
    single = [r for r in results if not r["multi_doc"]]
    multi = [r for r in results if r["multi_doc"]]

    def _accuracy(rows, key):
        return (sum(r[key] for r in rows) / len(rows)) if rows else None

    def _block(rows):
        return {
            "n": len(rows),
            "top1_correct": sum(r["top1_correct"] for r in rows),
            "top1_accuracy": _accuracy(rows, "top1_correct"),
            "topk_correct": sum(r["topk_correct"] for r in rows),
            "topk_accuracy": _accuracy(rows, "topk_correct"),
        }

    covered = sum(1 for r in multi if r["both_docs_retrieved"])
    return {
        "total_questions": len(items),
        "held_out": n,
        "corpus_facts": len(corpus),
        "top_k": top_k,
        "single_doc": _block(single),
        "multi_doc": _block(multi),
        "source_coverage": {
            "baseline": {
                "n": len(multi),
                "both_docs_retrieved": covered,
                "coverage": (covered / len(multi)) if multi else None,
            },
            # The memory-model half is specified, not implemented: this
            # runner has no model, so there is nothing to fill in. A
            # memory-model run fills this with the same shape — n,
            # both_docs_cited, coverage — scored with
            # score_generated_answer.
            "memory_model": None,
        },
        "multi_doc_held_out": len(multi),
        "multi_doc_topk_accuracy": _accuracy(multi, "topk_correct"),
        "results": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the keyword-retrieval baseline for the memory-as-model comparison."
    )
    parser.add_argument("facts", help="JSONL fact set: {question, answer, facts, split?}")
    parser.add_argument("--top-k", type=int, default=3, help="how many retrieved facts count for top-k accuracy (default: 3)")
    parser.add_argument("--held-out-every", type=int, default=5, help="without an explicit split, every Nth item is held out (default: 5)")
    parser.add_argument("--show-misses", type=int, default=5, help="how many missed questions to list (default: 5)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON instead of text (no --strict: this runner gives no pass/fail verdict)")
    args = parser.parse_args(argv)

    items = load_factset(args.facts)
    report = run_baseline(items, top_k=args.top_k, held_out_every=args.held_out_every)

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    print(f"memory-eval baseline — {args.facts}")
    print(f"total questions: {report['total_questions']}")
    print(f"held-out questions: {report['held_out']}")
    print(f"corpus facts: {report['corpus_facts']}")
    single = report["single_doc"]
    multi = report["multi_doc"]
    coverage = report["source_coverage"]["baseline"]
    print(
        f"baseline single-document top-1 accuracy: "
        f"{_fmt(single['top1_accuracy'])} "
        f"({single['top1_correct']}/{single['n']})"
    )
    print(
        f"baseline multi-document accuracy: "
        f"{_fmt(multi['topk_accuracy'])} "
        f"({multi['topk_correct']}/{multi['n']}) "
        f"— both sources retrieved + answer matched"
    )
    print(
        f"baseline source coverage: {_fmt(coverage['coverage'])} "
        f"({coverage['both_docs_retrieved']}/{coverage['n']}) "
        f"— multi-document questions where both supporting documents "
        f"were retrieved"
    )
    misses = [r for r in report["results"] if not r["top1_correct"]]
    if misses:
        print(f"\nmisses (top-1), showing {min(args.show_misses, len(misses))} of {len(misses)}:")
        for r in misses[: args.show_misses]:
            print(f"  Q: {r['question']}")
            print(f"     gold: {r['answer']} | retrieved: {r['top1_fact']}")
    print("\nProtocol for the memory-model comparison (see memory-as-model):")
    print("  Run the memory-model variant on the same file and the same")
    print("  held-out split. Score a question correct with the same rule")
    print("  as the baseline: the expected answer, normalised, appears")
    print("  verbatim in the model's answer (see score_generated_answer).")
    print("  The memory model must beat the baseline single-document")
    print("  accuracy above and the multi-document accuracy above, and")
    print("  report its source coverage — the share of multi-document")
    print("  questions where it cited both supporting documents — in the")
    print("  same shape as the baseline's. Report all three numbers, the")
    print("  set size and the commit, side by side. A model that answers")
    print("  well while covering fewer sources has not demonstrated the")
    print("  advantage it claims. The set is frozen and scored as given")
    print("  — a question the baseline fails stays in and counts against")
    print("  it. This baseline is the bar — it is not the result.")
    return 0


def _fmt(value):
    """Format an accuracy or coverage for text output; None means the
    denominator was zero, which is a missing number, not a zero."""
    return f"{value:.3f}" if value is not None else "n/a (no questions)"


if __name__ == "__main__":
    raise SystemExit(main())
