# Audit script notes

The script's docstring lists every check: VIB-01 to VIB-10 and VIB-12. There is no VIB-11, and `--help` lists the options, not the checks. These are the points to know when you read a result.

- Path coverage. A directory it cannot list, a broken link, a link leaving the scanned tree, a source file that is not UTF-8 text (UTF-16, random bytes) or cannot be opened, or unreadable built JavaScript or CSS counts as a coverage finding. A folder with no readable source file at all exits 2 with one line saying nothing was checked. With `--strict` such a path fails the run and withholds the release verdict, because a clean result over files it never read proves nothing. Fix the permissions, exclude the path in writing with a reason, or re-run. Do not ship on a partial scan.
- Link boundary. A link that points outside the project tree is removed from the scan before the file is opened. It is recorded as a coverage finding, so it fails `--strict`.
- Python files are parsed, not line-matched. Not followed: SQL built in another function, joined with `"".join`, or formatted from a variable that holds the template. A file Python cannot parse falls back to line matching.
- TypeScript and JavaScript statements are joined across lines by a small normalizer, not a parser. A value built through an alias, a helper or a computed property can slip past it. Without js_statements.py beside it, the script stops with exit 2 and names the missing helper.
- VIB-10 (server bound to 0.0.0.0) is a warning, not a failure: a container that must be reachable binds 0.0.0.0 on purpose. Confirm an authenticated reverse proxy sits in front, or bind 127.0.0.1.
- Redaction. A finding shows file, line, check and variable name, never the secret. The line may still hold other private data, so share a finding by rule, file, line and field name only, and run with `--no-evidence` when you share output. Never paste an excerpt into a ticket or CI comment.
