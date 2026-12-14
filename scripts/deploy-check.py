#!/usr/bin/env python3
"""Validate a deployment release record the way safe-deployment says to.

This is the executable half of the safe-deployment skill: the skill says
every production deploy writes a release record before it starts, naming
the rollback plan, the pre-registered canary thresholds, the migration
safety attestation and the flag inventory. This script checks that the
record is complete and internally consistent, and fails the build when
it is not.

Usage:
    python3 deploy-check.py /path/to/release.json
    python3 deploy-check.py /path/to/release.json --strict
    python3 deploy-check.py --self-test
        # checks the skill's own example release record.

Input format (one JSON object):
    {"version": "1.4.2",
     "rollback_plan": {"mechanism": "kubectl rollout undo",
                       "target_revision": "42"},
     "canary": {"steps": [1, 5, 25, 50, 100],
                "promote_error_rate": 0.002,
                "rollback_error_rate": 0.005,
                "min_requests_per_step": 30000,
                "thresholds_registered_at": "2026-12-04T10:00:00Z",
                "deploy_started_at": "2026-12-04T10:05:00Z"},
     "migration": {"has_migration": true, "destructive": false,
                   "backward_compatible": true,
                   "same_release_as_dependent_code": false,
                   "old_code_retired": false},
     "flags": [{"key": "new-checkout", "type": "temporary",
                "owner": "Raouf", "expires": "2027-01-31",
                "kill_switch": true}],
     "freeze": {"in_freeze": false, "exception": null}}

The checks, DEP-01 to DEP-07:
- DEP-01: the record is readable JSON, an object, not empty, with a
  version that names something (not a placeholder, true or a list).
- DEP-02: a rollback plan names a mechanism and a target revision, and
  the target is not the version being deployed.
- DEP-03: canary thresholds are pre-registered: promote and rollback
  error rates (a rollback rate of 1 can never fire and fails), a
  minimum sample per step, steps that rise, and a registration time
  that is not after the deploy started. Warnings: a schedule with no
  step below 100 percent, and a minimum sample too small to show one
  failed request at the rollback rate.
- DEP-04: the migration attestation is present and consistent: every
  statement is a JSON boolean, has_migration false does not sit beside
  destructive true, no destructive migration in the same release as dependent code, and no
  destructive migration while old code that reads the dropped shape
  is still running.
- DEP-05: the flag inventory is present, every flag has a key listed
  once, a named owner and a type of temporary or permanent, and every
  temporary flag (and every flag with no type) has an ISO expiry date
  that is not before the deploy day.
- DEP-06: the freeze statement says true or false, and a deploy inside
  a freeze has a recorded exception with a named approver.
- DEP-07: the summary of what was checked, so the JSON output carries it.

Exit code 0 means no failing check; 1 means at least one check failed,
which includes a record that cannot be read (DEP-01). With --strict,
warnings also fail. Exit code 2 means the path does not exist, a
directory does not hold exactly one .json file, or the --waivers file
cannot be read. Standard library only.

A record that is empty, or that is missing a required section, fails
instead of passing silently: no evidence cannot satisfy a release gate.
A waiver (--waivers) cannot change that: a record that cannot be read,
is not a JSON object or is empty fails DEP-01 whatever the waivers file
says, because no check ran that a waiver could cover. A waiver entry
whose id or file is missing, blank or not text is skipped with a
warning on stderr; it never matches every finding. So is one whose
reason or owner is missing, not text, or only spaces and invisible
characters: each waiver needs a reason, an owner and an expiry date.
The number of fields checked is printed beside every verdict, so a
reader can see what the verdict rests on.

What this script does NOT do: it does not prove the thresholds are the
right numbers, the rollback will work, the migration is truly safe, or
the flags are the right ones. It only checks that the record says what
the skill requires it to say. A passing run means only that the
implemented checks passed. The worked checks in safe-deployment/SKILL.md
are what catch a record that passes and is still wrong.
"""

import argparse
import json
import os
import posixpath
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from fractions import Fraction

CHECKS = {
    "DEP-01": ("FAIL", "record unreadable, empty, or missing a version"),
    "DEP-02": ("FAIL", "rollback plan missing or incomplete"),
    "DEP-03": ("FAIL", "canary thresholds missing or registered too late"),
    "DEP-04": ("FAIL", "migration attestation missing or unsafe"),
    "DEP-05": ("FAIL", "flag inventory missing, or a flag without an owner or expiry"),
    "DEP-06": ("FAIL", "deploy inside a freeze with no recorded exception"),
    "DEP-07": ("PASS", "release record summary"),
}

