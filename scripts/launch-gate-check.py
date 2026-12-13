#!/usr/bin/env python3
"""Validate a launch-gate.json record against the launch-security-checklist skill.

This is the executable half of the launch-security-checklist skill. The
skill says a launch is blocked until every item is ticked or explicitly
waived with a written reason, and that items for a surface the product
does not have are skipped, not waived. This script checks the record
that proves it: the required fields, the item list against the skill's
catalogue, waiver expiry, that skipped surfaces are marked inapplicable
instead of waived as risks, the two-tenant denial test, and the
launch-night fields. A finding names a field path. It quotes a value
only where the value is the problem (an item id, a status, an expiry
date, a step's expected or observed text, a key), cut to 60 characters,
and never the text of a reason, a risk or an approver. There is no
--no-evidence flag.

Usage:
    python3 launch-gate-check.py launch-gate.json
    python3 launch-gate-check.py launch-gate.json --json
    python3 launch-gate-check.py launch-gate.json --strict   # warnings also fail

Exit code 0 means the gate passes; 1 means at least one check failed.
With --strict, any warning also fails the run. Exit code 2 means the
file could not be read, is not valid JSON, or is nested too deeply to
read. Standard library only.

A finding names its field path, for example items[2].waiver.expires
or two_tenant_test.steps[3].passed. A JSON syntax error names the
line and column where parsing stopped.

Checks:
    LGC-01  FAIL  required top-level field missing, empty, or the
                  wrong type; product or version holds only a
                  placeholder (Placeholders, below); the items list
                  is empty (no check passes on zero items); a key
                  appears twice in one object (JSON keeps the last
                  one, so the record would show a reader one value
                  and the check another)
    LGC-02  FAIL  surfaces block incomplete, or a surface is not true
                  or false
    LGC-03  FAIL  a catalogue item is missing from the items list, or
                  an item id appears twice
    LGC-04  FAIL  an item's status contradicts its surface: a surface
                  the product has cannot be marked inapplicable, and
                  a surface it does not have cannot be marked passed
                  or waived
    LGC-05  FAIL  a waiver is missing its reason, risk, approver or
                  expiry date, one of the three texts holds only a
                  placeholder, the expiry date has passed, or the
                  waiver runs out before the record's launch date
    LGC-06  FAIL  an inapplicable item has no written reason, or the
                  reason holds only a placeholder
    LGC-07  FAIL  the two-tenant denial test is missing, incomplete,
                  or a step did not pass. A step's expected and
                  observed text must each be a plain result of the
                  outcome the skill fixes for that step (Step
                  results, below): a sentence that only holds the
                  outcome word, a negated or doubtful wording, and
                  any text the check cannot read fail, with a
                  message asking for a plain result
    LGC-08  FAIL  a launch-night field is missing or false when its
                  surface requires it. privacy_policy_live is not
                  required when the privacy-policy item is waived
    LGC-09  WARN  an unknown item id, an unknown top-level field, or
                  an unknown key in surfaces. An unknown item whose
                  status is not passed, waived or inapplicable (for
                  example "failed") also fails LGC-04

Placeholders. A text that holds nothing but one of these, in any
letter case and with any punctuation around it, is read as not
written: tbd, tba, tbc, todo, fixme, n/a, na, none, null, nil,
unknown, xxx, placeholder, or punctuation alone (-, ?, ...). A text
that starts with todo or fixme and a colon is one too ("todo: fill
in"). Any other text passes, so "N. A. Haddad" and "none of the
uploads are scanned yet" are read as written. The check does not
judge whether a reason is a good one.

The item catalogue and the surfaces come from the skill. An item's
surface is the product surface the item only applies to; an item with
no surface is mandatory for every product. The two-tenant test is
required only when the product has user storage.

Step results (LGC-07). The check does not understand sentences. It
reads expected and observed as a plain result or not at all: the text
is lower-cased and split into clauses at , ; : ( ) - / and . and every
word must come from the short list for the step's outcome:
    refused    refused, refusal, denied, denial, forbidden, blocked,
               rejected, rejection, unauthorized (unauthorised); the
               codes 401, 403 and 404; "not found", "access denied",
               "permission denied"; the word error; and, as detail
               beside one of those, "no body returned" and
               "invoice not modified" (also no data, content, file or
               rows returned; record, row, file or data not modified,
               changed, written or updated)
    allowed    allowed, permitted, granted, ok, success, successful,
               succeeded; any 2xx code; the words access and read
    unchanged  unchanged, unmodified, intact, identical, same, match,
               matches, matched; "same as before", "as before",
               "no differences", "no changes", "nothing changed",
               "not changed", "not modified"; the words invoice,
               record, row, file, data and original
and, for every outcome, the filler words http, status, code, response,
request, returned, with, the, a, is and was. "refused (403)",
"404 Not Found", "403 Forbidden - no body returned", "allowed (200 OK)"
and "same as before, nothing changed" are plain results. Any other
word, number or character (a ?, an =, an apostrophe) makes the text
unreadable and the step fails: "refused: false", "not refused",
"expected 403, got the invoice body" and "identical except the amount
field" all fail. Expected and observed need not be the same words, only
plain results of the same outcome ("denied (403)" and "403 denied").
Limits: an honest result written as a longer sentence fails too, with
a message asking for the plain form; and a plain result is taken at
its word, so a record that says "refused" for a request that was
served passes. The check reads the record, it does not run the test.
"""

