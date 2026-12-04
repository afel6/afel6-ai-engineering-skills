# Example: verify committed claims with a template

A small, working template for the verify pattern in the
`ship-and-signal` skill: every number your README commits to gets one
claim, and the claim carries the command that recomputes it. Run the
template before every release. It is a template, not a measured
result: the example claims here prove nothing about your project.

## Files

- `verify-template.py` — the template. Copy it into your repo and
  write your own claims file. Standard library only.
- `example-claims.json` — three example claims that pass. Adapt the
  shape, not the claims: your claims must recompute your numbers.
- `example-data.json` — the tiny data file the first example claim
  recomputes from. Your claims recompute from your own data the same
  way: read the committed result, recompute it from the source, and
  assert they match.

## Try it

Run from this directory, so the example commands find their files:

```bash
python3 verify-template.py example-claims.json
```

You should see three PASS lines and `3 of 3 claims passed`, and the
run exits 0. To see a failure, change the total in
`example-data.json` from 60 to 61 and run it again: claim V-01 fails,
the run prints `2 of 3 claims passed`, and it exits with exit 1.
Change it back before you copy anything.

## Adapt it

1. Copy `verify-template.py` into your repo, next to your README.
2. Write your claims file: one claim per number your README commits
   to, with the command that recomputes that number from its source.
   A claim that restates the number instead of recomputing it proves
   nothing — the command must read the source data and do the
   arithmetic again.
3. Keep every command fast and hermetic: it reads files in the repo
   and prints its result. A claim that needs a network call or a
   secret will fail on a fresh clone.
4. Run the template before every release, and keep the passing run
   beside the release: a README number with no passing recomputation
   behind it is a claim, not a result.

## Claims file format

JSON or JSONL. JSON accepts a list of claims or `{"claims": [...]}`.
JSONL accepts one claim object per line. Each claim has an `id`, a
`statement` in plain words, and a `command` — an argv list, or a
string split on whitespace. Exit 0 means the claim holds. Two
optional fields: `contains`, a substring that must appear in the
command's standard output, and `cwd`, a directory relative to the
claims file for the command to run in.

## Exit codes

- 0: every claim passed.
- 1: at least one claim failed. Fix the failing claims before you
  release.
- 2: the claims file itself is unusable — missing, malformed, zero
  claims, duplicate ids, or a claim missing its id, statement or
  command. A claims file with zero claims fails on purpose: a check
  that runs on nothing proves nothing.

## What the template does not do

It proves only the claims you wrote. A number with no claim is a
number it never checks, and a command that restates a number instead
of recomputing it passes without proving anything. The judgement
about which numbers deserve claims is yours, and the template cannot
make it for you.