# Fields the record must carry for the verdict to mean anything.
REQUIRED_SECTIONS = ("version", "rollback_plan", "canary", "migration", "flags", "freeze")


def parse_time(value):
    """Parse an ISO 8601 timestamp, normalising naive datetimes to UTC."""
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


_PLACEHOLDERS = {"tbd", "todo", "n/a", "na", "none", "null", "unknown", "?", "-"}


def _visible(text):
    """text without invisible format characters (zero-width space,
    zero-width joiner, byte order mark and the like) and without
    surrounding whitespace: what a reader actually sees."""
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf").strip()


# An unexpanded template or shell variable: '{{ ds }}', '${RUN_ID}',
# '$RELEASE_VERSION'. The tool that wrote the file never filled it in.
_TEMPLATE_RE = re.compile(r"\{\{.*\}\}|\$\{[^}]*\}|^\$[A-Za-z_][A-Za-z0-9_]*$")


def _names_text(value):
    """True for text that shows something and is not a placeholder or an
    unexpanded template."""
    if not isinstance(value, str):
        return False
    seen = _visible(value)
    return seen.lower() not in _PLACEHOLDERS | {""} and not _TEMPLATE_RE.search(seen)


def _named(value):
    """True when value names something: a non-blank string that is not a
    placeholder, or a non-boolean integer such as a revision number."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return _names_text(value)


def _named_text(value):
    """True for a non-blank string that is not a placeholder."""
    return _names_text(value)


def _names_a_version(value):
    """True for a version a person could roll back to: named text, or a
    plain number such as a build number. true, a list and "TBD" are not."""
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return value == value and value not in (float("inf"), float("-inf"))
    return _named_text(value)


def unique_keys(pairs):
    """object_pairs_hook for json: refuse the same key twice in one object.

    A JSON reader keeps the last of two equal keys without a word, so a
    file could state a failing value first and a passing value second
    and be judged on the second alone.
    """
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key {key!r} in one JSON object: the file states it twice, keep one")
        obj[key] = value
    return obj


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value


def _is_positive_whole(value):
    """True for a whole number above zero: an integer, or a float JSON
    wrote for one (3e4, 30000.0). Booleans, NaN, Infinity and fractions
    are not."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value > 0 and (isinstance(value, int) or value.is_integer())