import argparse
import json
import re
import sys
import unicodedata
from datetime import date

SURFACES = (
    "public_signup",
    "user_sessions",
    "redirects",
    "uploads",
    "storage_buckets",
    "payments",
    "custom_domain",
    "passwords",
)

# Item id -> the surface it only applies to, or None when mandatory.
ITEMS = {
    "confirm-emails": None,
    "leaked-passwords": "passwords",
    "min-password-length": "passwords",
    "captcha-signup": "public_signup",
    "auto-logout": "user_sessions",
    "restrict-redirects": "redirects",
    "signup-spike-alert": "public_signup",
    "lock-storage-buckets": "storage_buckets",
    "two-user-storage-test": "storage_buckets",
    "cap-upload-sizes": "uploads",
    "restrict-api-keys": None,
    "secret-scanning": None,
    "protect-main-branch": None,
    "outdated-package-alerts": None,
    "key-list": None,
    "own-login-per-teammate": None,
    "remove-access-on-leaving": None,
    "lock-registrar": "custom_domain",
    "privacy-policy": None,
    "data-collection-statement": None,
    "payment-fraud-checks": "payments",
    "login-rate-limit": None,
    "dependency-audit": None,
    "least-access": None,
    "encryption-at-rest": None,
    "backup-restore-test": None,
    "security-headers": None,
}

STATUSES = ("passed", "waived", "inapplicable")

# The two-tenant denial test, from the skill: (step id, expected result).
TWO_TENANT_STEPS = (
    ("user_a_read_own", "allowed"),
    ("user_b_read_other_denied", "refused"),
    ("user_b_read_own", "allowed"),
    ("user_b_write_other_denied", "refused"),
    ("invoice_unchanged_after_denied_write", "unchanged"),
)

CHECKS = {
    "LGC-01": ("FAIL", "required top-level field missing or wrong"),
    "LGC-02": ("FAIL", "surfaces block incomplete or not true/false"),
    "LGC-03": ("FAIL", "catalogue item missing or duplicated"),
    "LGC-04": ("FAIL", "item status contradicts its surface"),
    "LGC-05": ("FAIL", "waiver incomplete or expired"),
    "LGC-06": ("FAIL", "inapplicable item without a written reason"),
    "LGC-07": ("FAIL", "two-tenant denial test missing or not passed"),
    "LGC-08": ("FAIL", "launch-night field missing or false"),
    "LGC-09": ("WARN", "unknown item id or top-level field"),
}


