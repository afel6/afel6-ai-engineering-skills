---
name: how-to-build-a-skill
description: "Build or review a skill for this repo against one executable standard: provenance for every claim, a source type beside every token figure, no forbidden figure, a checker that can fail and survives non-ASCII input, regression tests, docs that match the code, Windows-safe scripts, stated licences and an install proof. Use before adding or changing a skill. Not for auditing an agent harness."
---

# How to Build a Skill

One build standard for every new or changed skill in this repo, with a checker that enforces it. Each rule exists because a skill here once shipped without it. This file is re-read on every turn, so it stays short; the detail is in `references/failure-modes.md`.

## 1. Run the standard

```bash
python "${CLAUDE_SKILL_DIR}/scripts/skill-build-check.py" <skill_dir> --repo <repo_root>
python "${CLAUDE_SKILL_DIR}/scripts/skill-build-check.py" <skill_dir> --repo <repo_root> --base <rev> --strict
python "${CLAUDE_SKILL_DIR}/scripts/skill-build-check.py" --repo <repo_root> --all --only SBC-02
python "${CLAUDE_SKILL_DIR}/scripts/skill-build-check.py" --self-test
```

- It runs SBC-01 to SBC-13. Exit 0: no check failed. Exit 1: a check failed. Exit 2: bad usage, a path that is not a skill folder, an unknown `--base` revision or an internal error, as one line with no traceback.
- Default output is the failing, warning and not-run lines, one count line and, after a probe, one line that names the console used. `--verbose` adds the evidence line and the fix; `--json` gives the repo's shared finding format.
- `--strict` also fails on a warning and on a check that did not fully run. Use it with `--base` before a release.
- The checker starts the skill's own Python scripts with harmless inputs. Pass `--no-run` for a skill whose scripts are not trusted; the parts that need a run are then reported as not run, never as passed.
- A probed script is stopped after 30 seconds, or after `--probe-timeout <seconds>`, and when it prints more than 8 MB; either one is a failure, and the script is not started again. It gets a short list of environment variables and its own process group. That is hygiene, not a sandbox.
- `--only` limits the run to the named checks. `--all` checks every skill and the shared files of the repo. `--list-forbidden` prints `references/forbidden-figures.md`; add `--output <file>` to write it with LF line ends.
- Off Windows the cp1252 console is simulated. A simulation is not a Windows run: say so in every report, and never mark a Windows criterion as passed on it.

## 2. Build order

1. Write the failing test first: one fixture per rule that must fail and one that must pass. Record the red run.
2. Write the skill folder: `SKILL.md` with closed frontmatter, and `skill.yaml` with the same name and description (at most 400 characters).
3. Write the checker with the standard library only: exit 0, 1 and 2, `--json`, `--self-test`, one clean line on bad input, every text file opened with an encoding.
4. Name every bundled file in Markdown as `${CLAUDE_SKILL_DIR}/<path>`, so the installer copies it.
5. Add each source to `SOURCES.md` with "Cited in" and a status that says what was opened and what was not. Never invent a link.
6. Update the pinned counts and lists, the `CHANGELOG.md` entry and `VERSION` in the same change.
7. Run this checker, the whole suite and the install proof. Report what did not run.

## 3. Failure modes and their checks

| Failure mode | Check | It passes when |
| --- | --- | --- |
| Claim without provenance | SBC-05 | each arXiv id and quoted figure has a `SOURCES.md` entry that names the skill |
| Token figure without a source type | SBC-03, SBC-04 | the source type is on the same line as the figure |
| Forbidden figure | SBC-02 | no contradicted or unverified figure from the owner's list appears in any text file the skill ships or names |
| Checker crashes on non-ASCII | SBC-08 | no traceback, crash exit or Unicode error on non-ASCII names and bytes |
| Gate that cannot fail | SBC-07 | the checker exits non-zero on a missing path, an empty file, an empty folder and unreadable bytes |
| Fix without a regression test | SBC-10 | every changed script has a changed test that names it, and a changelog entry |
| Docs drifting from code | SBC-06, SBC-12 | every path, option and check id in the docs exists, also in the installed copy |
| Windows-only breakage | SBC-08, SBC-09 | no unguarded Unix-only call, no hard-coded temp path, no child started as `python3` |
| Licence or attribution gap | SBC-11 | every linked repo and installed package has an entry that states a licence |