def read_record(path):
    """Read the release record. Returns (obj, problems).

    obj is the parsed JSON object or None. problems is a list of
    (line_no, message); line_no is 0 because a JSON file has no
    per-field line the script can point at reliably.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as exc:
        return None, [(0, f"cannot read file: {exc}")]
    except UnicodeDecodeError as exc:
        return None, [(0, f"record is not UTF-8 text (save it as UTF-8): {exc}")]
    if not text.strip():
        return None, [(0, "record is empty")]
    try:
        obj = json.loads(text, object_pairs_hook=unique_keys)
    except ValueError as exc:  # json.JSONDecodeError, or a duplicate key
        return None, [(0, f"not valid JSON: {exc}")]
    except RecursionError:
        return None, [(0, "not valid JSON: nested too deeply to read")]
    if not isinstance(obj, dict):
        return None, [(0, "record is not a JSON object")]
    return obj, []


def evaluate(obj, filename):
    """Run the checks over a parsed record.

    Returns (findings, summary). summary always carries n_checked, the
    number of required fields the run looked at, so a caller can see
    what the verdict rests on.
    """
    findings = []
    checked = 0

    def fail(check_id, message, evidence, remediation):
        findings.append({
            "id": check_id,
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": message,
            "evidence": evidence,
            "remediation": remediation,
        })

    def warn(check_id, message, evidence, remediation):
        findings.append({
            "id": check_id,
            "severity": "WARN",
            "file": filename,
            "line": 0,
            "message": message,
            "evidence": evidence,
            "remediation": remediation,
        })

    # DEP-01: the record exists, is an object, and names a version.
    checked += 1
    if not obj:
        fail("DEP-01", "release record is empty",
             "no fields present",
             "Write the release record before the deploy starts: version, "
             "rollback plan, canary thresholds, migration attestation, "
             "flag inventory, freeze statement.")
        return findings, {"n_checked": checked, "n_sections": 0}
    if not obj.get("version"):
        fail("DEP-01", "release record has no version",
             f"fields present: {sorted(obj.keys())}",
             "Name the version being deployed, for example the image tag "
             "or the git commit, so the rollback target is unambiguous.")
    elif not _names_a_version(obj.get("version")):
        fail("DEP-01", "release record version does not name a version",
             f"version: {obj.get('version')!r}",
             "Write the version as text or a build number, for example the "
             "image tag or the git commit. A placeholder, true or a list "
             "names nothing to deploy or roll back from.")
    for section in REQUIRED_SECTIONS[1:]:
        checked += 1
        if section not in obj:
            fail("DEP-01", f"release record has no '{section}' section",
                 f"fields present: {sorted(obj.keys())}",
                 f"Add the '{section}' section to the record before the "
                 "deploy starts. A missing section is not a passing check.")

    # DEP-02: the rollback plan names a mechanism and a target.
    plan = obj.get("rollback_plan")
    if isinstance(plan, dict):
        checked += 1
        if not _named(plan.get("mechanism")):
            fail("DEP-02", "rollback plan names no mechanism",
                 f"rollback_plan: {plan}",
                 "Name the mechanism, for example kubectl rollout undo, "
                 "a router flip back to blue, or a flag flip to the old value.")
        checked += 1
        if not _named(plan.get("target_revision")):
            fail("DEP-02", "rollback plan names no target revision",
                 f"rollback_plan: {plan}",
                 "Name the revision to roll back to, for example the "
                 "previous ReplicaSet revision, so the rollback is one "
                 "command, not a decision made during the incident.")
        elif _names_a_version(obj.get("version")) and \
                str(plan.get("target_revision")).strip() == str(obj.get("version")).strip():
            fail("DEP-02", "rollback target is the version being deployed",
                 f"version {obj.get('version')!r}, target_revision {plan.get('target_revision')!r}",
                 "Name the revision that was serving before this deploy. "
                 "Rolling back to the version being deployed changes nothing.")
    elif "rollback_plan" in obj:
        checked += 1
        fail("DEP-02", "rollback_plan must be an object with mechanism and target_revision",
             f"rollback_plan: {plan!r}",
             "Record rollback_plan as a JSON object naming both mechanism and target_revision.")

    # DEP-03: canary thresholds are pre-registered, before the deploy.
    canary = obj.get("canary")
    if isinstance(canary, dict):
        for field in ("promote_error_rate", "rollback_error_rate",
                      "min_requests_per_step", "steps"):
            checked += 1
            if field not in canary:
                fail("DEP-03", f"canary thresholds have no '{field}'",
                     f"canary fields present: {sorted(canary.keys())}",
                     "Pre-register the promotion threshold, the rollback "
                     "threshold, the minimum sample per step and the step "
                     "schedule before the deploy starts.")
        for field in ("promote_error_rate", "rollback_error_rate"):
            if field in canary and not (_is_number(canary[field]) and 0 <= canary[field] <= 1):
                fail("DEP-03", f"canary '{field}' is not a fraction from 0 to 1",
                     f"{field}: {canary[field]!r}",
                     "Record the error-rate threshold as a number from 0 to 1.")
        if (_is_number(canary.get("promote_error_rate")) and _is_number(canary.get("rollback_error_rate"))
                and canary["promote_error_rate"] > canary["rollback_error_rate"]):
            fail("DEP-03", "canary promotion threshold is above the rollback threshold",
                 f"promote_error_rate {canary['promote_error_rate']}, rollback_error_rate {canary['rollback_error_rate']}",
                 "A step cannot be both promotable and due for rollback: set promote_error_rate at or below rollback_error_rate.")
        rollback_rate = canary.get("rollback_error_rate")
        if _is_number(rollback_rate) and rollback_rate >= 1:
            fail("DEP-03", "canary rollback threshold is 1 (every request failing), so the canary can never roll back",
                 f"rollback_error_rate: {rollback_rate!r}",
                 "Record the rollback threshold as the error rate that stops "
                 "the rollout, a fraction below 1 (0.005 is half a percent).")
        if "min_requests_per_step" in canary and not _is_positive_whole(canary["min_requests_per_step"]):
            fail("DEP-03", "canary 'min_requests_per_step' is not a positive whole number",
                 f"min_requests_per_step: {canary['min_requests_per_step']!r}",
                 "Record the minimum sample per step as a whole number above zero (30000, or 3e4).")
        if "steps" in canary and not (
                isinstance(canary["steps"], list) and canary["steps"]
                and all(_is_number(x) and 0 < x <= 100 for x in canary["steps"])):
            fail("DEP-03", "canary 'steps' is not a non-empty list of percentages",
                 f"steps: {canary['steps']!r}",
                 "Record the step schedule as a list of percentages, for example [5, 25, 50, 100].")
        steps_ok = (isinstance(canary.get("steps"), list) and canary["steps"]
                    and all(_is_number(x) and 0 < x <= 100 for x in canary["steps"]))
        if steps_ok and any(b <= a for a, b in zip(canary["steps"], canary["steps"][1:])):
            fail("DEP-03", "canary steps do not rise from one step to the next",
                 f"steps: {canary['steps']!r}",
                 "Order the schedule from the smallest share of traffic to the "
                 "largest, each step once, for example [5, 25, 50, 100].")
        elif steps_ok and canary["steps"][0] >= 100:
            warn("DEP-03", "canary schedule has no step below 100 percent, so every user gets the change at once",
                 f"steps: {canary['steps']!r}",
                 "Add a step that exposes a small share of traffic first, or "
                 "record why this release goes out all at once.")
        if (_is_positive_whole(canary.get("min_requests_per_step")) and _is_number(rollback_rate)
                and 0 < rollback_rate < 1
                # Exact arithmetic: a whole number too large for a float must not crash the check.
                and Fraction(canary["min_requests_per_step"]) * Fraction(rollback_rate) < 1):
            warn("DEP-03", "canary 'min_requests_per_step' is too small to show the rollback threshold",
                 f"min_requests_per_step {canary['min_requests_per_step']!r} at rollback_error_rate {rollback_rate!r}: "
                 "fewer than one failed request is expected at the threshold",
                 "Raise the minimum sample so a step at the rollback threshold "
                 "would show failed requests (see references/canary-math.md "
                 "for the sample-size arithmetic).")
        registered = parse_time(canary.get("thresholds_registered_at"))
        started = parse_time(canary.get("deploy_started_at"))
        if "deploy_started_at" in canary and started is None:
            fail("DEP-03", "deploy_started_at is not an ISO 8601 timestamp",
                 f"deploy_started_at: {canary.get('deploy_started_at')!r}",
                 "Record the time the deploy started as an ISO 8601 timestamp, so it can be compared with the registration time.")
        elif "deploy_started_at" not in canary:
            warn("DEP-03", "deploy_started_at is missing, so the registration time cannot be compared with the deploy start",
                 "canary has no deploy_started_at",
                 "Record the time the deploy started.")
        checked += 1
        if registered is None:
            fail("DEP-03", "canary thresholds have no registration time",
                 "thresholds_registered_at is missing or not an ISO 8601 timestamp",
                 "Record when the thresholds were registered, so a later "
                 "reader can tell they were chosen before the metrics moved.")
        elif started is not None and registered > started:
            fail("DEP-03", "canary thresholds were registered after the deploy started",
                 f"registered at {canary.get('thresholds_registered_at')}, "
                 f"deploy started at {canary.get('deploy_started_at')}",
                 "Choose the thresholds before the deploy starts and record "
                 "them then. A threshold written after the metrics moved is "
                 "a rationalisation, not a decision.")
        checked += 1
        steps = canary.get("steps")
        if isinstance(steps, list) and steps and steps[-1] != 100:
            warn("DEP-03", "canary step schedule does not end at 100 percent",
                 f"steps: {steps}",
                 "End the schedule at 100 percent, or record that the last "
                 "step is a manual promotion, so the rollout has a defined end.")
    elif "canary" in obj:
        checked += 1
        fail("DEP-03", "canary section must be an object",
             f"canary: {canary!r}",
             "Record canary thresholds as a JSON object.")

    # DEP-04: the migration attestation is present and consistent.
    migration = obj.get("migration")
    if isinstance(migration, dict):
        checked += 1
        if "has_migration" not in migration:
            fail("DEP-04", "migration attestation does not say whether there is a migration",
                 f"migration fields present: {sorted(migration.keys())}",
                 "State has_migration explicitly, true or false, so a "
                 "missing migration section cannot pass as no migration.")
        elif not isinstance(migration.get("has_migration"), bool):
            fail("DEP-04", "has_migration is not true or false",
                 f"has_migration: {migration.get('has_migration')!r}",
                 "State has_migration as a JSON boolean.")
        not_boolean = [field for field in ("destructive", "backward_compatible",
                                           "same_release_as_dependent_code", "old_code_retired")
                       if field in migration and not isinstance(migration[field], bool)]
        for field in not_boolean:
            fail("DEP-04", f"migration '{field}' is not true or false",
                 f"{field}: {migration[field]!r}",
                 f"State {field} as a JSON boolean (true or false, no quotes). "
                 "Text such as \"no\" reads as true to most programs.")
        if not_boolean or not isinstance(migration.get("has_migration"), bool):
            pass
        elif not migration["has_migration"] and migration.get("destructive"):
            fail("DEP-04", "migration statements contradict each other: has_migration is false but destructive is true",
                 f"migration: {migration}",
                 "Set has_migration to true and fill in the attestation, or "
                 "remove destructive if this release changes no schema.")
        elif migration.get("has_migration"):
            checked += 1
            if migration.get("destructive") and migration.get("same_release_as_dependent_code"):
                fail("DEP-04", "destructive migration ships in the same release as dependent code",
                     f"migration: {migration}",
                     "Split the release: the expand ships first, the code "
                     "ships second, and the contract ships third. A "
                     "destructive change in the same release breaks every "
                     "old instance still serving.")
            checked += 1
            if migration.get("destructive") and not migration.get("old_code_retired"):
                fail("DEP-04", "destructive migration runs while old code that reads the dropped shape is still running",
                     f"migration: {migration}",
                     "Retire the old code first, confirm no instance reads "
                     "the dropped column or table, and only then run the "
                     "contract step.")
            checked += 1
            if migration.get("backward_compatible") is not True and not (
                    migration.get("destructive") and migration.get("old_code_retired")):
                fail("DEP-04", "migration is not backward compatible and is not a contract step after the old code retired",
                     f"migration: {migration}",
                     "Make the migration backward compatible so old and new "
                     "code can run side by side, or record it as a contract "
                     "step with old_code_retired true.")
    elif "migration" in obj:
        checked += 1
        fail("DEP-04", "migration section must be an object",
             f"migration: {migration!r}",
             "Record migration attestation as a JSON object with has_migration.")

    # DEP-05: the flag inventory is present and every flag has an owner.
    flags = obj.get("flags")
    if isinstance(flags, list):
        checked += 1
        seen_keys = set()
        deploy_day = None
        deploy_day_text = "today"
        if isinstance(canary, dict) and parse_time(canary.get("deploy_started_at")) is not None:
            deploy_day = parse_time(canary.get("deploy_started_at")).astimezone(timezone.utc).date()
            deploy_day_text = f"the deploy start ({canary.get('deploy_started_at')})"
        if deploy_day is None:
            deploy_day = datetime.now(timezone.utc).date()
        for flag in flags:
            if not isinstance(flag, dict):
                fail("DEP-05", "flag inventory entry is not an object",
                     f"entry: {flag!r}",
                     "Give every flag a key, a type, an owner, and an expiry "
                     "date when it is temporary.")
                continue
            checked += 1
            key = flag.get("key", "(no key)")
            if not (_named_text(flag.get("key")) or _named(flag.get("key"))):
                fail("DEP-05", "flag has no key",
                     f"flag: {flag}",
                     "Give every flag the key it has in the flag platform, so "
                     "the inventory can be compared with the platform.")
            elif _visible(str(flag["key"])) in seen_keys:
                fail("DEP-05", f"flag {key!r} is listed more than once",
                     f"flag: {flag}",
                     "List each flag once, with one type and one owner.")
            else:
                seen_keys.add(_visible(str(flag["key"])))
            if not _named(flag.get("owner")):
                fail("DEP-05", f"flag {key!r} has no owner",
                     f"flag: {flag}",
                     "Give every flag an owner at creation, so someone is "
                     "accountable for deciding when it has served its purpose.")
            if not flag.get("type"):
                warn("DEP-05", f"flag {key!r} has no type recorded",
                     f"flag: {flag}",
                     "Mark the flag temporary or permanent. A flag with no "
                     "type is treated as temporary and gets an expiry date.")
            elif flag.get("type") not in ("temporary", "permanent"):
                fail("DEP-05", f"flag {key!r} has a type that is not temporary or permanent",
                     f"type: {flag.get('type')!r}",
                     "Write the type as \"temporary\" or \"permanent\". Any other "
                     "word skips the expiry rule for temporary flags.")
            if flag.get("type") != "permanent" and (
                    flag.get("type") == "temporary" or not flag.get("type")):
                kind = "temporary flag" if flag.get("type") == "temporary" else "flag with no type"
                expiry = parse_time(flag.get("expires"))
                if not flag.get("expires") or isinstance(flag.get("expires"), bool):
                    fail("DEP-05", f"{kind} {key!r} has no expiry date",
                         f"flag: {flag}",
                         "Give every temporary flag an expiry or review date at "
                         "creation, and a removal ticket in the same backlog as "
                         "the story that created it.")
                elif expiry is None:
                    fail("DEP-05", f"{kind} {key!r} has an expiry that is not an ISO date",
                         f"expires: {flag.get('expires')!r}",
                         "Write the expiry as an ISO date in quotes, for example "
                         "\"2027-01-31\", so it can be compared with the deploy date.")
                elif expiry.astimezone(timezone.utc).date() < deploy_day:
                    fail("DEP-05", f"{kind} {key!r} expired before {deploy_day_text}",
                         f"expires: {flag.get('expires')!r}",
                         "Remove the flag, or review it and record a new expiry "
                         "date. A flag past its expiry is the stale flag the "
                         "skill warns about.")
    elif "flags" in obj:
        checked += 1
        fail("DEP-05", "flags section must be a list",
             f"flags: {flags!r}",
             "Record flags as a JSON list of flag objects.")

    # DEP-06: a deploy inside a freeze needs a recorded exception.
    freeze = obj.get("freeze")
    if isinstance(freeze, dict):
        checked += 1
        if not isinstance(freeze.get("in_freeze"), bool):
            fail("DEP-06", "freeze statement does not say whether the deploy is inside a freeze: in_freeze is not true or false",
                 f"freeze: {freeze}",
                 "State in_freeze as a JSON boolean, true or false. A missing "
                 "or null value cannot pass as 'not in a freeze'.")
        elif freeze.get("in_freeze"):
            exception = freeze.get("exception")
            if not isinstance(exception, dict) or not _named_text(exception.get("approver")):
                fail("DEP-06", "deploy inside a freeze has no recorded exception with an approver",
                     f"freeze: {freeze}",
                     "Record the exception, the approver, the rollback plan "
                     "and the watcher, or wait until the freeze lifts.")
    elif "freeze" in obj:
        fail("DEP-06", "freeze statement is not an object",
             f"freeze: {freeze!r}",
             "Record the freeze statement as an object with in_freeze and, "
             "when true, an exception with an approver.")

    # DEP-07: the summary, so the JSON output carries what was checked.
    n_sections = sum(1 for s in REQUIRED_SECTIONS if s in obj)
    summary = {"n_checked": checked, "n_sections": n_sections}
    findings.append({
        "id": "DEP-07",
        "severity": "PASS",
        "file": filename,
        "line": 0,
        "message": f"checked {checked} required fields across {n_sections} of "
                   f"{len(REQUIRED_SECTIONS)} sections",
        "evidence": f"version: {obj.get('version')}",
        "remediation": "No action. Compare against the previous release record "
                       "before claiming the release process improved.",
    })
    return findings, summary


def load_waivers(path):
    """Load a waiver file. Returns a list of waiver dicts.

    Format: {"waivers": [{"id", "file", "reason", "owner", "expires"}]},
    with an optional "finding" (text from the message of the one finding
    the waiver covers).
    A waiver without a parseable expiry date is invalid and skipped with
    a warning on stderr — an exception with no expiry is not an exception.
    A waiver whose id or file is missing, not a string or blank is
    skipped the same way: an empty file string is part of every path,
    so it would waive every finding with that id. So is a waiver whose
    reason or owner is missing, not text, or only spaces and invisible
    characters: a waiver nobody owns or explains is not a review.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"cannot read waivers file {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)
    if not isinstance(data, dict) or not isinstance(data.get("waivers", []), list):
        print(f"waivers file {path} must be a JSON object with a 'waivers' list", file=sys.stderr)
        raise SystemExit(2)
    waivers = []
    for w in data.get("waivers", []):
        if not isinstance(w, dict):
            print(f"warning: skipping waiver that is not an object: {w!r}", file=sys.stderr)
            continue
        try:
            w["expires_date"] = date.fromisoformat(w["expires"])
        except (KeyError, ValueError, TypeError):
            print(
                f"warning: skipping waiver without a valid expiry date: {w}",
                file=sys.stderr,
            )
            continue
        if not all(isinstance(w.get(key), str) and w[key].strip() for key in ("id", "file")):
            print(f"warning: skipping waiver without id and file (both must be non-empty text): {w}",
                  file=sys.stderr)
            continue
        if not all(isinstance(w.get(key), str) and _visible(w[key]) for key in ("reason", "owner")):
            print(f"warning: skipping waiver without a reason and an owner (both must be non-empty text): {w}",
                  file=sys.stderr)
            continue
        waivers.append(w)
    return waivers


