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

"split" is optional. Items without it are split deterministically: every
5th item (index 4, 9, 14, ...) is held out, the rest are train. Each
question's answer must appear verbatim in at least one of its facts (the
supporting fact). Include distractor facts — same entities, different
values — so keyword overlap alone is not trivially perfect.

Method: for each held-out question, rank every fact in the file by Jaccard
similarity between the question tokens and the fact tokens (lowercase
alphanumeric words, stopwords dropped), take the top-k facts, and score
the question correct when the expected answer, normalised, appears
verbatim in the system's output. The baseline's output is its top-1
retrieved fact. The memory model's output is its generated answer. Same
rule, same held-out set, both numbers reported side by side.

Usage:
    python3 scripts/memory-eval.py facts.jsonl
    python3 scripts/memory-eval.py facts.jsonl --top-k 3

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
            for field in ("question", "answer", "facts"):
                if field not in obj:
                    raise SystemExit(
                        f"{path}:{line_no}: missing field {field!r}"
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

    Corpus entries are (fact_text, fact_tokens). Stable order: ties keep
    the earlier fact first, so results are reproducible.
    """
    q_tokens = tokenize(question)
    scored = sorted(
        ((jaccard(q_tokens, tokens), idx, text) for idx, (text, tokens) in enumerate(corpus)),
        key=lambda s: (-s[0], s[1]),
    )
    return [text for _, _, text in scored[:top_k]]


def run_baseline(items, top_k=3, held_out_every=5):
    """Score the keyword baseline on the held-out split.

    Returns a dict with counts, top-1 and top-k accuracy, and per-question
    results (question, gold answer, top-1 fact, correct flags).
    """
    _, held_out = split_items(items, held_out_every)
    corpus = []
    seen = set()
    for item in items:
        for fact in item["facts"]:
            if fact not in seen:
                seen.add(fact)
                corpus.append((fact, tokenize(fact)))
    results = []
    for item in held_out:
        top = retrieve(item["question"], corpus, top_k)
        gold = normalize(item["answer"])
        top1_ok = bool(top) and gold in normalize(top[0])
        topk_ok = any(gold in normalize(f) for f in top)
        results.append({
            "question": item["question"],
            "answer": item["answer"],
            "top1_fact": top[0] if top else "",
            "top1_correct": top1_ok,
            "topk_correct": topk_ok,
        })
    n = len(results)
    return {
        "total_questions": len(items),
        "held_out": n,
        "corpus_facts": len(corpus),
        "top1_accuracy": (sum(r["top1_correct"] for r in results) / n) if n else 0.0,
        "topk_accuracy": (sum(r["topk_correct"] for r in results) / n) if n else 0.0,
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
    args = parser.parse_args(argv)

    items = load_factset(args.facts)
    report = run_baseline(items, top_k=args.top_k, held_out_every=args.held_out_every)

    print(f"memory-eval baseline — {args.facts}")
    print(f"total questions: {report['total_questions']}")
    print(f"held-out questions: {report['held_out']}")
    print(f"corpus facts: {report['corpus_facts']}")
    print(f"baseline top-1 accuracy: {report['top1_accuracy']:.3f}")
    print(f"baseline top-{args.top_k} accuracy: {report['topk_accuracy']:.3f}")
    misses = [r for r in report["results"] if not r["top1_correct"]]
    if misses:
        print(f"\nmisses (top-1), showing {min(args.show_misses, len(misses))} of {len(misses)}:")
        for r in misses[: args.show_misses]:
            print(f"  Q: {r['question']}")
            print(f"     gold: {r['answer']} | retrieved: {r['top1_fact']}")
    print("\nProtocol for the memory-model comparison (see memory-as-model):")
    print("  Run the memory-model variant on the same file and the same")
    print("  held-out split. Score a question correct when the expected")
    print("  answer, normalised, appears verbatim in the model's answer.")
    print("  The memory model must beat the baseline top-1 accuracy above;")
    print("  report both numbers, the set size and the commit, side by side.")
    print("  This baseline is the bar — it is not the result.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