SBC-01 checks the folder structure and SBC-13 the token rules below. A source with no licence is never recommended, installed or copied from.

## 4. The evidence-type rule

- A percentage, a multiple or a token count is quoted only with its source type on the same line: independent, provider self-eval, vendor claim or simulation.
- A figure on the forbidden list is never used. A figure on the restricted list is used only with the words that list gives. Both are in `references/forbidden-figures.md`.
- A number the skill measured itself names the command that produced it. Without a run there is no number.

## 5. The 11 token rules

1. Targeted reads: use a search, a line range or a targeted lookup, never a full snapshot or a whole file. One page cost 43,445 tokens as a snapshot against 340 with a targeted find (independent measurement, one example).
2. Minimal diffs, never whole-file output. Aider's own benchmark saw unified diffs raise GPT-4 Turbo from 20% to 61% and cut lazy comments from 12 to 4 (vendor self-eval).
3. Terseness is for chat only; code, commands and errors stay verbatim. JetBrains reports 8.5% fewer output tokens for forced terse chat (independent, paired A/B), so claim no more than that.
4. Offload bulky output to disk and cite the path or the address in chat (Manus pattern, no figure).
5. Hand off with typed fields that name files and hold only what changed (Factory's pattern, no figure).
6. Sub-agents and scripts return filtered aggregates or one line. Anthropic reports a 37% token cut for programmatic tool calling (provider self-eval): the provider's figure, not a skill saving.
7. Keep exact stack traces and failing paths verbatim; collapse passing output to a count.
8. Chain-of-Draft brevity is for final chat bullets only, never for reasoning and never for the user's words.
9. Write an end explainer only when the user asks for a deliverable. Manus reports input to output of about 100:1 for its own agent (vendor claim).
10. Keep the cache intact where the skill controls it: append-only history, a stable prefix, volatile data last.
11. Non-claims: observation masking (about 50% lower cost; JetBrains, arXiv:2508.21433, independent) and context editing (84%; Anthropic, provider self-eval) are harness and provider features, never a skill's achievement.

## 6. What the checker cannot check

- It does not open links, so it cannot tell whether a source says what the skill says. A person verifies the source and records that in `SOURCES.md`.
- It knows the figures on its lists and a set of claim words. A figure worded another way can pass unlabelled.
- SBC-02 reads digits, number words, thousands separators and line breaks inside a paragraph, and takes the subject from the paragraph or its headings. It still misses a rounded figure, a figure given as its complement or as a fraction, a number split across two lines, a paraphrase that names no source, and text disguised with look-alike letters or markup inside the number.
- It also raises a few false alarms: a price line that says "cheaper" beside a percentage, and "the 20% that matters", read as unlabelled figures; and a token count that equals a forbidden figure, in a paragraph that names the same tool, read as that figure. Reword the line or mark it as illustrative.
- Only Python scripts are probed. A script in another language, and a skill with no script, make SBC-07 report "not run", which `--strict` treats as a failure to look at. A probe does not see what a script writes outside its own output.
- A text file over 2 MB, a file that is not UTF-8, a broken link, a special file and a folder that is a link fail as not read. The folders `.git`, `node_modules` and `__pycache__` are named as not read. A path that leaves the skill folder is never opened. At most 50 findings are listed for one check in one file.
- It reads a command in a code span as a recommendation only when a word outside the span tells the reader to install or require it. A recommendation worded another way can pass.
- It finds a licence statement in an entry; it does not read the licence at the source.
- Its Windows checks are static rules and a simulated console, and the static rules follow names: `open` under another name passes. Only a run on Windows proves a Windows fix.
