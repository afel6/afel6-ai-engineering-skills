# Executable standards

A skill that only tells you what good looks like cannot catch an agent
that did not do it. The scripts in this folder turn the most important
checks into programs that fail the build. This index maps every skill to
its executable checks, states how mature each standard is, and says
honestly what each one covers and what it does not.

Maturity labels:

- **Beta** — hardened and tested. The standard has a regression suite and
  has been run against safe and unsafe fixtures.
- **Experimental** — new. The standard runs and has a test suite, but its
  checks have not been independently validated against deliberately flawed
  and correctly implemented real apps, and its false-positive and
  false-negative rates are unproven. Do not make it a blocking CI gate
  until it has been.
- **None** — no script yet. Either one is planned, or the skill is not
  checkable by a script (it needs judgement, real hardware or human eyes).

## Index

| Skill | Executable standard | Checks | Maturity | Coverage |
| --- | --- | --- | --- | --- |
| `vibecode-security` | `audit-vibecode.py` | VIB-01–VIB-09 (9) | Beta | Checks 9 greppable security items: localStorage tokens, `NEXT_PUBLIC_` / `VITE_` secrets, raw SQL, `Math.random` tokens, JWT `alg: none`, views without `security_invoker`, shipped source maps, exposed `.git`, hardcoded secrets. Does not check IDOR, prompt injection, price-from-browser, SSRF allowlists or rate limits — those need the manual audit in the skill. |
| `memory-as-model` | `memory-eval.py` | Baseline runner, no pass/fail checks | Experimental | Runs a deterministic keyword-overlap retrieval baseline over a JSONL fact set and reports three results — answer correctness, source coverage, and joint success — for single- and multi-document questions separately, each with its own denominator. Measures the baseline only — it does not implement or score a memory model. The memory model must beat the baseline joint success on both axes on the same set with the same scoring, and report all three results in the same shape. |
| `air-gapped-deployment` | `airgap-check.py` | AIR-01–AIR-05 (5) | Experimental | Lists outbound call sites and the hosts they reach, and flags hosted-model calls on the default path. Does not prove a system is air-gapped: a call built at runtime, a dependency phoning home, or traffic the patterns miss will not be found. |
| `evals-and-testing` | `eval-check.py` | EVAL-01–EVAL-05 (5) | Experimental | Compares two paired evaluation runs: accuracy per run, McNemar test on the paired outcomes, confidence interval for the difference. A p-value above 0.05 means "not enough evidence", never "no difference". Does not judge whether an answer is correct — it trusts the per-row labels it is given. |
| `agent-control` | `harness-audit.py` | HAR-01–HAR-12 (12) | Experimental | Reports each of the 8 pillars, the three files and prompt-as-code as PRESENT or MISSING, with the path found or what to create. Covers the safety pillars from `agent-harness-safety` too (settings and hooks). Presence is not quality — a present CLAUDE.md can still be wrong. |
| `agent-harness-safety` | `harness-audit.py` (partial) | HAR-07, HAR-08 | Experimental | The settings and hooks pillars only. Deny hooks, per-agent identities, human approval and the audit log still need their own standard. |
| `rag-quality` | `rag-eval.py` | RAG-01–RAG-07 (7) | Experimental | Computes Recall@k, MRR and Precision@5 and checks citation mechanics — whether citations point at documents actually retrieved, and whether numeric claims carry a citation. Does not judge whether an answer is true or a passage truly relevant — it only has the doc ids it is given. |
| `token-economics-and-caching` | `cost-check.py` | COST-01–COST-05 (5) | Experimental | Recomputes every logged cost from its token counts and prices, aggregates cost by task and model, and checks a claimed saving against the inputs that actually changed. A passing run means only that the arithmetic checks out against those prices — it does not prove the system is cheap, the saving is real, or the prices are right. Verify the prices against the bill. |
| `agent-production` | None (planned) | — | None | A state, tool-permission, budget and approval test harness is planned; no script yet. |
| `launch-security-checklist` | None (planned) | — | None | A framework-aware release configuration check is planned; no script yet. |
| `structured-retrieval` | None (planned) | — | None | A tree-shape and coverage checker for the retrieval tree is planned; no script yet. |
| `harness-anatomy` | None (planned) | — | None | A subsystem-presence audit in the style of `harness-audit.py` is planned; no script yet. |
| `harness-prompt` | None (planned) | — | None | A template-completeness check (task, output, checks, sources, scope, limit all filled in) is planned; no script yet. |
| `harness-design` | None (planned) | — | None | A three-agent run check (planner, generator, evaluator outputs present) is planned; no script yet. |
| `loop-engineering` | None (planned) | — | None | A scoring-set hygiene check (held-out set untouched by the editor, second validation set present) is planned; no script yet. |
| `mcp-code-mode` | None (planned) | — | None | A tools-as-code linter (tool schemas out of the prompt, private data filtered) is planned; no script yet. |
| `parametric-knowledge` | None (planned) | — | None | A knowledge-graph budget checker (triples, VRAM, latency) is planned; no script yet. |
| `vibe-code-safety` | None (partially covered) | — | None | Partly covered by `audit-vibecode.py` — secrets, env vars and hardcoded keys. Session management, data protection and logging still need their own checks. |
| `rag-patterns` | None (not applicable) | — | None | Choosing among patterns needs judgement about a measured failure; no script can pick the pattern for you. |
| `product-ai-architecture` | None (not applicable) | — | None | Layered architecture design needs judgement; no script can verify the layers are right. |
| `real-world-testing` | None (not applicable) | — | None | Needs real phones, real interruptions and human eyes; a script cannot tap a phone or judge a screen. |
| `ship-and-signal` | None (not applicable) | — | None | A shipping and signalling playbook, not a checkable system. |