def apply_waivers(findings, waivers):
    """Mark findings covered by a live waiver as WAIVED.

    A finding is waived when its check id matches and the waiver's file
    is the finding's file path or its tail from a folder boundary, and today is on or before
    the expiry date. A waiver may name its finding with "finding", text
    that must appear in the finding's message. A waiver without it that
    matches more than one finding of its id in the file waives none of
    them (a waiver for one finding must not hide another) and says so on
    stderr. An expired waiver leaves the finding active, with a note that
    it expired.
    """
    today = date.today()

    def same_file(waiver_file, found_file):
        """The waiver's path is the finding's path, or its tail from a folder boundary (so release.json
        does not cover my-release.json). Backslashes, a leading ./ and doubled slashes are read as /."""
        want = posixpath.normpath(waiver_file.strip().replace("\\", "/"))
        have = posixpath.normpath(str(found_file).replace("\\", "/"))
        return have == want or have.endswith("/" + want)

    def covers(w, f):
        if f["id"] != w["id"] or not same_file(w["file"], f["file"]):
            return False
        named = w.get("finding")
        return not (isinstance(named, str) and named.strip()) or named.strip() in f["message"]

    ambiguous = set()
    for i, w in enumerate(waivers):
        named = w.get("finding")
        if isinstance(named, str) and named.strip():
            continue
        hits = [f for f in findings if covers(w, f)]
        if len(hits) > 1:
            ambiguous.add(i)
            print(f"warning: waiver for {w['id']} on {w['file']} matches {len(hits)} findings and waives none; "
                  "add \"finding\" with text from the one finding it covers: "
                  + "; ".join(f["message"] for f in hits), file=sys.stderr)
    waived = 0
    for f in findings:
        for i, w in enumerate(waivers):
            if i in ambiguous or not covers(w, f):
                continue
            if today <= w["expires_date"]:
                f["severity"] = "WAIVED"
                f["message"] = f"{f['message']} (waived by {w.get('owner', 'unknown')} until {w['expires']}: {w.get('reason', '')})"
                waived += 1
            else:
                f["message"] = f"{f['message']} (waiver expired {w['expires']})"
            break
    return waived


