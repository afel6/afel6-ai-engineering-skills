#!/usr/bin/env python3
"""Validate a three-agent handoff record and enforce the run rules from
the harness-prompt skill (its whole-app variant).

The skill puts three agents around one prompt — a planner that writes
the spec, a generator that builds one sprint at a time, and an
evaluator that clicks through the running app and fails anything under
the bar — and the run must stop when a sprint hits the three-attempt
cap, or when the whole-run spending ceiling would be exceeded. This
script checks a run record (JSON) against those rules and fails on
any violation. It does not run the agents: it checks the record they
left behind, so a run that broke the rules cannot be reported as a
pass afterwards.

Run record shape (all costs in the same currency; the ceiling and the
next-call maximum must be set before the run starts, in the harness
inputs beside the quality bar):

    {
      "run": "my-app",
      "ceiling": 200.0,
      "next_call_max_cost": 5.0,
      "sprints": [
        {
          "id": "sprint-1",
          "planner_spec": "spec.md",
          "contract": "contract.md",
          "generator_output": "app/",
          "attempts": [
            {"verdict": "fail", "cost": 12.5, "evidence": "evaluator note, file and line"},
            {"verdict": "pass", "cost": 10.0, "evidence": "screenshot and test run"}
          ],
          "status": "passed",
          "handoff": null
        },
        {
          "id": "sprint-2",
          "planner_spec": "spec.md",
          "contract": "contract.md",
          "generator_output": "app/",
          "attempts": [
            {"verdict": "fail", "cost": 9.0, "evidence": "…"},
            {"verdict": "fail", "cost": 9.5, "evidence": "…"},
            {"verdict": "fail", "cost": 8.0, "evidence": "…"}
          ],
          "status": "blocked",
          "handoff": {
            "objections": "evaluator objections",
            "attempts_spent": 3,
            "last_failing_evidence": "screenshot and test run",
            "decision": "change the contract, change the design, or drop the feature"
          }
        }
      ]
    }

Checks:
    ORC-01  Every sprint names the planner spec, the contract and the
            generator output, and every attempt carries an evaluator
            verdict with evidence and a cost. A handoff record that
            cannot name the three agents' outputs is not a handoff.
    ORC-02  No sprint runs past three attempts. A fourth attempt is a
            violation, not a fix. When attempts carry an optional
            "issue" label, the cap is three attempts per issue; labels
            are compared without case and extra spaces. A sprint with
            labels also has a total cap of nine attempts (three issues'
            worth, MAX_SPRINT_ATTEMPTS), so a new label for each retry
            cannot buy more than nine. The evaluator sets the label,
            not the generator.
    ORC-03  A sprint with three failed attempts ends in a blocked
            handoff to a human, with the evaluator's objections, the
            attempts spent, the last failing evidence, and the decision
            the human has to make. A third failure without a handoff
            is a violation. With issue labels the count is per issue,
            and a sprint whose ninth attempt is not a pass ends the
            same way.
    ORC-04  The whole-run spending ceiling is checked before each
            sprint starts and before each attempt: the spend so far
            plus the next call's maximum possible cost must fit under
            the ceiling. The check reserves the maximum, not the
            expected cost — if the remaining budget cannot cover the
            next call at its maximum, the run must have stopped
            before that call. A sprint or attempt that starts past
            the ceiling is a violation.
    ORC-05  Every pass verdict carries evidence, every cost is a
            non-negative number, a sprint whose status says it passed
            has at least one passing attempt, and a blocked sprint's
            handoff attempt count matches the attempts actually spent.

Usage:
    python3 harness-orchestrate.py run.json
    python3 harness-orchestrate.py run.json --json

Exit code 0 means the record passes every check; 1 means at least
one check failed; 2 means the record could not be read. Standard
library only.

What this proves: the record obeys the cap and the ceiling. What it
does not prove: that the agents actually did the work the record
claims, that the evaluator really clicked through the app, or that
the costs are the real bill — the script reads the record, it cannot
verify the run behind it.
"""

import argparse
import json
import math
import os
import sys

MAX_ATTEMPTS = 3
MAX_SPRINT_ATTEMPTS = 9  # with issue labels: three issues' worth of attempts in one sprint


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _fail(findings, cid, sprint, message):
    findings.append({"id": cid, "severity": "FAIL", "sprint": sprint or "",
                     "message": message})


