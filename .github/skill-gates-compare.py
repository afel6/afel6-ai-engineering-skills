#!/usr/bin/env python3
"""Compare the skills a quality gate failed with the committed list of known failures.

Used by .github/workflows/skill-quality-gates.yml for the two gates that
run one skill at a time (SkillEvaluator tier 1 and the SkillSpector static
scan). Those gates did not pass every skill when they were switched on, so
they block a merge on change only:

- a skill that fails and is not on the list is a NEW failure (exit 1);
- a skill on the list that now passes must have its line removed (exit 1),
  so the list only shrinks and always matches what the tool says.

The list is .github/skill-gates-known-failures.txt: one "gate skill" pair
per line, "#" starts a comment. What this does not show: a listed skill
that gets worse still counts as known, and only the log of a NEW failure
is printed. The workflow still names every failing skill in its output.

Usage:
    python .github/skill-gates-compare.py GATE [FAILED_SKILL ...]
           [--known FILE] [--log PATTERN]

GATE is skillevaluator or skillspector. --log is a file name pattern with
{name} in it, for example "se-{name}.txt"; the log of each NEW failure is
printed so the reason is in the build output.

Exit codes: 0 the failures are exactly the known ones; 1 a new failure or
a known failure that now passes; 2 input unusable; 3 unexpected crash.
"""

import argparse
import os
import sys
import traceback

GATES = ("skillevaluator", "skillspector")
DEFAULT_KNOWN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill-gates-known-failures.txt")


class Unusable(Exception):
    pass


def shown(raw, limit=80):
    """The line for an error message, cut so a huge line cannot flood the build output."""
    return repr(raw if len(raw) <= limit else raw[:limit] + "...")


def read_known(path, gate):
    # utf-8-sig: a byte order mark that a Windows editor adds is not part of
    # the first line. newline="": the file's own line ends are kept, and are
    # split below on CR and LF only, so a form feed or U+2028 inside a
    # comment does not start a new line (str.splitlines would split there).
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            text = f.read()
    except OSError as err:
        raise Unusable("cannot read %s: %s" % (path, err))
    except UnicodeDecodeError:
        raise Unusable("%s is not UTF-8 text; save it as UTF-8" % path)
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    seen = set()
    for number, raw in enumerate(lines, 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2 or parts[0] not in GATES:
            raise Unusable("%s line %d is not 'gate skill': %s" % (path, number, shown(raw)))
        if tuple(parts) in seen:
            raise Unusable("%s line %d repeats %r" % (path, number, line))
        seen.add(tuple(parts))
    return sorted(skill for g, skill in seen if g == gate)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fail when a gate's failures differ from the known list.")
    parser.add_argument("gate")
    parser.add_argument("failed", nargs="*")
    parser.add_argument("--known", default=DEFAULT_KNOWN)
    parser.add_argument("--log", default=None)
    args = parser.parse_args(argv)
    if args.gate not in GATES:
        raise Unusable("gate must be one of %s, got %r" % (", ".join(GATES), args.gate))
    known = read_known(args.known, args.gate)
    failed = sorted(set(args.failed))
    new = [name for name in failed if name not in known]
    fixed = [name for name in known if name not in failed]
    print("%s: %d failed, %d known, %d new, %d now passing"
          % (args.gate, len(failed), len(known), len(new), len(fixed)))
    for name in new:
        print("NEW failure: %s (not in %s)" % (name, os.path.basename(args.known)))
        if args.log:
            log_path = args.log.replace("{name}", name)
            try:
                with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                    print("----- %s -----" % log_path)
                    print(f.read().rstrip("\n"))
                    print("----- end of %s -----" % log_path)
            except OSError as err:
                print("(no log to show for %s: %s)" % (name, err))
    for name in fixed:
        print("now passes: %s (remove the line '%s %s' from %s)"
              % (name, args.gate, name, os.path.basename(args.known)))
    return 1 if new or fixed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError):
            pass
    try:
        sys.exit(main())
    except Unusable as err:
        print("input unusable: %s" % err, file=sys.stderr)
        sys.exit(2)
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(3)