def self_test():
    """Check the skill's own example release record.

    The skill's example record is a complete release: a rollback plan
    with a mechanism and a target revision, canary thresholds registered
    5 minutes before the deploy started, a non-destructive backward
    compatible migration, one temporary flag with an owner and an expiry,
    and no freeze. It must pass every check. A second record, identical
    except that the thresholds were registered after the deploy started,
    must fail DEP-03. Returns (findings, failed, warned).
    """
    findings = []

    good = {
        "version": "1.4.2",
        "rollback_plan": {"mechanism": "kubectl rollout undo", "target_revision": "42"},
        "canary": {"steps": [1, 5, 25, 50, 100],
                   "promote_error_rate": 0.002,
                   "rollback_error_rate": 0.005,
                   "min_requests_per_step": 30000,
                   "thresholds_registered_at": "2026-12-04T10:00:00Z",
                   "deploy_started_at": "2026-12-04T10:05:00Z"},
        "migration": {"has_migration": True, "destructive": False,
                      "backward_compatible": True,
                      "same_release_as_dependent_code": False,
                      "old_code_retired": False},
        "flags": [{"key": "new-checkout", "type": "temporary",
                   "owner": "Raouf", "expires": "2027-01-31",
                   "kill_switch": True}],
        "freeze": {"in_freeze": False, "exception": None},
    }
    found, summary = evaluate(good, "self-test")
    failed = sum(1 for f in found if f["severity"] == "FAIL")
    if failed == 0 and summary["n_checked"] >= 10:
        findings.append({
            "id": "DEP-S1",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": f"the skill's example record passes every check ({summary['n_checked']} fields checked)",
            "evidence": "version 1.4.2, thresholds registered 5 minutes before the deploy started",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "DEP-S1",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": f"the skill's example record should pass, but {failed} checks failed",
            "evidence": "",
            "remediation": "Fix the checks in this script, or fix the example record in the skill.",
        })

    late = json.loads(json.dumps(good))
    late["canary"]["thresholds_registered_at"] = "2026-12-04T10:06:00Z"
    found, _ = evaluate(late, "self-test")
    if any(f["id"] == "DEP-03" and f["severity"] == "FAIL" for f in found):
        findings.append({
            "id": "DEP-S2",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "thresholds registered after the deploy started fail DEP-03",
            "evidence": "registered 10:06, deploy started 10:05",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "DEP-S2",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": "thresholds registered after the deploy started did not fail DEP-03",
            "evidence": "",
            "remediation": "Fix the DEP-03 time comparison in this script.",
        })

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


