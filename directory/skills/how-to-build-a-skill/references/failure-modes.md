# Common skill failure modes

Use this list as a manual review aid. The directory edition includes no repository checker, test suite or shared source catalog.

## Claims without provenance

- **Failure:** A skill quotes a paper or measured figure without enough context to identify its source, or the source does not support the wording.
- **Review:** Open the cited source. Check the exact claim and distinguish the source's result from the skill author's interpretation.
- **Fix:** Add a precise citation and source type, or remove the unsupported claim.

## Text and platform handling

- **Failure:** A script crashes on non-ASCII input, unreadable files or a platform-specific path.
- **Review:** Test accented, Arabic and CJK text, malformed bytes and relevant operating systems. Check all text reads and writes for explicit encodings and portable paths.
- **Fix:** Handle decoding and filesystem failures explicitly and report a clear error without a traceback or secret data.

## A check that cannot fail

- **Failure:** A checker reports success when it scanned no input, skipped unreadable files or failed to run a required step.
- **Review:** Test missing, empty, malformed and unreadable inputs. Verify that each causes an appropriate failure, and that success reports what was actually checked.
- **Fix:** Treat missing or unexamined input as an error or an explicit not-run result, never as a pass.

## Fixes without regression coverage

- **Failure:** A defect is fixed without a test that would fail if the fix were removed.
- **Review:** Identify the behavior that changed and inspect the test's assertions. Confirm it fails on the old behavior and passes on the corrected behavior.
- **Fix:** Add the regression case before or alongside the correction, and preserve the failing and passing evidence.

## Token figures without a source type

- **Failure:** A percentage, token count or benchmark is presented as a general fact when it is a vendor's own result or a single example.
- **Review:** Check the line containing the number against `forbidden-figures.md`. Confirm its source type and caveats are on the same line.
- **Fix:** Keep the caveat, present the result only as an example, or remove it.

## Forbidden or misleading figures

- **Failure:** A contradicted or unverified figure is repeated, or a mechanism is presented as a proven saving.
- **Review:** Search the skill and all bundled references for each entry in `forbidden-figures.md`, including number words and paraphrases.
- **Fix:** Remove the number. Retain only the supported mechanism or direction.

## Documentation drifting from behavior

- **Failure:** An option, file, default, output or installation step in the documentation does not match the shipped implementation.
- **Review:** Compare every documented behavior with the current code. Install a clean copy containing only the files intended to ship; follow its instructions and verify its links.
- **Fix:** Update the documentation and implementation together. Do not rely on files from the source repository unless the skill explicitly requires that repository.

## Licence and attribution gaps

- **Failure:** A skill recommends copying code, installing a package or relying on a repository without checking its licence and attribution requirements.
- **Review:** Identify every third-party component and its licence. Distinguish references from code that is copied, modified or distributed.
- **Fix:** State the attribution and licence, or remove the recommendation. Do not recommend copying code whose licence is unknown.

## Token discipline ignored by the skill

- **Failure:** The skill tells agents to read or return entire logs and files when a targeted excerpt is sufficient.
- **Review:** Check examples and instructions for needless full reads, repeated passing output or altered user-provided text.
- **Fix:** Prefer targeted reads, exact failing evidence and concise summaries of successful checks.