# How a two-tenant step's free-text result is read: as a plain result or
# not at all (Step results in the docstring). Per outcome: the words and
# status codes that state it, the phrases that state it ("states"), the
# phrases that only add detail beside a stated outcome ("detail"), and
# extra filler words. A keyword inside a sentence proves nothing
# ("refused: false", "expected 403, got the invoice body"), so any word
# outside these lists fails the step.
_RESULTS = {
    "refused": {
        "words": frozenset("refused refusal denied denial forbidden blocked rejected rejection "
                           "unauthorized unauthorised".split()),
        "codes": re.compile(r"40[134]"),
        "states": re.compile(r"\b(?:not found|(?:access|permission) denied)\b"),
        "detail": re.compile(
            r"\b(?:no (?:body|data|content|file|rows?)(?: was| were)? returned"
            r"|(?:(?:invoice|record|row|file|data) )?(?:was )?not (?:modified|changed|written|updated))\b"),
        "filler": frozenset(("error",)),
        "example": "'refused' or 'refused (403)'",
    },
    "allowed": {
        "words": frozenset("allowed permitted granted ok success successful succeeded".split()),
        "codes": re.compile(r"2\d\d"),
        "states": None,
        "detail": None,
        "filler": frozenset(("access", "read")),
        "example": "'allowed' or 'allowed (200)'",
    },
    "unchanged": {
        "words": frozenset("unchanged unmodified intact identical same match matches matched".split()),
        "codes": re.compile(r"(?!)"),
        "states": re.compile(
            r"\b(?:(?:same )?as before|no (?:differences?|changes?)|nothing (?:was )?(?:changed|modified)"
            r"|not (?:changed|modified))\b"),
        "detail": None,
        "filler": frozenset("invoice record row file data original".split()),
        "example": "'unchanged' or 'same as before'",
    },
}
_FILLER = frozenset("http status code response request returned with the a is was".split())
_PROTOCOL_RE = re.compile(r"\bhttp/\d(?:\.\d)?")
_CLAUSE_SPLIT_RE = re.compile(r"[,;:()\-\u2013\u2014/.]+")
# Anything but letters, digits, spaces and the clause separators: a ?, an =, an apostrophe, a quote.
_NOT_PLAIN_RE = re.compile(r"[^\w\s,;:()\-\u2013\u2014/.]|_")


def _plain_result(text, outcome):
    """True when a free-text step result is a plain statement of outcome.

    Every word of every clause must be in the outcome's lists, and at
    least one must state the outcome. A clause that holds a phrase may
    hold only codes and filler beside it, so "rejection not found" is
    not read as a refusal.
    """
    spec = _RESULTS[outcome]
    low = _PROTOCOL_RE.sub("http", " ".join(text.lower().split()))
    if _NOT_PLAIN_RE.search(low):
        return False
    stated = False
    for clause in _CLAUSE_SPLIT_RE.split(low):
        phrases = 0
        for kind in ("states", "detail"):
            if spec[kind] is not None:
                clause, count = spec[kind].subn(" ", clause)
                phrases += count
                stated = stated or (kind == "states" and count > 0)
        for word in clause.split():
            if word in spec["words"]:
                if phrases:
                    return False
                stated = True
            elif spec["codes"].fullmatch(word):
                stated = True
            elif word not in _FILLER and word not in spec["filler"]:
                return False
    return stated


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


_PLACEHOLDERS = frozenset("tbd tba tbc todo fixme na none null nil unknown xxx placeholder".split())
_PLACEHOLDER_LEAD_RE = re.compile(r"\s*(?:todo|fixme)\s*:", re.IGNORECASE)
MAX_SHOWN = 60


def _is_placeholder(value):
    """True when a text holds nothing but a placeholder word or punctuation (Placeholders in the docstring)."""
    # Fold compatibility forms (fullwidth TBD, a fullwidth colon) to their plain letters first.
    value = unicodedata.normalize("NFKC", value)
    if _PLACEHOLDER_LEAD_RE.match(value):
        return True
    letters = "".join(ch for ch in value.lower() if ch.isalnum())
    return letters == "" or letters in _PLACEHOLDERS


