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
baseline's output is those top-k facts joined together. A question is
correct when the expected answer, normalised, appears verbatim in that
joined output. Top-1 accuracy scores the same rule against the top fact
alone, so a multi-document question fails at top-1 by construction and
passes at top-k only when the retrieval combined the facts it needed.
The memory model's output is its generated answer, scored by the same
rule: the expected answer, normalised, appears verbatim in the answer.
Same rule, same held-out set, both numbers reported side by side.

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
    Top-1 accuracy scores the expected answer against the top fact alone;
    top-k accuracy scores it against the joined output, so a
    multi-document question passes only when the retrieval combined the
    facts it needed. Returns counts, top-1 and top-k accuracy, the
    multi-document breakdown, and per-question results.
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
        gold = normalize(item["answer"])
        top1_ok = bool(top) and gold in normalize(top[0][0])
        output = " ".join(text for text, _, _ in top)
        topk_ok = gold in normalize(output)
        docs = []
        for _, _, doc in top:
            if doc is not None and doc not in docs:
                docs.append(doc)
        results.append({
            "question": item["question"],
            "answer": item["answer"],
            "multi_doc": is_multi_doc(item),
            "top1_fact": top[0][0] if top else "",
            "output": output,
            "docs": docs,
            "top1_correct": top1_ok,
            "topk_correct": topk_ok,
        })
    n = len(results)
    multi = [r for r in results if r["multi_doc"]]
    return {
        "total_questions": len(items),
        "held_out": n,
        "corpus_facts": len(corpus),
        "top1_accuracy": (sum(r["top1_correct"] for r in results) / n) if n else 0.0,
        "topk_accuracy": (sum(r["topk_correct"] for r in results) / n) if n else 0.0,
        "multi_doc_held_out": len(multi),
        "multi_doc_topk_accuracy": (
            (sum(r["topk_correct"] for r in multi) / len(multi)) if multi else None
        ),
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
    if report["multi_doc_held_out"]:
        print(
            f"multi-document held-out: {report['multi_doc_held_out']}, "
            f"combined top-{args.top_k} accuracy: "
            f"{report['multi_doc_topk_accuracy']:.3f}"
        )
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
    print("  The memory model must beat the baseline top-1 accuracy above")
    print("  on single-document questions, and the combined top-k accuracy")
    print("  on multi-document questions; report both numbers, the set")
    print("  size and the commit, side by side.")
    print("  This baseline is the bar — it is not the result.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
