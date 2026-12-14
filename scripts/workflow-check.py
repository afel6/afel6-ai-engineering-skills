#!/usr/bin/env python3
"""Check a workflow spec the way agent-workflow-orchestration says to.

The spec is one JSON object: a "start" step id, a "steps" list, an "edges"
list and a "dead_letter" name. Each step has an "id", a "kind" (llm, tool,
human, fan_out or loop), a "timeout_s", and the fields its kind needs:
"side_effect", "idempotency_key", "retry", "compensation", "output_schema",
"on_invalid", "on_timeout", "max_concurrency", "max_iterations",
"stop_when" and "terminal". An edge has "from", "to", and "loop": true when
it goes back round a loop. The skill's references/workflow-spec.md gives
every field.

Checks:
    WFO-01  Structure: every step is an object with a unique id and a known
            kind; "terminal" and "side_effect" are true or false; every edge
            is an object whose "from" and "to" name steps; "start" names a
            step; no step key is a field spelled another way ("sideEffect",
            "side_effects", "has_side_effect").
    WFO-02  Graph shape: with the edges marked "loop" left out, the graph
            (the on_invalid and on_timeout routes included) has no cycle;
            a loop edge leaves a loop step; a terminal step has no outgoing
            edge. A loop edge on no cycle of the whole graph is a warning.
    WFO-03  Termination: every step is reachable from "start", at least one
            step is terminal, and every reachable step can reach a terminal
            step. A step named as another step's compensation is exempt.
    WFO-04  Timeouts: every step has a finite timeout_s above zero.
    WFO-05  Side effects: a step with side_effect true states its retry
            policy; one with more than one attempt has an idempotency_key;
            no key placeholder is named like an attempt counter, a clock
            read or a random value (a name heuristic; Temporal's replay-safe
            workflow.* helpers pass). A key with no placeholder, or the
            same as another step's key, is a warning.
    WFO-06  Retry policy: max_attempts is a whole number of at least 1 (the
            first attempt included). More than one attempt needs initial_s
            above zero, a backoff of "exponential" or "fixed", a max_s not
            below initial_s, and a known jitter; no jitter is a warning, and
            so is an llm or fan_out step with no retry policy.
    WFO-07  Compensation: it names another step, and that step has an
            idempotency_key and more than one attempt.
    WFO-08  Human steps: on_timeout names another step.
    WFO-09  Fan-out steps: max_concurrency is a whole number of at least 1.
    WFO-10  LLM steps: an output_schema (a non-empty object or a schema
            name), or an on_invalid fallback that names another step.
    WFO-11  Loop steps: max_iterations is a whole number of at least 1, and
            stop_when is a non-empty criterion.
    WFO-12  Dead letter: the spec names where a run goes once its retries
            are spent.

Not checked: whether the code matches the spec, whether the target system
honours the idempotency key, whether a timeout, a cap or a schema is
sensible, and whether the orchestration code is deterministic.

Usage:
    python workflow-check.py <spec.json> [--json] [--strict]
    python workflow-check.py --self-test

Exit codes:
    0  No failing check (warnings are printed; --strict makes them fail).
    1  At least one check failed.
    2  Bad usage, a path that is not a readable file, a file over 10 MB
       (10,485,760 bytes), a file that is not
       UTF-8 (a byte-order mark is accepted), malformed JSON (a key stated
       twice, NaN or Infinity included), a root that is not an object, no
       steps to check, or an internal error: one line on stderr, never a
       traceback.

Standard library only; paths are printed with forward slashes.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Callable

EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2
KINDS = ("llm", "tool", "human", "fan_out", "loop")
BACKOFFS = ("exponential", "fixed")
JITTERS = ("full", "equal", "decorrelated", "none")
# A placeholder that holds one of these names, or calls a name with one of them as a word, reads the
# clock or a random source on every call.
CALL_NAMES = frozenset({"now", "utcnow", "uuid1", "uuid4", "uuid7", "uuidv1", "uuidv4", "uuidv7", "randomuuid",
                        "random", "randint", "randrange", "token_hex", "token_urlsafe", "nonce", "ulid", "nanoid",
                        "cuid", "time_ns", "monotonic", "monotonic_ns", "perf_counter"})
# A placeholder made only of these names (and the ones above) is new on every call.
VOLATILE_NAMES = CALL_NAMES | {"today", "time", "timestamp", "date", "datetime", "rand", "uuid", "v1", "v4", "v7"}
# A placeholder with one of these words, alone or inside a snake_case or camelCase name, changes per attempt.
ATTEMPT_WORDS = frozenset({"attempt", "attempts", "retry", "retries"})
# Temporal's workflow API (workflow.now(), workflow.uuid4(), Workflow.randomUUID()) gives the same value on replay.
DETERMINISTIC_ROOT = "workflow."
PLACEHOLDER_RE = re.compile(r"\$?\{([^{}]*)\}")
WORD_RE = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
CALLED_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z0-9_]+)\s*\(")  # from a name's start only: linear on a long name
CLOCK_RE = re.compile(r"\bnew\s+Date\s*\(\s*\)")  # JavaScript's argument-free new Date() reads the clock
MAX_SPEC_BYTES = 10 * 1024 * 1024  # a larger file is refused before it is read
STEP_FIELDS = ("id", "kind", "timeout_s", "terminal", "side_effect", "retry", "idempotency_key", "compensation",
               "output_schema", "on_invalid", "on_timeout", "max_concurrency", "max_iterations", "stop_when")
GUARDED_KINDS = ("llm", "fan_out")  # paid or multiplied calls whose engine retry default may be unbounded
CHECK_RANGE = "WFO-01..WFO-12"
EVIDENCE_LIMIT = 120
MISSING = object()

Finding = dict[str, Any]
Add = Callable[..., None]


class SpecError(Exception):
    """Input the checker cannot judge: reported as one line, exit 2."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # one line instead of usage text
        raise SpecError(f"usage: {message}")