## Test suites

Every standard has a regression suite in `scripts/tests/`. Run them all
from the repo root with `python3 -m unittest discover -s scripts/tests
-v` — CI runs the same command on every push and pull request.

- `test_audit_vibecode.py` — 16 tests for `audit-vibecode.py`.
- `test_memory_eval.py` — 3 tests for `memory-eval.py`.
- `test_rag_eval.py` — 11 tests for `rag-eval.py`.
- `test_eval_check.py` — 13 tests for `eval-check.py`.
- `test_harness_audit.py` — 11 tests for `harness-audit.py`.
- `test_airgap_check.py` — 13 tests for `airgap-check.py`.
- `test_cost_check.py` — 14 tests for `cost-check.py`.

81 tests in total. A suite proves what its standard catches and what it
deliberately does not catch — a standard that cannot show its own false
positives and false negatives cannot be trusted as a CI gate.

## Shared finding format

Every standard that reports findings uses the same shape, so CI and
editors can read them all the same way:

```json
{"id": "VIB-01", "severity": "FAIL", "file": "src/auth.js", "line": 14,
 "message": "token kept in browser storage",
 "evidence": "const t = localStorage.getItem('access_token');",
 "remediation": "Move the token to a server-set HttpOnly cookie."}
```

- `id` is the check id, for example `VIB-01`, `AIR-03`, `HAR-07`.
- `severity` is `FAIL`, `WARN` or `WAIVED` (a waived finding is a recorded,
  time-limited exception — see below).
- `file` and `line` locate the finding. `line` is 0 when the finding is
  about a file or a directory rather than a line.
- `evidence` is the flagged line or path, so the finding can be checked
  without re-running the scan.
- `remediation` says what to do about it, in the skill's own words.

## CLI conventions

The six checkers follow the same conventions:

- A positional path is the thing to audit: `python3 scripts/<name>.py
  /path/to/your/app`.
- `--json` prints findings as JSON instead of text.
- `--strict` makes warnings fail the run as well as failures — and any path the scan could not read fails the run too, with the release verdict withheld. That covers unreadable built JavaScript or CSS in output directories and paths the walk could not traverse (a directory it could not list, a broken link, a link escaping the scanned tree); the unreadable paths are listed in the output.
- `--no-evidence` (audit-vibecode.py and airgap-check.py only) strips
  evidence excerpts from text and JSON output, for sharing findings by
  rule, file, line, and field name alone; excerpts may hold unrelated
  private data.
- Exit code 0 means no failing check; 1 means at least one check failed.
  Without `--strict`, warnings alone do not fail the run.
- Every run prints how many files it scanned, and how many it could not
  read. A clean result on a scan that skipped files is an incomplete
  audit, and the script says so.

`memory-eval.py` is not a checker — it is a baseline runner that
reports numbers and gives no pass/fail verdict, so it supports `--json`
only and has no `--strict` flag.

## Waivers

A finding can be waived only in writing, with a reason, an owner and an
expiry date. The audit script takes a waiver file with `--waivers`:

```json
{"waivers": [{"id": "VIB-02", "file": "src/config.js",
              "reason": "Firebase web key, public by design",
              "owner": "Raouf", "expires": "2027-01-31"}]}
```

A finding is waived when its check id matches and the waiver's file
string appears in the finding's file path, and today is on or before the
expiry date. Waived findings print as `WAIVED` (severity `WAIVED` in
JSON) and do not fail the run. An expired waiver is reported normally,
with a note that it expired — renew it with a new expiry date or fix the
finding. See `scripts/waivers.example.json`. Inline ignore comments
(`# audit-vibecode: ignore VIB-02` on the flagged line) record a
justified exception for one line; a waiver file records it for one file
until it expires.

## What a passing audit means

A passing audit means only that the implemented checks passed. It is not
proof of security, not proof of quality, and not proof that the system
works. Every standard lists what it cannot check at the end of its
output — read that list before you claim the system is safe.
