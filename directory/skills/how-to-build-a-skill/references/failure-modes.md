# Failure modes from four review rounds

Each entry is a fault that was found in this repo's skills during the four review rounds, the check
that now catches it, and the fix. The check ids are those of `optional reference in the full repository`.

## 1. Claims without provenance (SBC-05)

- What happened: a skill quoted a paper or a measured figure and `source notes in the full repository` had no entry for it, or
  the entry did not name the skill, so nobody could tell where the claim came from.
- The check: every arXiv id in the skill has a `source notes in the full repository` entry; every figure on the restricted list
  has an entry for its source that names the skill in "Cited in"; a "stays under N tokens" claim about
  the skill's own file is compared with the file's size (characters divided by 4; a warning). An
  arXiv id whose entry does not name the skill is a warning too. No other figure, paper or link is
  looked up.
- The fix: add the entry with a status line that says what was opened and what was not. A link appears
  only when it was opened and checked.

## 2. Checkers crashing on non-ASCII (SBC-08)

- What happened: scripts printed a traceback or stopped on a cp1252 console when a file name or a
  finding held Arabic, Chinese or accented text, and several read files without naming an encoding.
- The check: the script is started under a cp1252 console with non-ASCII file names, a byte-order mark
  and unreadable bytes; a traceback, a Unicode error, a crash exit or a hang fails. Every `open`,
  `os.fdopen`, `read_text` and `write_text` call in text mode must name an encoding.
- The fix: reconfigure stdout and stderr to UTF-8 with `backslashreplace`, read with
  `encoding="utf-8"` or `"utf-8-sig"`, and turn an unreadable file into a finding or a clean exit 2.

## 3. Gates that cannot fail (SBC-07)

- What happened: checkers printed PASS and exited 0 when they had scanned nothing: a missing path, an
  empty file, an empty folder, a file type they did not understand.
- The check: the script must exit non-zero on a missing path, an empty file, an empty folder and
  unreadable bytes. A missing `--self-test` and a test file with no failing-exit assertion are warnings.
  A script that does not finish in time, or floods its output, fails. So does a `--self-test` that
  exits non-zero or does not finish. A skill with no Python script
  to probe is reported as not run, never as passed.
- The fix: count what was scanned and treat zero as an error, not as a pass.

## 4. Fixes without regression tests (SBC-10)

- What happened: a fix went into a script with no test that would fail if the fix were reverted, and
  two rounds later the fault was back.
- The check: with `--base <rev>`, every changed or new Python script under the repo's `scripts`
  folder needs a changed test that names it, and `CHANGELOG.md` must change too. A script kept
  anywhere else is not covered by this rule. Without `--base` the check says it did not run.
- The fix: write the failing test first, keep the red run, then fix.

## 5. Token figures without a source type (SBC-03, SBC-04)

- What happened: a percentage was quoted as a bare fact when it was a vendor's own number, or a
  vendor's figure was labelled independent.
- The check: a token, cost or benchmark figure with a claim word needs a source type on the same line.
  Figures on the restricted list need the exact words that list gives. Rule R02 on that list is one
  worked example in a vendor post. A sentence that holds its figure fails when it also quotes the figure
  as a saving the reader is going to get (the list file names the words), unless the sentence denies
  that. A promise in another sentence than the figure is not seen.
- The fix: put the source type next to the figure, or remove the figure and keep the rule.

## 6. Forbidden figures (SBC-02)

- What happened: figures that were later contradicted or never verified stayed in circulation because
  nothing stopped a new skill from quoting them again.
- The check: the list in `forbidden-figures.md`, matched in every text file of the skill folder,
  whatever its suffix, and in every file and folder the skill's docs name. With `--all` the shared
  files of the repo are read too. Digits, number words, thousands separators and a figure that sits
  two lines below its subject are all read as the same figure. A file that cannot be read is a failure.
- The fix: delete the figure. For a partially verified item keep the mechanism or the direction only.

## 7. Docs drifting from code (SBC-06, SBC-12)

- What happened: a skill named an option the script did not have, a check id that did not exist, or a
  file that the installer did not copy, so the installed skill pointed at nothing.
- The check: every `${CLAUDE_SKILL_DIR}` path exists; every option written next to a script name
  exists in that script; a check id or a range of ids exists when the script uses that family of ids;
  files named in the script's help text exist in the installed copy; the installed script starts; no
  command runs a repo script by a path without the `${CLAUDE_SKILL_DIR}/` prefix, which `optional reference in the full repository`
  does not copy. A default
  value or an exit code in the docs is not compared with the script.
- The fix: change the doc and the code in the same commit, and run the install proof.

## 8. Windows-only breakage (SBC-08, SBC-09)

- What happened: scripts imported Unix-only modules, wrote to a hard-coded temp folder, or started a
  child process as `python3`, which does not exist on a stock Windows install.
- The check: static rules for those patterns, plus the cp1252 console probes of SBC-08. A list that
  starts with `python3` and a computed item is a warning, because it is most likely a command line.
- The fix: guard the import, use `tempfile` and `os.devnull`, start children with `sys.executable`.
- The limit: off Windows these are static rules and a simulated console. A Windows criterion is marked
  as passed only after a run on Windows.

## 9. Licence and attribution gaps (SBC-11)

- What happened: a skill linked a repo or told the reader to install a package with no entry that
  stated its licence, and one source carried no licence at all.
- The check: every linked repo on GitHub, GitLab, Bitbucket or Codeberg, every package in an install
  command the checker knows (the list is in section 6 of the skill) and every installer piped from the
  web into a shell needs an entry in `source notes in the full repository` or `third-party notices in the full repository` that states a licence. An entry with no licence fails unless it says that
  no code was copied and the link is a reference only; then it is a warning.
- The fix: state the licence, or remove the recommendation. Nothing without a licence is installed.

## 10. Token rules ignored by the skill itself (SBC-13)

- What happened: skills that teach token discipline asked for complete logs in the chat and for
  complete file reads, and one self-test printed every passing case.
- The check: warnings for six wordings of those instructions and for a self-test that prints ten or
  more passing lines. Never a failure; the other token rules are not checked.
- The fix: point at the file, quote the failing lines, and print a count for what passed.
