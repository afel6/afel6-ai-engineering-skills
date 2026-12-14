"""Built-in cases for graph-rag-check.py --self-test: one clean export and eval
set, and one planted fault per check GRG-01..GRG-11. Each fault changes the
clean case in place and must be reported under its check. Standard library
only; this file sits beside graph-rag-check.py."""

from __future__ import annotations

from typing import Any


def good_export() -> dict[str, Any]:
    entity = lambda i, name, kind, chunks, at: {"id": i, "name": name, "type": kind, "source_chunks": chunks, "updated_at": at}  # noqa: E731
    return {
        "graph_version": 2,
        "chunks": [{"id": c} for c in ("c1", "c2", "c3", "c4")],
        "entities": [entity("e1", "Acme Corp", "organization", ["c1"], 1), entity("e2", "Jane Doe", "person", ["c1", "c2"], 1),
                     entity("e3", "Berlin", "geo", ["c3"], 2), entity("e4", "Globex", "organization", ["c3", "c4"], 2)],
        "relations": [{"id": "r1", "source": "e2", "target": "e1", "source_chunks": ["c1"]},
                      {"id": "r2", "source": "e4", "target": "e3", "source_chunks": ["c4"]}],
        "communities": [{"id": "k0", "level": 0, "members": ["e1", "e2", "e3", "e4"], "updated_at": 2},
                        {"id": "k1", "level": 1, "parent": "k0", "members": ["e1", "e2"], "updated_at": 1},
                        {"id": "k2", "level": 1, "parent": "k0", "members": ["e3", "e4"], "updated_at": 2}],
        "summaries": [{"id": "s0", "community": "k0", "entities": ["e1", "e4"], "source_chunks": ["c1", "c3"], "built_at": 2},
                      {"id": "s1", "community": "k1", "entities": ["e1", "e2"], "source_chunks": ["c2"], "built_at": 1},
                      {"id": "s2", "community": "k2", "entities": ["e3"], "source_chunks": ["c4"], "built_at": 2}],
    }


def good_eval() -> list[dict[str, Any]]:
    answer = lambda **cites: dict({"text": "an answer"}, **cites)  # noqa: E731
    return [{"id": "q1", "scope": "local", "question": "Who does Jane Doe work for?",
             "answers": {"graphrag": answer(cited_chunks=["c1"]), "vector-rag": answer(cited_chunks=["c1"])}},
            {"id": "q2", "scope": "global", "question": "What are the main themes?",
             "answers": {"graphrag": answer(cited_summaries=["s0"]), "vector-rag": answer(cited_chunks=["c3"])}}]


FAULTS = (
    ("GRG-01", lambda g, q: g["entities"][0].pop("name")),
    ("GRG-02", lambda g, q: g["entities"][1].update(source_chunks=[])),
    ("GRG-03", lambda g, q: g["relations"][0].update(target="e9")),
    ("GRG-04", lambda g, q: g["entities"].append({"id": "e5", "name": "ACME corp.", "type": "Organization",
                                                  "source_chunks": ["c1"]})),
    ("GRG-05", lambda g, q: g["communities"][2]["members"].append("e1")),
    ("GRG-06", lambda g, q: g["communities"][1].update(parent=None)),
    ("GRG-07", lambda g, q: g["summaries"][1].update(entities=["e3"])),
    ("GRG-08", lambda g, q: g["summaries"][2].update(built_at=1)),
    ("GRG-09", lambda g, q: q.pop()),
    ("GRG-10", lambda g, q: q[0]["answers"]["graphrag"].update(cited_chunks=["c9"])),
    ("GRG-11", lambda g, q: q[1]["answers"].pop("vector-rag")),
)