def _cut(text):
    """A key or an id as a finding names it: cut to MAX_SHOWN characters."""
    return text if len(text) <= MAX_SHOWN else text[:MAX_SHOWN] + "..."


def _shown(value):
    """A record value as a finding quotes it: its repr, cut to MAX_SHOWN characters."""
    text = value if isinstance(value, str) else repr(value)
    if len(text) > MAX_SHOWN:
        return repr(text[:MAX_SHOWN]) + " (cut)"
    return repr(text) if isinstance(value, str) else text


def _parse_date(value):
    """An ISO date string as a date, or None when it is not one."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate(data, duplicate_keys=()):
    """Return a list of findings for a parsed launch-gate record.

    duplicate_keys holds every key that appeared twice in one JSON
    object of the file, as load_record collects them.

    A finding is a dict with id, severity, field, message and
    remediation. The checks run in field order, and each check runs
    even when an earlier one failed, so one run reports every problem
    instead of stopping at the first.
    """
    findings = []

    def add(cid, field, message, remediation):
        findings.append({
            "id": cid,
            "severity": CHECKS[cid][0],
            "field": field,
            "message": message,
            "remediation": remediation,
        })

    for key in dict.fromkeys(duplicate_keys):
        add("LGC-01", "$", f"key {_cut(key)} appears twice in one object; JSON keeps only the last one",
            "write each key once in an object, so the record a person reads is the record the check reads")

    if not isinstance(data, dict):
        add("LGC-01", "$", "the record is not a JSON object",
            "write the launch gate as one JSON object with product, version, date, surfaces, items and launch_night")
        return findings

    for key in ("product", "version"):
        if key not in data:
            add("LGC-01", key, f"required field {key} is missing",
                f"record the product {key} in the launch gate")
        elif not _is_text(data[key]):
            add("LGC-01", key, f"required field {key} is empty or not text",
                f"record the product {key} as text in the launch gate")
        elif _is_placeholder(data[key]):
            add("LGC-01", key, f"required field {key} holds only a placeholder",
                f"record the real product {key} in the launch gate")
    if "date" not in data:
        add("LGC-01", "date", "required field date is missing",
            "record the launch date as an ISO date, for example 2026-12-05")
    elif _parse_date(data["date"]) is None:
        add("LGC-01", "date", "date is not an ISO date",
            "record the launch date as an ISO date, for example 2026-12-05")
    launch = _parse_date(data.get("date"))

    surfaces = data.get("surfaces")
    surfaces_ok = isinstance(surfaces, dict)
    if not surfaces_ok:
        add("LGC-01", "surfaces", "required field surfaces is missing or not an object",
            "record every surface in surfaces as true when the product has it and false when it does not")
        surfaces = {}
    else:
        for key in SURFACES:
            if key not in surfaces:
                add("LGC-02", f"surfaces.{key}", f"surface {key} is missing from surfaces",
                    f"record {key} as true when the product has it and false when it does not")
            elif not isinstance(surfaces[key], bool):
                add("LGC-02", f"surfaces.{key}", f"surface {key} is not true or false",
                    f"record {key} as true when the product has it and false when it does not")
        for key in surfaces:
            if key not in SURFACES:
                add("LGC-09", f"surfaces.{_cut(key)}", f"unknown surface {_cut(key)}: no item depends on it",
                    "use the surface names from the skill (" + ", ".join(SURFACES) + "), or drop the key")

    items = data.get("items")
    if not isinstance(items, list):
        add("LGC-01", "items", "required field items is missing or not a list",
            "list every catalogue item in items with its status")
        items = []
    elif not items:
        add("LGC-01", "items", "items is empty — no check passes on zero items",
            "list every catalogue item in items with its status")

    seen = {}
    for i, item in enumerate(items):
        field = f"items[{i}]"
        if not isinstance(item, dict):
            add("LGC-01", field, "an item is not an object",
                "write each item as an object with id and status")
            continue
        item_id = item.get("id")
        if not _is_text(item_id):
            add("LGC-01", f"{field}.id", "an item has no id",
                "give every item the id from the skill's catalogue")
            continue
        if item_id in seen:
            add("LGC-03", f"{field}.id", f"item {_cut(item_id)} appears twice",
                "list each catalogue item once, with one status")
            continue
        seen[item_id] = i
        if item_id not in ITEMS:
            add("LGC-09", f"{field}.id", f"unknown item id {_cut(item_id)}",
                "use an id from the skill's catalogue, or drop the item if the skill does not define it")
            # An unknown id is only a warning, but a status that says the
            # item did not pass (for example "failed") must not pass the gate.
            if item.get("status") not in STATUSES:
                add("LGC-04", f"{field}.status",
                    f"item {_cut(item_id)} has status {_shown(item.get('status'))}, not passed, waived or inapplicable",
                    "fix what the item checks and mark it passed, or drop the item if the skill does not define it")
            continue
        status = item.get("status")
        surface = ITEMS[item_id]
        if status not in STATUSES:
            # Name only the statuses this item may take, so that following
            # the fix text does not lead straight to a second LGC-04.
            recorded = surfaces.get(surface) if surface else None
            if surface is None:
                fix = ("set the status to passed, or to waived with a written reason, risk, approver "
                       "and expiry date; this item is mandatory and cannot be marked not applicable")
            elif recorded is True:
                fix = ("set the status to passed, or to waived with a written reason, risk, approver "
                       f"and expiry date; the product has {surface}, so the item cannot be marked not applicable")
            elif recorded is False:
                fix = (f"set the status to inapplicable with a written reason: the product has no {surface}")
            else:
                fix = "set the status to passed, waived or inapplicable"
            add("LGC-04", f"{field}.status",
                f"item {item_id} has status {_shown(status)}, not passed, waived or inapplicable", fix)
            continue
        present = surfaces.get(surface) is True if surface else None
        if surface is None and status == "inapplicable":
            add("LGC-04", f"{field}.status",
                f"item {item_id} is mandatory and cannot be marked inapplicable",
                "pass the item, or waive it with a written reason, risk, approver and expiry date")
        elif present is True and status == "inapplicable":
            add("LGC-04", f"{field}.status",
                f"item {item_id} cannot be marked inapplicable: the product has {surface}",
                "pass the item, or waive it with a written reason, risk, approver and expiry date")
        elif present is False and status in ("passed", "waived"):
            add("LGC-04", f"{field}.status",
                f"item {item_id} cannot be marked {status}: the product has no {surface}",
                "mark the item inapplicable with the written reason the product has no such surface")
        if status == "waived":
            waiver = item.get("waiver")
            if not isinstance(waiver, dict):
                add("LGC-05", f"{field}.waiver",
                    f"waiver for {item_id} is missing",
                    "record the reason, the risk it accepts, the approver and the expiry date with the waiver")
            else:
                for key in ("reason", "risk", "approver"):
                    if not _is_text(waiver.get(key)):
                        add("LGC-05", f"{field}.waiver.{key}",
                            f"waiver for {item_id} has no {key}",
                            f"record the {key} with the waiver")
                    elif _is_placeholder(waiver[key]):
                        add("LGC-05", f"{field}.waiver.{key}",
                            f"waiver for {item_id} holds only a placeholder as its {key}",
                            f"write the real {key} with the waiver"
                            + (": the person who accepts the risk" if key == "approver" else ""))
                expires = _parse_date(waiver.get("expires"))
                if expires is None:
                    add("LGC-05", f"{field}.waiver.expires",
                        f"waiver for {item_id} has no valid expiry date",
                        "record the expiry date as an ISO date, for example 2027-01-31")
                elif expires < date.today():
                    add("LGC-05", f"{field}.waiver.expires",
                        f"waiver for {item_id} expired {waiver['expires']}",
                        "renew the waiver with a new expiry date, or fix the item")
                elif launch is not None and expires < launch:
                    add("LGC-05", f"{field}.waiver.expires",
                        f"waiver for {item_id} runs out {waiver['expires']}, before the launch date",
                        "set an expiry date on or after the launch date, or fix the item before launch")
        if status == "inapplicable" and not _is_text(item.get("reason")):
            add("LGC-06", f"{field}.reason",
                f"item {item_id} is marked inapplicable with no written reason",
                "write the reason the item does not apply, for example the product has no such surface")
        elif status == "inapplicable" and _is_placeholder(item["reason"]):
            add("LGC-06", f"{field}.reason",
                f"item {item_id} is marked inapplicable with only a placeholder as its reason",
                "write the reason the item does not apply, for example the product has no such surface")

    for item_id in ITEMS:
        if item_id not in seen:
            add("LGC-03", "items", f"catalogue item {item_id} is missing from items",
                f"list {item_id} in items with its status, or mark it inapplicable with a reason when its surface does not apply")

    # The two-tenant denial test: required when the product has storage.
    if surfaces.get("storage_buckets") is True:
        test = data.get("two_tenant_test")
        if not isinstance(test, dict):
            add("LGC-07", "two_tenant_test",
                "the two-tenant denial test is missing, but the product has user storage",
                "run the two-user storage test from the skill and record every step with its expected and observed result")
        else:
            steps = test.get("steps")
            if not isinstance(steps, list):
                add("LGC-07", "two_tenant_test.steps",
                    "the two-tenant denial test has no steps list",
                    "record every step of the test with its expected and observed result")
            else:
                by_id = {}
                for j, step in enumerate(steps):
                    if isinstance(step, dict) and _is_text(step.get("id")):
                        if step["id"] in by_id:
                            add("LGC-07", f"two_tenant_test.steps[{j}].id",
                                f"two-tenant test step {_cut(step['id'])} appears twice",
                                "record each step once, with the result of the final run")
                            continue
                        by_id[step["id"]] = (j, step)
                for step_id, expected in TWO_TENANT_STEPS:
                    if step_id not in by_id:
                        add("LGC-07", "two_tenant_test.steps",
                            f"two-tenant test step {step_id} is missing",
                            "record every step of the test, including the denied write and the unchanged invoice afterwards")
                        continue
                    j, step = by_id[step_id]
                    field = f"two_tenant_test.steps[{j}]"
                    if not _is_text(step.get("expected")) or not _is_text(step.get("observed")):
                        add("LGC-07", field,
                            f"two-tenant test step {step_id} has no expected and observed result",
                            "record the expected result before the run and the observed result after it")
                    elif not _plain_result(step["expected"], expected):
                        add("LGC-07", f"{field}.expected",
                            f"two-tenant test step {step_id} must expect {expected!r}, not {_shown(step['expected'])}",
                            f"set expected to a plain result, {_RESULTS[expected]['example']}; the skill fixes this step's expected result")
                    elif not _plain_result(step["observed"], expected):
                        add("LGC-07", f"{field}.observed",
                            f"two-tenant test step {step_id} observed {_shown(step['observed'])}, "
                            f"expected {_shown(step['expected'])}: "
                            f"the observed text is not a plain result of {expected!r}",
                            f"if the step did not end {expected}, fix the storage rules and re-run the test; if it did, "
                            f"record observed as a plain result, {_RESULTS[expected]['example']} "
                            "(a sentence that only holds the word is not read as one)")
                    elif step.get("passed") is not True:
                        add("LGC-07", f"{field}.passed",
                            f"two-tenant test step {step_id} is not marked passed",
                            "mark the step passed only when its observed result matches its expected result")

    # Launch night: the fields the skill's run order requires.
    night = data.get("launch_night")
    if not isinstance(night, dict):
        add("LGC-01", "launch_night", "required field launch_night is missing or not an object",
            "record the launch-night checks in launch_night")
        night = {}
    # A waived privacy-policy item covers the live-policy check: SKILL.md
    # lets any mandatory item be waived, and LGC-05 checks that waiver.
    raw_items = data.get("items") if isinstance(data.get("items"), list) else []
    privacy = next((it for it in raw_items if isinstance(it, dict) and it.get("id") == "privacy-policy"), None)
    night_keys = ["build_frozen", "rollback_ready"]
    if not (privacy and privacy.get("status") == "waived"):
        night_keys.append("privacy_policy_live")
    for key in night_keys:
        if night.get(key) is not True:
            add("LGC-08", f"launch_night.{key}",
                f"launch-night field {key} is not true",
                f"confirm {key} before launch and record it as true")
    if surfaces.get("user_sessions") is True and night.get("session_test_passed") is not True:
        add("LGC-08", "launch_night.session_test_passed",
            "the session test is not recorded as passed, but the product has user sessions",
            "test signup, login, logout and session expiry as a new user, and present an old session after logout and confirm it is refused")
    if surfaces.get("payments") is True and night.get("payment_test_passed") is not True:
        add("LGC-08", "launch_night.payment_test_passed",
            "the payment test is not recorded as passed, but the product takes payments",
            "test a payment end to end with the fraud checks on, and confirm a bad card is refused")
    if any(surfaces.get(key) is True for key in ("redirects", "uploads", "storage_buckets")):
        if night.get("refusal_tests_passed") is not True:
            add("LGC-08", "launch_night.refusal_tests_passed",
                "the refusal tests are not recorded as passed, but the product has a redirect, upload or storage surface",
                "test a redirect, an oversized upload and an unauthenticated bucket read, and confirm each one is refused")

    for key in data:
        if key not in ("product", "version", "date", "surfaces", "items",
                       "two_tenant_test", "launch_night"):
            add("LGC-09", _cut(key), f"unknown top-level field {_cut(key)}",
                "drop the field, or keep it out of the launch gate")
    return findings


def load_record(raw):
    """Parse the record's JSON text. Returns (data, duplicate_keys): every key that appears twice in one object."""
    duplicates = []

    def pairs(items):
        seen = set()
        for key, _value in items:
            if key in seen:
                duplicates.append(key)
            seen.add(key)
        return dict(items)

    return json.loads(raw, object_pairs_hook=pairs), duplicates


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Validate a launch-gate.json record against the launch-security-checklist skill."
    )
    parser.add_argument("file", help="path to the launch-gate.json file")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    args = parser.parse_args(argv)

    try:
        with open(args.file, "r", encoding="utf-8-sig") as f:
            raw = f.read()
    except OSError as exc:
        print(f"cannot read {args.file}: {exc}", file=sys.stderr)
        return 2
    except UnicodeDecodeError as exc:
        print(f"{args.file}: not UTF-8 text (save the record as UTF-8): {exc}", file=sys.stderr)
        return 2
    try:
        data, duplicate_keys = load_record(raw)
    except json.JSONDecodeError as exc:
        print(f"{args.file}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
        return 2
    except RecursionError:
        print(f"{args.file}: the JSON is nested too deeply to read; a launch-gate record is at most four levels deep",
              file=sys.stderr)
        return 2

    findings = validate(data, duplicate_keys)
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")

    if args.json:
        out = {
            "file": args.file,
            "failed": failed,
            "warnings": warned,
            "findings": [
                {
                    "id": f["id"],
                    "severity": f["severity"],
                    "file": args.file,
                    "field": f["field"],
                    "message": f["message"],
                    "remediation": f["remediation"],
                }
                for f in findings
            ],
        }
        print(json.dumps(out, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print(f"launch-gate check — {args.file}\n")
    for cid in sorted(CHECKS):
        severity, title = CHECKS[cid]
        items = [f for f in findings if f["id"] == cid]
        if not items:
            print(f"PASS  {cid}  {title}")
            continue
        for f in items:
            print(f"{severity}  {cid}  {args.file}  {f['field']}  {f['message']}")
            print(f"        fix: {f['remediation']}")
    print(f"\n{failed} failed, {warned} warnings.")
    if failed or (args.strict and warned):
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