def print_text(findings, summary, scanned, unreadable):
    order = {"FAIL": 0, "WARN": 1, "WAIVED": 2, "PASS": 3}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"], x["line"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    if summary is not None:
        print(f"\nChecked {summary['n_checked']} required fields across "
              f"{summary['n_sections']} of {len(REQUIRED_SECTIONS)} sections.")
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    waived = sum(1 for f in findings if f["severity"] == "WAIVED")
    print(f"\nScanned {scanned} files ({unreadable} could not be read).")
    print(f"{failed} failed, {warned} warnings, {waived} waived.")
    print("Still needs a human: whether the thresholds are the right numbers,")
    print("whether the rollback will work, whether the migration is truly safe,")
    print("and whether the flags are the right ones — see safe-deployment/SKILL.md.")
    print("A passing run means only that the implemented checks passed. It is not")
    print("proof the release is safe.")


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Validate a deployment release record against the safe-deployment skill."
    )
    parser.add_argument("path", nargs="?", default=".", help="release record JSON file, or a directory containing one .json file (default: current directory)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--waivers", default=None, help="waiver file in the shared format (see scripts/waivers.example.json)")
    parser.add_argument("--self-test", action="store_true", help="check the skill's own example release record")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, None, 0, 0)
        return 1 if failed or (args.strict and warned) else 0

    path = os.path.abspath(args.path)
    if os.path.isdir(path):
        candidates = sorted(f for f in os.listdir(path) if f.endswith(".json"))
        if len(candidates) != 1:
            print(f"expected exactly one .json file in {path}, found {len(candidates)}", file=sys.stderr)
            return 2
        record_path = os.path.join(path, candidates[0])
    else:
        record_path = path
    if not os.path.exists(record_path):
        print(f"no such file: {record_path}", file=sys.stderr)
        return 2

    filename = os.path.basename(record_path)
    obj, read_problems = read_record(record_path)
    # Findings no waiver covers: the record could not be read, is not an object or is empty.
    unwaivable = [
        {
            "id": "DEP-01",
            "severity": "FAIL",
            "file": filename,
            "line": line_no,
            "message": msg,
            "evidence": "",
            "remediation": "Fix the release record file so it is a readable JSON object.",
        }
        for line_no, msg in read_problems
    ]
    scanned = 1
    unreadable = sum(1 for _, msg in read_problems if msg.startswith("cannot read file"))

    findings = []
    if obj is not None:
        findings, summary = evaluate(obj, filename)
        if not obj:
            unwaivable, findings = unwaivable + findings, []
    else:
        summary = {"n_checked": 0, "n_sections": 0}

    waived = 0
    if args.waivers:
        waivers = load_waivers(args.waivers)
        waived = apply_waivers(findings, waivers)
    findings = unwaivable + findings

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")

    if args.json:
        print(json.dumps({
            "root": record_path,
            "scanned_files": scanned,
            "unreadable_files": unreadable,
            "failed": failed,
            "warnings": warned,
            "waived": waived,
            "summary": summary,
            "findings": findings,
        }, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print_text(findings, summary, scanned, unreadable)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
