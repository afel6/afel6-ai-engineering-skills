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

Run it on the example claims. Each command runs in the folder of the
claims file, so this works from any folder:

```bash
python3 verify-template.py example-claims.json     # python on Windows
```

You should see three PASS lines and `3 of 3 claims passed`, and the
run exits 0. To see a failure, change the total in
`example-data.json` from 60 to 61 and run it again: claim V-01 fails,
the run prints `2 of 3 claims passed`, and it exits with exit 1.
Change it back before you copy anything.

Two options: `--timeout SECONDS` sets how long one claim's command may
run (default 60), and `--json` prints the same results as one JSON
object instead of text. The exit code is the same with either.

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

JSON or JSONL, saved as UTF-8 (a byte order mark is accepted). JSON
accepts a list of claims or `{"claims": [...]}`. JSONL accepts one
claim object per line. Each claim has an `id` (text or a whole number,
unique in the file), a `statement` in plain words, and a `command`: an
argv list, or a string that is split into words. Exit 0 means the
claim holds. Two optional fields: `contains`, a non-empty substring
that must appear in the command's standard output or standard error,
and `cwd`, a directory relative to the claims file for the command to
run in. Any other key is refused, so a misspelt `contains` cannot
switch its check off without a word.

Three rules about commands:

- Start a Python command with the word `{python}`. It stands for the
  Python that runs the template, so the claim also runs where
  `python3` is not a command (a stock Windows install has `python`).
- No shell is run. A command string that uses `|`, `&&`, `||`, `;`,
  `<` or `>` outside quotes fails without being run, because the words
  after the operator would reach the first program as plain arguments.
  When you need a shell, name it in an argv list:
  `["sh", "-c", "a | b"]`.
- A command that only prints or returns (`echo`, `printf`, `true`)
  fails: it restates the number and recomputes nothing. Commands get
  no input: their standard input is empty.

## Exit codes

- 0: every claim passed.
- 1: at least one claim failed. Fix the failing claims before you
  release. The line of a failed claim says why: the command's exit
  code with the last 200 characters of its error, or, when the
  `contains` text was not found, the last 200 characters the command
  printed (or that it printed nothing).
- 2: the claims file itself is unusable: missing, not UTF-8,
  malformed, zero claims, duplicate ids, an unknown key, or a claim
  whose `id`, `statement`, `command`, `contains` or `cwd` is missing,
  empty or of the wrong type. `--timeout` with a value that is not a
  number above 0 also exits 2. A claims file with zero claims fails on
  purpose: a check that runs on nothing proves nothing.

## What the template does not do

It proves only the claims you wrote. A number with no claim is a
number it never checks, and a command that restates a number instead
of recomputing it passes without proving anything. The judgement
about which numbers deserve claims is yours, and the template cannot
make it for you.