def printable(text: str) -> str:
    """Text with invisible and direction characters escaped as \\uXXXX."""
    return "".join(c if c.isprintable() else "\\u%04x" % ord(c) for c in text)


def show(value: Any) -> str:
    """A value as JSON text, with invisible and direction characters escaped."""
    if value is MISSING:
        return "missing"
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except ValueError:
        text = type(value).__name__
    text = printable(text)
    return text if len(text) <= EVIDENCE_LIMIT else text[:EVIDENCE_LIMIT] + "..."


def is_text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def is_positive_int(value: Any) -> bool:
    """A whole number of at least 1; 4.0 counts, since JSON does not tell it from 4."""
    if isinstance(value, float):
        return value.is_integer() and value >= 1
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def is_positive_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return (isinstance(value, int) or math.isfinite(value)) and value > 0


def validate_root(data: Any) -> None:
    if not isinstance(data, dict):
        raise SpecError("the spec must be a JSON object")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise SpecError('the spec has no "steps" list with at least one step, so there is nothing to check')


class Graph:
    """Valid steps by id and the edges between them."""

    def __init__(self) -> None:
        self.by_id: dict[str, dict[str, Any]] = {}
        self.main: dict[str, list[str]] = {}
        self.explicit: dict[str, list[str]] = {}
        self.loops: list[tuple[str, str]] = []

    def names(self, value: Any, me: dict[str, Any] | None = None) -> bool:
        """True when value is the id of a step other than `me`."""
        return isinstance(value, str) and value in self.by_id and self.by_id[value] is not me


def _label(index: int, step: Any) -> str:
    if isinstance(step, dict) and is_text(step.get("id")):
        return "step " + show(step["id"])
    return "steps[%d]" % index


def _fold(name: str) -> str:
    """The name without case, "_", "-", white space, a leading "is" or "has" and a trailing "s"."""
    return re.sub(r"^(?:is|has)|s$", "", re.sub(r"[\s_-]", "", name.lower()))


FOLDED_FIELDS = {_fold(field): field for field in STEP_FIELDS}


def _misspelled(label: str, step: dict[str, Any], add: Add) -> None:
    """A key that differs from a step field only in case, "_", "-", white space, a leading "is" or "has" or a
    trailing "s" would skip that field's check."""
    for name in step:
        field = FOLDED_FIELDS.get(_fold(name))
        if field is not None and name != field:
            add("WFO-01", f"{label}: {show(name)} is not a field the checker reads", f"{show(name)}: " + show(step[name]),
                f"Rename it to {field}; spelled another way, its check does not run.")