PASSED_STATUSES = ("passed", "pass", "done", "complete", "completed", "success", "succeeded", "ok")


def _issue_key(attempt):
    """One key per issue label, whatever its case or spacing."""
    return " ".join(str(attempt.get("issue") or "(default)").split()).casefold()


def validate(record):
    """Return a list of findings for a run record dict."""
    findings = []
    if not isinstance(record, dict):
        return [{"id": "ORC-00", "severity": "FAIL", "sprint": "",
                 "message": "run record is not a JSON object"}]
    ceiling = record.get("ceiling")
    next_max = record.get("next_call_max_cost")
    if not _is_number(ceiling) or ceiling <= 0:
        _fail(findings, "ORC-04", "", "ceiling is missing or not a positive number — set the whole-run spending ceiling before the run starts")
    if not _is_number(next_max) or next_max < 0:
        _fail(findings, "ORC-04", "", "next_call_max_cost is missing or negative — reserve the next call's maximum possible cost, not its expected cost")
    sprints = record.get("sprints")
    if not isinstance(sprints, list) or not sprints:
        _fail(findings, "ORC-01", "", "no sprints in the run record — a check that runs on zero sprints proves nothing")
        return findings
    spent = 0.0
    for sprint in sprints:
        if not isinstance(sprint, dict):
            _fail(findings, "ORC-01", "", "a sprint entry is not an object")
            continue
        sid = sprint.get("id") or "(unnamed sprint)"
        # ORC-01: the three agents' outputs are all named.
        for field in ("planner_spec", "contract", "generator_output"):
            if not sprint.get(field):
                _fail(findings, "ORC-01", sid, "missing %s — the handoff record must name the planner spec, the contract and the generator output" % field)
        attempts = sprint.get("attempts")
        if not isinstance(attempts, list) or not attempts:
            _fail(findings, "ORC-01", sid, "no attempts recorded — a sprint with no evaluator verdict is not a handoff")
            continue
        # ORC-02: the three-attempt cap (per issue when attempts carry 'issue', with a sprint total; else per sprint).
        issue_counts = {}
        has_issues = any(isinstance(a, dict) and a.get("issue") for a in attempts)
        if has_issues:
            for a in attempts:
                if isinstance(a, dict):
                    ik = _issue_key(a)
                    issue_counts[ik] = issue_counts.get(ik, 0) + 1
            for ik, cnt in issue_counts.items():
                if cnt > MAX_ATTEMPTS:
                    _fail(findings, "ORC-02", sid, "issue %r has %d attempts, past the three-attempt cap — the fourth attempt is a violation, not a fix" % (ik, cnt))
            if len(attempts) > MAX_SPRINT_ATTEMPTS:
                _fail(findings, "ORC-02", sid, "%d attempts recorded, past the total cap of %d for one sprint — a new issue label for each retry does not buy more attempts" % (len(attempts), MAX_SPRINT_ATTEMPTS))
        elif len(attempts) > MAX_ATTEMPTS:
            _fail(findings, "ORC-02", sid, "%d attempts recorded, past the three-attempt cap — the fourth attempt is a violation, not a fix" % len(attempts))
        # ORC-04: ceiling check before the sprint starts, reserving
        # the next call's maximum possible cost.
        if _is_number(ceiling) and _is_number(next_max):
            if spent + next_max > ceiling:
                _fail(findings, "ORC-04", sid, "sprint starts with %.2f spent and %.2f remaining, which cannot cover the next call at its maximum of %.2f — the run should have stopped before this sprint" % (spent, ceiling - spent, next_max))
        failed_attempts = 0
        for index, attempt in enumerate(attempts, start=1):
            if not isinstance(attempt, dict):
                _fail(findings, "ORC-01", sid, "attempt %d is not an object" % index)
                continue
            verdict = attempt.get("verdict")
            if verdict not in ("pass", "fail"):
                _fail(findings, "ORC-01", sid, "attempt %d has verdict %r, expected pass or fail" % (index, verdict))
            # ORC-05: a pass without evidence is not a pass.
            if verdict == "pass" and not attempt.get("evidence"):
                _fail(findings, "ORC-05", sid, "attempt %d passed with no evidence — a claim without evidence is not a pass" % index)
            if verdict == "fail":
                failed_attempts += 1
            cost = attempt.get("cost")
            if not _is_number(cost) or cost < 0:
                _fail(findings, "ORC-05", sid, "attempt %d has cost %r, expected a non-negative number" % (index, cost))
                cost = 0.0
            # ORC-04: ceiling check before each attempt, reserving
            # the next call's maximum possible cost.
            if _is_number(ceiling) and _is_number(next_max):
                if spent + next_max > ceiling:
                    _fail(findings, "ORC-04", sid, "attempt %d starts with %.2f spent and %.2f remaining, which cannot cover the next call at its maximum of %.2f — the run should have stopped before this attempt" % (index, spent, ceiling - spent, next_max))
            spent += cost
            # The spend after the attempt must still fit the ceiling.
            if _is_number(ceiling) and spent > ceiling:
                _fail(findings, "ORC-04", sid, "spend reached %.2f after attempt %d, past the ceiling of %.2f" % (spent, index, ceiling))
        # ORC-05: a sprint marked passed must have at least one passing attempt.
        status = " ".join(str(sprint.get("status") or "").split()).lower()
        if not status:
            _fail(findings, "ORC-01", sid, "sprint has no status — record passed or blocked")
        if status in PASSED_STATUSES and not any(
            isinstance(a, dict) and a.get("verdict") == "pass" for a in attempts
        ):
            _fail(findings, "ORC-05", sid, "sprint status is %r but no attempt has verdict 'pass' — a sprint with only failed attempts cannot pass" % sprint.get("status"))
        # ORC-03: three failures end in a blocked handoff. With issue
        # labels the count is per issue, the same way ORC-02 counts.
        if has_issues:
            failed_by_issue = {}
            for a in attempts:
                if isinstance(a, dict) and a.get("verdict") == "fail":
                    failed_by_issue[_issue_key(a)] = failed_by_issue.get(_issue_key(a), 0) + 1
            failed_attempts = max(failed_by_issue.values(), default=0)
        # With issue labels the sprint total counts too: the last allowed attempt without a pass ends the sprint.
        last = attempts[-1]
        out_of_attempts = has_issues and len(attempts) >= MAX_SPRINT_ATTEMPTS and not (
            isinstance(last, dict) and last.get("verdict") == "pass")
        if failed_attempts >= MAX_ATTEMPTS or out_of_attempts:
            why = "three failed attempts" if failed_attempts >= MAX_ATTEMPTS else "%d attempts without a pass" % len(attempts)
            if status != "blocked":
                _fail(findings, "ORC-03", sid, "%s but status is %r, not blocked — the sprint must stop with a blocked handoff to a human" % (why, sprint.get("status")))
            handoff = sprint.get("handoff")
            if not isinstance(handoff, dict):
                _fail(findings, "ORC-03", sid, "%s but no handoff record — write the evaluator's objections, the attempts spent, the last failing evidence, and the decision the human has to make" % why)
            else:
                for field in ("objections", "last_failing_evidence", "decision"):
                    if not handoff.get(field):
                        _fail(findings, "ORC-03", sid, "blocked handoff is missing %s" % field)
                if handoff.get("attempts_spent") != len(attempts):
                    _fail(findings, "ORC-05", sid, "blocked handoff says %s attempts spent but %d attempts are recorded" % (handoff.get("attempts_spent"), len(attempts)))
    return findings


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Validate a three-agent handoff record: attempt cap, blocked handoff, spending ceiling.")
    parser.add_argument("record", help="path to the run record JSON file")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.record):
        print("not a file: %s" % args.record, file=sys.stderr)
        return 2
    try:
        with open(args.record, "r", encoding="utf-8") as f:
            record = json.load(f)
    except (ValueError, OSError) as err:
        print("cannot read run record %s: %s" % (args.record, err), file=sys.stderr)
        return 2

    findings = validate(record)
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    if args.json:
        print(json.dumps({"record": args.record, "failed": failed, "findings": findings}, indent=2))
        return 1 if failed else 0
    if not findings:
        print("harness orchestration — %s: all checks passed" % args.record)
        return 0
    for f in findings:
        where = "sprint %s: " % f["sprint"] if f["sprint"] else ""
        print("FAIL  %s  %s%s" % (f["id"], where, f["message"]))
    print("\n%d failed check(s)." % failed)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