def _structure(spec: dict[str, Any], add: Add) -> tuple[list[tuple[str, dict[str, Any]]], Graph]:
    graph, steps = Graph(), []
    for index, step in enumerate(spec["steps"]):
        label = _label(index, step)
        if not isinstance(step, dict):
            add("WFO-01", f"{label} is not an object", show(step), "Write each step as a JSON object.")
            continue
        steps.append((label, step))
        sid = step.get("id", MISSING)
        if not is_text(sid):
            add("WFO-01", f"{label} has no usable id", "id: " + show(sid), "Give the step a non-empty string id.")
        elif sid in graph.by_id:
            add("WFO-01", f"{label} is defined twice", "id: " + show(sid), "Give every step its own id.")
        else:
            graph.by_id[sid] = step
        if step.get("kind", MISSING) not in KINDS:
            add("WFO-01", f"{label} has an unknown kind", "kind: " + show(step.get("kind", MISSING)),
                "Use one of: " + ", ".join(KINDS) + ".")
        for flag in ("terminal", "side_effect"):
            if flag in step and not isinstance(step[flag], bool):
                add("WFO-01", f"{label}: {flag} is not true or false", f"{flag}: " + show(step[flag]),
                    f"Write {flag} as the JSON literal true or false.")
        _misspelled(label, step, add)
    if not graph.names(spec.get("start", MISSING)):
        add("WFO-01", "start does not name a step", "start: " + show(spec.get("start", MISSING)),
            "Set start to the id of the first step.")
    return steps, graph


def _edges(spec: dict[str, Any], graph: Graph, add: Add) -> None:
    graph.main = {sid: [] for sid in graph.by_id}
    graph.explicit = {sid: [] for sid in graph.by_id}
    edges = spec.get("edges", [])
    if not isinstance(edges, list):
        add("WFO-01", "edges is not a list", "edges: " + show(edges), "Write edges as a list of objects.")
        edges = []
    for index, edge in enumerate(edges):
        ok = (isinstance(edge, dict) and graph.names(edge.get("from")) and graph.names(edge.get("to"))
              and isinstance(edge.get("loop", False), bool))
        if not ok:
            add("WFO-01", f"edges[{index}] is not a valid edge", show(edge),
                'Write {"from": <step id>, "to": <step id>}, with "loop": true only on a loop edge.')
            continue
        if edge.get("loop", False):
            graph.loops.append((edge["from"], edge["to"]))
        else:
            graph.main[edge["from"]].append(edge["to"])
            graph.explicit[edge["from"]].append(edge["to"])
    for sid, step in graph.by_id.items():
        for kind, field in (("llm", "on_invalid"), ("human", "on_timeout")):
            if step.get("kind") == kind and graph.names(step.get(field), step):
                graph.main[sid].append(step[field])


def _cycle_steps(graph: Graph) -> list[str]:
    """Steps on a cycle of the non-loop edges (Kahn, then Kahn backwards)."""
    indegree = {sid: 0 for sid in graph.main}
    for targets in graph.main.values():
        for target in targets:
            indegree[target] += 1
    queue = [sid for sid, n in indegree.items() if n == 0]
    while queue:
        for target in graph.main[queue.pop()]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    rest = {sid for sid, n in indegree.items() if n > 0}
    preds: dict[str, list[str]] = {sid: [] for sid in rest}
    outdegree = {sid: 0 for sid in rest}
    for sid in rest:
        for target in graph.main[sid]:
            if target in rest:
                preds[target].append(sid)
                outdegree[sid] += 1
    queue = [sid for sid, n in outdegree.items() if n == 0]
    while queue:
        sid = queue.pop()
        rest.discard(sid)
        for pred in preds[sid]:
            outdegree[pred] -= 1
            if outdegree[pred] == 0:
                queue.append(pred)
    return sorted(rest)


def _reach(starts: list[str], adjacency: dict[str, list[str]]) -> set[str]:
    seen, queue = set(starts), list(starts)
    while queue:
        for target in adjacency.get(queue.pop(), []):
            if target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


def _components(adjacency: dict[str, list[str]]) -> dict[str, int]:
    """The strongly connected component of every step (Tarjan's algorithm, without recursion)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    component: dict[str, int] = {}
    stack: list[str] = []
    for root in adjacency:
        if root in index:
            continue
        index[root] = low[root] = len(index)
        stack.append(root)
        work = [(root, iter(adjacency[root]))]
        while work:
            node, targets = work[-1]
            for target in targets:
                if target not in index:
                    index[target] = low[target] = len(index)
                    stack.append(target)
                    work.append((target, iter(adjacency[target])))
                    break
                if target not in component:
                    low[node] = min(low[node], index[target])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index[node]:
                    while True:
                        member = stack.pop()
                        component[member] = index[node]
                        if member == node:
                            break
    return component


def _shape(graph: Graph, add: Add) -> None:
    cycle = _cycle_steps(graph)
    if cycle:
        add("WFO-02", "the graph has a cycle that is not a declared loop", "steps on the cycle: " + show(cycle),
            'Mark the edge that goes back as "loop": true and start it at a loop step with a cap.')
    loops_from: dict[str, list[str]] = {sid: [] for sid in graph.by_id}
    for source, target in graph.loops:
        loops_from[source].append(target)
    component = _components({sid: graph.main[sid] + loops_from[sid] for sid in graph.by_id})
    for source, target in graph.loops:
        if graph.by_id[source].get("kind") != "loop":
            add("WFO-02", f"a loop edge leaves step {show(source)}, which is not a loop step",
                f"loop edge: {show(source)} -> {show(target)}",
                "Start every loop edge at a loop step, which holds max_iterations and stop_when.")
        elif component[source] != component[target]:
            add("WFO-02", f"the loop edge from step {show(source)} closes no cycle",
                f"loop edge: {show(source)} -> {show(target)}",
                'Point the loop edge back at an earlier step, or drop "loop".', severity="WARN")
    for sid, step in graph.by_id.items():
        out = graph.explicit[sid] + loops_from[sid]
        if step.get("terminal") is True and out:
            add("WFO-02", f"terminal step {show(sid)} has an outgoing edge", "edges to: " + show(out),
                "Drop terminal from the step or remove its outgoing edges.")


def _termination(spec: dict[str, Any], graph: Graph, add: Add) -> None:
    every = {sid: list(targets) for sid, targets in graph.main.items()}
    for source, target in graph.loops:
        every[source].append(target)
    exempt = {s["compensation"] for s in graph.by_id.values() if graph.names(s.get("compensation"), s)}
    terminals = [sid for sid, s in graph.by_id.items() if s.get("terminal") is True]
    if not terminals:
        add("WFO-03", "no step is terminal", "terminal steps: []", 'Mark each step that ends a run "terminal": true.')
    backwards: dict[str, list[str]] = {sid: [] for sid in every}
    for source, targets in every.items():
        for target in targets:
            backwards[target].append(source)
    finishes = _reach(terminals, backwards)
    start = spec.get("start")
    reached = _reach([start], every) if graph.names(start) else set(graph.by_id)
    for sid in graph.by_id:
        if sid in exempt:
            continue
        if sid not in reached:
            add("WFO-03", f"step {show(sid)} is not reachable from start", "unreachable: " + show(sid),
                "Add an edge into the step, or remove it.")
        elif terminals and sid not in finishes:
            why = "is a dead end" if not every[sid] else "cannot reach a terminal step"
            add("WFO-03", f"step {show(sid)} {why}", "no path to a terminal step from " + show(sid),
                "Add an edge to a terminal step, or mark the step terminal.")


def _timeouts(steps: list[tuple[str, dict[str, Any]]], add: Add) -> None:
    for label, step in steps:
        value = step.get("timeout_s", MISSING)
        if not is_positive_number(value):
            add("WFO-04", f"{label} has no finite timeout_s above zero", "timeout_s: " + show(value),
                "Set timeout_s to the longest the step may run, in seconds.")


def _volatile(key: str) -> str | None:
    """The first placeholder named like an attempt counter, a clock read or a random value."""
    for expr in PLACEHOLDER_RE.findall(key):
        names = [n for n in re.split(r"[^A-Za-z0-9_]+", expr) if n]
        lowered = {n.lower() for n in names}
        words = {w.lower() for n in names for w in WORD_RE.findall(n)}
        if words & ATTEMPT_WORDS:
            return expr
        if expr.lower().startswith(DETERMINISTIC_ROOT):
            continue
        called = {w.lower() for n in CALLED_RE.findall(expr) for w in WORD_RE.findall(n)}
        if (lowered | called) & CALL_NAMES or (lowered and lowered <= VOLATILE_NAMES) or CLOCK_RE.search(expr):
            return expr
    return None


def _key_rule(label: str, key: Any, seen: dict[str, str], add: Add) -> None:
    if key is not MISSING and not is_text(key):
        add("WFO-05", f"{label}: idempotency_key is not a non-empty string", "idempotency_key: " + show(key),
            "Write the key as a template such as {run_id}:<step id>.")
    elif is_text(key) and _volatile(key) is not None:
        add("WFO-05", f"{label}: the idempotency key changes on every attempt or call",
            "placeholder: " + show(_volatile(key)),
            "Build the key from values fixed once for the run, such as the run id or the order id.")
    elif is_text(key) and not PLACEHOLDER_RE.search(key):
        add("WFO-05", f"{label}: the idempotency key is the same for every run", "idempotency_key: " + show(key),
            "Add a placeholder for the run or the business id, unless the engine scopes keys per run.",
            severity="WARN")
    elif is_text(key) and key in seen:
        add("WFO-05", f"{label}: the idempotency key is the same as the key of {seen[key]}",
            "idempotency_key: " + show(key),
            "Add the step id to the key, so a call to the same target is not taken for the other step's call.",
            severity="WARN")
    if is_text(key):
        seen.setdefault(key, label)


def _side_effects(steps: list[tuple[str, dict[str, Any]]], add: Add) -> None:
    seen: dict[str, str] = {}
    for label, step in steps:
        key = step.get("idempotency_key", MISSING)
        _key_rule(label, key, seen, add)
        if step.get("side_effect") is not True:
            continue
        retry = step.get("retry", MISSING)
        if retry is MISSING:
            add("WFO-05", f"{label} has a side effect and no stated retry policy", "retry: missing",
                'State the retry policy; {"max_attempts": 1} means it is never retried.')
            continue
        attempts = retry.get("max_attempts") if isinstance(retry, dict) else None
        if is_positive_int(attempts) and attempts > 1 and not is_text(key):
            add("WFO-05", f"{label} retries a side effect with no idempotency key",
                "max_attempts: %s, idempotency_key: %s" % (show(attempts), show(key)),
                "Add an idempotency key the target honours, or set max_attempts to 1.")


def _retry_policies(steps: list[tuple[str, dict[str, Any]]], add: Add) -> None:
    for label, step in steps:
        if "retry" not in step:
            if step.get("kind") in GUARDED_KINDS:
                add("WFO-06", f"{label} states no retry policy", "retry: missing",
                    'State it, since engine defaults differ (Temporal retries an activity without limit); '
                    '{"max_attempts": 1} means it is never retried.', severity="WARN")
            continue
        retry = step["retry"]
        if not isinstance(retry, dict):
            add("WFO-06", f"{label}: retry is not an object", "retry: " + show(retry),
                'Write retry as {"max_attempts": <n>, ...}.')
            continue
        attempts = retry.get("max_attempts", MISSING)
        if not is_positive_int(attempts):
            add("WFO-06", f"{label}: max_attempts is not a whole number of at least 1", "max_attempts: " + show(attempts),
                "Bound the attempts, the first included; 0 means no limit in some engines and no retry in others.")
            continue
        if attempts == 1:
            continue
        initial = retry.get("initial_s", MISSING)
        if not is_positive_number(initial):
            add("WFO-06", f"{label}: no backoff interval before a retry", "initial_s: " + show(initial),
                "Set initial_s, the wait before the first retry, in seconds.")
        if retry.get("backoff", MISSING) not in BACKOFFS:
            add("WFO-06", f"{label}: backoff is not exponential or fixed", "backoff: " + show(retry.get("backoff", MISSING)),
                'Set backoff to "exponential" (or "fixed").')
        ceiling = retry.get("max_s", MISSING)
        if ceiling is not MISSING and not (is_positive_number(ceiling)
                                           and (not is_positive_number(initial) or ceiling >= initial)):
            add("WFO-06", f"{label}: max_s is not a finite number at or above initial_s", "max_s: " + show(ceiling),
                "Set max_s, the longest wait between attempts, at or above initial_s.")
        jitter = retry.get("jitter", MISSING)
        if jitter is not MISSING and jitter not in JITTERS:
            add("WFO-06", f"{label}: unknown jitter", "jitter: " + show(jitter), "Use one of: " + ", ".join(JITTERS) + ".")
        elif jitter is MISSING or jitter == "none":
            add("WFO-06", f"{label} retries without jitter", "jitter: " + show(jitter),
                'Add jitter ("full") so retries from many runs do not land at the same moment.', severity="WARN")


def _compensations(steps: list[tuple[str, dict[str, Any]]], graph: Graph, add: Add) -> None:
    for label, step in steps:
        if "compensation" not in step:
            continue
        target = step["compensation"]
        if not graph.names(target, step):
            add("WFO-07", f"{label}: compensation does not name another step", "compensation: " + show(target),
                "Name the step that undoes this one.")
            continue
        undo = graph.by_id[target]
        retry = undo.get("retry")
        attempts = retry.get("max_attempts") if isinstance(retry, dict) else None
        if not is_text(undo.get("idempotency_key")) or not (is_positive_int(attempts) and attempts > 1):
            add("WFO-07", f"{label}: compensation step {show(target)} is not safe to retry until it succeeds",
                "idempotency_key: %s, max_attempts: %s" % (show(undo.get("idempotency_key", MISSING)), show(attempts)),
                "Give the compensation step an idempotency key and more than one attempt.")


def _kind_rules(steps: list[tuple[str, dict[str, Any]]], graph: Graph, add: Add) -> None:
    for label, step in steps:
        if step.get("kind") == "human" and not graph.names(step.get("on_timeout"), step):
            add("WFO-08", f"{label} waits for a person with no timeout route", "on_timeout: " + show(step.get("on_timeout", MISSING)),
                "Set on_timeout to a step that escalates or rejects; never to one that approves.")
    for label, step in steps:
        if step.get("kind") == "fan_out" and not is_positive_int(step.get("max_concurrency")):
            add("WFO-09", f"{label} fans out with no concurrency cap", "max_concurrency: " + show(step.get("max_concurrency", MISSING)),
                "Set max_concurrency to what the slowest downstream (often the model's rate limit) can take.")
    for label, step in steps:
        if step.get("kind") == "llm":
            _llm_rule(label, step, graph, add)
    for label, step in steps:
        if step.get("kind") != "loop":
            continue
        if not is_positive_int(step.get("max_iterations")):
            add("WFO-11", f"{label} loops with no iteration cap", "max_iterations: " + show(step.get("max_iterations", MISSING)),
                "Set max_iterations, and say what is returned when it is reached.")
        if not is_text(step.get("stop_when")):
            add("WFO-11", f"{label} loops with no stop criterion", "stop_when: " + show(step.get("stop_when", MISSING)),
                "Set stop_when to the condition that ends the loop early, such as a judge score.")


def _llm_rule(label: str, step: dict[str, Any], graph: Graph, add: Add) -> None:
    schema = step.get("output_schema", MISSING)
    fallback = step.get("on_invalid", MISSING)
    if schema is not MISSING and not ((isinstance(schema, dict) and schema) or is_text(schema)):
        add("WFO-10", f"{label}: output_schema is empty or not a schema", "output_schema: " + show(schema),
            "Give a JSON Schema object or the name of a schema the step validates against.")
    if fallback is not MISSING and not graph.names(fallback, step):
        add("WFO-10", f"{label}: on_invalid does not name another step", "on_invalid: " + show(fallback),
            "Point on_invalid at the fallback step.")
    if schema is MISSING and fallback is MISSING:
        add("WFO-10", f"{label} passes model output on unchecked", "output_schema: missing, on_invalid: missing",
            "Validate the output against output_schema, or route it to an on_invalid fallback step.")


def check_spec(spec: Any, label: str) -> list[Finding]:
    """Every finding for one spec. Raises SpecError when there is nothing to check."""
    validate_root(spec)
    findings: list[Finding] = []

    def add(cid: str, message: str, evidence: str, remediation: str, severity: str = "FAIL") -> None:
        findings.append({"id": cid, "severity": severity, "file": label, "line": 0,
                         "message": message, "evidence": evidence, "remediation": remediation})

    steps, graph = _structure(spec, add)
    _edges(spec, graph, add)
    _shape(graph, add)
    _termination(spec, graph, add)
    _timeouts(steps, add)
    _side_effects(steps, add)
    _retry_policies(steps, add)
    _compensations(steps, graph, add)
    _kind_rules(steps, graph, add)
    if not is_text(spec.get("dead_letter")):
        add("WFO-12", "the spec names no dead letter", "dead_letter: " + show(spec.get("dead_letter", MISSING)),
            "Name the queue, table or handler that keeps a failed run's input and last error for replay.")
    return findings


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("the key %s is stated twice in one object" % show(key))
        out[key] = value
    return out


def _no_constant(name: str) -> None:
    raise ValueError("%s is not a JSON number" % name)


def load_spec(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SpecError("file not found: " + path.as_posix())
    if not path.is_file():
        raise SpecError("not a file: " + path.as_posix())
    try:
        if path.stat().st_size > MAX_SPEC_BYTES:
            raise SpecError("file too large (over %d bytes): %s" % (MAX_SPEC_BYTES, path.as_posix()))
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise SpecError("cannot read %s: %s" % (path.as_posix(), exc.strerror or exc)) from None
    except UnicodeDecodeError:
        raise SpecError("not UTF-8 text, save it as UTF-8: " + path.as_posix()) from None
    if not text.strip():
        raise SpecError("empty file: " + path.as_posix())
    try:
        data = json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_no_constant)
    except RecursionError:
        raise SpecError("malformed JSON, nested too deeply: " + path.as_posix()) from None
    except json.JSONDecodeError as exc:
        raise SpecError("malformed JSON (%s, line %d column %d): %s"
                        % (exc.msg, exc.lineno, exc.colno, path.as_posix())) from None
    except ValueError as exc:
        raise SpecError("malformed JSON (%s): %s" % (" ".join(str(exc).split()), path.as_posix())) from None
    validate_root(data)
    return data


def _self_test_spec() -> dict[str, Any]:
    retry = {"max_attempts": 3, "initial_s": 1, "backoff": "exponential", "max_s": 30, "jitter": "full"}
    return {
        "start": "plan", "dead_letter": "runs-dead-letter",
        "steps": [
            {"id": "plan", "kind": "llm", "timeout_s": 30, "retry": dict(retry), "output_schema": {"type": "object"}},
            {"id": "work", "kind": "fan_out", "timeout_s": 300, "max_concurrency": 4, "retry": dict(retry)},
            {"id": "draft", "kind": "llm", "timeout_s": 60, "on_invalid": "approve", "retry": {"max_attempts": 1}},
            {"id": "polish", "kind": "loop", "timeout_s": 600, "max_iterations": 3, "stop_when": "score >= 0.8"},
            {"id": "approve", "kind": "human", "timeout_s": 3600, "on_timeout": "escalate"},
            {"id": "charge", "kind": "tool", "timeout_s": 30, "side_effect": True, "retry": dict(retry),
             "idempotency_key": "{run_id}:charge", "compensation": "refund"},
            {"id": "notify", "kind": "tool", "timeout_s": 30, "side_effect": True,
             "retry": {"max_attempts": 1}, "terminal": True},
            {"id": "escalate", "kind": "tool", "timeout_s": 30, "terminal": True},
            {"id": "refund", "kind": "tool", "timeout_s": 30, "side_effect": True, "retry": dict(retry),
             "idempotency_key": "{run_id}:refund"},
        ],
        "edges": [
            {"from": "plan", "to": "work"}, {"from": "work", "to": "draft"}, {"from": "draft", "to": "polish"},
            {"from": "polish", "to": "draft", "loop": True}, {"from": "polish", "to": "approve"},
            {"from": "approve", "to": "charge"}, {"from": "charge", "to": "notify"},
        ],
    }


def _self_test_faults() -> list[tuple[str, Callable[[dict[str, Any]], None]]]:
    def step(spec: dict[str, Any], sid: str) -> dict[str, Any]:
        return next(s for s in spec["steps"] if s["id"] == sid)

    return [
        ("WFO-01", lambda s: step(s, "draft").update(kind="agent")),
        ("WFO-02", lambda s: s["edges"][3].pop("loop")),
        ("WFO-03", lambda s: step(s, "notify").pop("terminal")),
        ("WFO-04", lambda s: step(s, "approve").update(timeout_s=float("inf"))),
        ("WFO-05", lambda s: step(s, "charge").update(idempotency_key="{run_id}:{attempt}")),
        ("WFO-06", lambda s: step(s, "plan")["retry"].update(max_attempts=0)),
        ("WFO-07", lambda s: step(s, "refund").pop("idempotency_key")),
        ("WFO-08", lambda s: step(s, "approve").pop("on_timeout")),
        ("WFO-09", lambda s: step(s, "work").pop("max_concurrency")),
        ("WFO-10", lambda s: step(s, "draft").pop("on_invalid")),
        ("WFO-11", lambda s: step(s, "polish").pop("max_iterations")),
        ("WFO-12", lambda s: s.pop("dead_letter")),
    ]


def run_self_test() -> int:
    """A clean spec, one planted fault per check, and one warning-only spec."""
    good = _self_test_spec()
    cases = [("clean spec", good, set(), set())]
    for cid, mutate in _self_test_faults():
        spec = copy.deepcopy(good)
        mutate(spec)
        cases.append(("planted " + cid, spec, {cid}, None))
    warn_only = copy.deepcopy(good)
    warn_only["steps"][0]["retry"]["jitter"] = "none"
    cases.append(("warning only", warn_only, set(), {"WFO-06"}))
    for name, spec, must_fail, warnings in cases:
        found = check_spec(spec, "<self-test>")
        failed = {f["id"] for f in found if f["severity"] == "FAIL"}
        warned = {f["id"] for f in found if f["severity"] == "WARN"}
        if (not must_fail and failed) or not must_fail <= failed or (warnings is not None and warned != warnings):
            sys.stderr.write("self-test failed: %s: got FAIL %s WARN %s\n" % (name, sorted(failed), sorted(warned)))
            return EXIT_FAIL
    print("workflow-check self-test OK: %d/%d cases passed (%s)" % (len(cases), len(cases), CHECK_RANGE))
    return EXIT_OK


def _report(label: str, spec: dict[str, Any], findings: list[Finding], args: argparse.Namespace) -> int:
    failed = [f for f in findings if f["severity"] == "FAIL" or args.strict]
    warnings = sum(1 for f in findings if f["severity"] == "WARN")
    edges = spec.get("edges", [])
    edge_count = len(edges) if isinstance(edges, list) else 0
    if args.json:
        print(json.dumps({"spec": label, "steps": len(spec["steps"]), "edges": edge_count,
                          "failed": len(failed), "warnings": warnings, "findings": findings},
                         indent=2, ensure_ascii=False))
        return EXIT_FAIL if failed else EXIT_OK
    for f in findings:
        print("%s  %s  %s  %s [%s]" % (f["severity"], f["id"], f["file"], f["message"], f["evidence"]))
    if failed:
        print("workflow-check FAILED - %s (%d failing, %d warnings)" % (label, len(failed), warnings))
        return EXIT_FAIL
    print("workflow-check OK - %s (%s: no failing check; %d steps, %d edges, %d warnings)"
          % (label, CHECK_RANGE, len(spec["steps"]), edge_count, warnings))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError) as exc:
                sys.stderr.write("note: console encoding unchanged: %s\n" % exc)
    parser = _Parser(prog="workflow-check.py",
                     description="Check a workflow spec (JSON) against %s." % CHECK_RANGE)
    parser.add_argument("spec", nargs="?", help="path to the workflow spec JSON file")
    parser.add_argument("--json", action="store_true", help="print the findings as JSON")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    parser.add_argument("--self-test", action="store_true", help="run the built-in cases and exit")
    try:
        args = parser.parse_args(argv)
        if args.self_test:
            return run_self_test()
        if not args.spec:
            raise SpecError("give a spec path, or --self-test")
        path = Path(args.spec)
        label = printable(path.as_posix())
        spec = load_spec(path)
        return _report(label, spec, check_spec(spec, label), args)
    except SpecError as exc:
        sys.stderr.write("error: %s\n" % printable(" ".join(str(exc).split())))
        return EXIT_ERROR
    except SystemExit as exc:  # --help
        return EXIT_OK if exc.code in (0, None) else EXIT_ERROR


if __name__ == "__main__":
    try:
        CODE = main()
    except Exception as exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write("error: internal error: %s: %s\n" % (type(exc).__name__, printable(" ".join(str(exc).split()))))
        CODE = EXIT_ERROR
    raise SystemExit(CODE)
