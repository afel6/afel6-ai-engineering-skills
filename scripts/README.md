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
| `vibecode-security` | `audit-vibecode.py` | VIB-01–VIB-10, VIB-12–VIB-17 (16) | Beta | Checks 16 security items: localStorage tokens, `NEXT_PUBLIC_` / `VITE_` secrets, raw SQL (parsed with Python's AST, so SQL built by concatenation across lines, f-strings, percent formatting and `.format()` is caught), `Math.random` tokens, JWT `alg: none`, views without `security_invoker`, shipped source maps, an exposed `.git`, hardcoded secrets (including secrets split across lines; a warning, so a live key exits 0 without `--strict`), servers bound to `0.0.0.0` (warning), CORS open to every origin together with credentials, `dangerouslySetInnerHTML` fed with a value that is not a constant (warning), debug mode switched on in Python code (warning), a password hashed with a fast hash such as MD5 or SHA-1, and a session cookie set without HttpOnly or Secure. For JavaScript and TypeScript, a shared statement normalizer joins multiline statements first, so VIB-03 and VIB-12 read a query or secret split over lines as one statement; it is not a parser, so aliased or dynamically built constructs can still evade it. Does not check IDOR, prompt injection, price-from-browser, SSRF allowlists or rate limits — those need the manual audit in the skill. |
| `memory-vs-rag-research` | `memory-eval.py` | Baseline runner, no pass/fail checks | Experimental | Runs a deterministic keyword-overlap retrieval baseline over a JSONL fact set and reports three results — answer correctness, source coverage, and joint success — for single- and multi-document questions separately, each with its own denominator. Tokenisation is Unicode-aware (ASCII Latin plus Arabic script and Eastern Arabic numerals, shared with `rag-eval.py` via `scripts/unicode_tokens.py`); no diacritic or Alef normalisation is applied, and matching is exact on tokens as written. Measures the baseline only — it does not implement or score a memory model. The memory model must beat the baseline joint success on both axes on the same set with the same scoring, and report all three results in the same shape. |
| `air-gapped-deployment` | `airgap-check.py` | AIR-01–AIR-05 (5) | Experimental | Lists outbound call sites and the hosts they reach, and flags hosted-model calls on the default path. AIR-05 parses Python files and requires each hosted call to sit inside an `if` whose condition names the opt-in flag — a flag mentioned elsewhere in the file no longer guards the call. JavaScript and TypeScript calls get the same structural guard, and AIR-05 tracks hosted calls through helper functions across the scanned tree — a helper passes only when every call site sits inside an opt-in if; matching is by name, and dynamic dispatch, decorators and re-exports are not tracked. AIR-05 runs even when no local runtime is configured, and `--allow-host` is only the AIR-01 allowlist, never the opt-in — an unguarded hosted call fails with or without a local runtime. Does not prove a system is air-gapped: a call built at runtime, a dependency phoning home, or traffic the patterns miss will not be found. |
| `evals-and-testing` | `eval-check.py` | EVAL-01–EVAL-05 (5) | Experimental | Compares two paired evaluation runs: accuracy per run, McNemar test on the paired outcomes, confidence interval for the difference. A p-value above 0.05 means "not enough evidence", never "no difference". EVAL-S6 checks the skill states the paired counts (b, c) and sample sizes behind its worked p values. Does not judge whether an answer is correct — it trusts the per-row labels it is given. |
| `agent-harness-audit` | `harness-audit.py` | HAR-01–HAR-12 (12) | Experimental | Reports each of the 8 pillars, the three files and prompt-as-code as PRESENT or MISSING, with the path found or what to create. Covers the safety pillars from `agent-harness-safety` too (settings and hooks). Presence is not quality — a present CLAUDE.md can still be wrong. The skill's second lens (is each subsystem minimal, adequate or maximal) is scored by a person; no script judges it. |
| `agent-harness-safety` | `harness-audit.py` (partial) | HAR-07, HAR-08 | Experimental | The settings and hooks pillars only. Deny hooks, per-agent identities, human approval and the audit log still need their own standard. The atomic approval store is a reference implementation in `examples/agent-harness-safety/`, not a checker. The runtime defense is `scripts/pre-tool-guard.py`, a best-effort PreToolUse/BeforeTool hook, not a sandbox: a string-level denylist that blocks destructive shell commands, outbound calls to non-allowlisted hosts and `.env` reads, and writes the denial event the audit credits. It covers the PowerShell forms too (`Remove-Item`/`rm`/`del` with a recurse switch, `Get-Content` on `.env`, `iwr`/`irm`). It fails closed: bad input and a crash in the guard both exit 2. Rule `guard-tamper` blocks writes to the guard itself and to the `.claude`/`.gemini` settings files. Its query-injection check (instruction overrides in English and Arabic, UNION SELECT, tautologies, `--` comment truncation, DROP/DELETE/TRUNCATE/ATTACH, `$(` and shell fragments) runs only on `mcp__*` tools in Claude Code, and on every tool the guard does not know by name in Gemini CLI. A command built at runtime, or a write through a program it does not list, still passes. |
| `rag-quality` | `rag-eval.py` | RAG-01–RAG-08 (8) | Experimental | Computes Recall@k, MRR and Precision@5 and checks citation mechanics — whether citations point at documents actually retrieved, and whether numeric claims carry a citation. RAG-08 checks claim support two ways: a lexical claim-coverage proxy, and an optional NLI hook whose verdicts stand only when a judge-eval.py calibration report vouches for the judge (see `--judge-report`). Tokenisation is Unicode-aware (ASCII Latin plus Arabic script and Eastern Arabic numerals, shared with `memory-eval.py` via `scripts/unicode_tokens.py`); a claim with no extractable content words is skipped and warned about, never counted as passing. Does not judge whether an answer is true or a passage truly relevant — it only has the doc ids it is given. |
| `token-economics-and-caching` | `cost-check.py` | COST-01–COST-06 (6) | Experimental | Recomputes every logged cost from its token counts and prices, aggregates cost by task and model, and checks a claimed saving against the inputs that actually changed. COST-06 prices cache-write tokens at the write rate and fails a caching claim when the write surcharge exceeds the read saving. A passing run means only that the arithmetic checks out against those prices — it does not prove the system is cheap, the saving is real, or the prices are right. Verify the prices against the bill. |
| `data-pipelines` | `pipeline-check.py` | PIP-01–PIP-09 (9) | Experimental | Validates a pipeline run manifest: at least one row and at least one quality check scored, rows written matching rows read minus deduped and quarantined rows within the declared tolerance, and no failed check inside a run marked success. PIP-08 fails a malformed or contradictory supersessions record, PIP-09 warns when recorded supersessions are not covered by rows_quarantined — but the checker cannot detect a supersession the pipeline never records. Reads the manifest, not the data — it cannot catch a wrong transform or a threshold chosen after the run. |
| `safe-deployment` | `deploy-check.py` | DEP-01–DEP-07 (7) | Experimental | Validates a release record: a rollback plan with mechanism and target revision, canary thresholds registered before the deploy started, a migration-safety attestation, a flag inventory with owners and expiries, and a freeze exception with an approver. Checks the record, not the system — a complete record can still be wrong. |
| `load-testing` | `loadtest-check.py` | LOAD-01–LOAD-08 (8) | Experimental | Validates a load-test result file, flat JSON or k6 summary: at least one request recorded, p99 present rather than only a mean, pre-registered thresholds in the file, and error rate and p99 within them. Does not judge whether the load was realistic or the environment production-like. |
| `database-design` | `db-check.py` | DB-01–DB-14 (14) | Experimental | Scans SQL migration files for unsafe patterns: destructive drops, plain CREATE INDEX, ALTER COLUMN TYPE, NOT NULL without a default, CONCURRENTLY inside a transaction, an enum value used in the same transaction that added it, missing transaction wrapper, foreign keys without NOT VALID, renames, constraints that scan the whole table, index work that locks the table, table rewrites and explicit locks, and UPDATE or DELETE with no WHERE; and for one schema fault: a column named after a scanned table (`user_id` beside `users`) with no foreign key. Does not check that a foreign key column has an index. Cannot verify a DROP was preceded by a deprecation or a migration tested against production-sized data. |
| `agent-production` | None (not applicable) | — | None | The skill ships with no script: a script cannot draw the state machine, scope the tools, or judge a handoff. The checks are human checks — open the trace, read the state machine, run the golden tests. |
| `launch-security-checklist` | `launch-gate-check.py` | LGC-01–LGC-09 (9) | Experimental | Validates a launch-gate.json record against the skill: required fields, the 27-item catalogue against the 8 surfaces, waiver reason, risk, approver and expiry date with expired waivers failing, surfaces marked inapplicable instead of passed or waived when absent, the five-step two-tenant denial test, and the launch-night fields — with a field path on every finding. Does not check the product itself, only the record that claims the gate passed. |
| `harness-prompt` | `harness-prompt-lint.py` | HPL-01–HPL-05 (5) | Experimental | Lints checks.md and progress.md against the format the skill requires: the four-column table, pass, fail and unresolved as the only verdicts, evidence on pass rows, the handoff sections in progress.md, and no fenced block past the pre-registered 50-line limit. Fails with file and line. It checks format only — whether the checks themselves are the right ones still needs a human. |
| `harness-prompt` | `harness-orchestrate.py` | ORC-00–ORC-05 (6) | Experimental | Validates a three-agent handoff record against the run rules: planner, generator and evaluator outputs named, the 3-attempt cap, a blocked handoff with objections, attempts, last failing evidence and a human decision, and the whole-run ceiling checked before each sprint and attempt. It checks the record the run left behind — it does not run the agents. |
| `mcp-code-mode` | `mcp-schema-check.py`, `codemode.mjs` | MSC-01–MSC-06 (6) + sandboxed CLI bridge | Experimental | `mcp-schema-check.py` statically checks `./servers/<server>/<tool>.ts` without executing it: name present and matching the file name, non-empty description, inputSchema of type object with a properties object, each read as one plain literal; a field stated twice, a second exported object and a file that is not UTF-8 fail. `codemode.mjs` is the zero-dependency Node bridge (`list`, `search --detail name|description|full`, `pin`/`verify`, `call`, `exec`, `generate`) that enforces SHA-256 schema pins, authorisation parity, sandboxing under sandbox-runtime (API keys stripped from the worker's environment, a time cap and a memory cap on the worker process (under `srt` on Linux the memory cap also counts the child processes the code starts); without `srt`, `--os-sandbox none` runs the code under Node's permission model, and what that blocks and leaves open is listed in the skill and checked by tests 57 to 59 and 89 to 94), count + top-5 preview filtering, and CLI-boundary privacy tokenisation/untokenisation, failing closed with exit 2. |
| `memory-vs-rag-research` | `trial-fixture.json` (no checker script) | — | None | Besides `memory-eval.py`, the knowledge-update trial ships as a fixture with no checker script of its own. The trial runs from the fixture and its test (`test_parametric_fixture.py`), which applies the update and asserts seven triples unchanged, one replaced, and the new triple present. There is no automated check for the paper's scale claims — a billion triples in under 20GB of VRAM is the paper's example, and only a trial on your own graph at your own scale can check it. |
| `rag-patterns` | `rag-route-check.py` | ROUTE-01–ROUTE-06 (6) | Experimental | Validates a routing decision record: the keyword baseline measured, a paired cost and latency table on the same questions, thresholds pre-registered before the run, adoption only when the measured gain clears them. A record that states a key twice is refused (ROUTE-01). It checks the record, not the retrieval — whether the questions are a fair sample still needs a human. |
| `product-ai-architecture` | None (not applicable) | — | None | Layered architecture design needs judgement; no script can verify the layers are right. |
| `real-world-testing` | `examples/real-world-testing/wcag-deslop-check.mjs` | WCAG AA contrast + 17 de-slop checks | Experimental | A Playwright script, not a Python checker: it loads the page in a real browser, checks every visible text element against the WCAG AA contrast thresholds, and runs the automatable half of the 20 de-slop checks against the live DOM, printing pass, fail or manual per check. The three taste checks stay manual by design. The pure logic is unit-tested without a browser. |
| `ship-and-signal` | `examples/ship-and-signal/verify-template.py` | Template, no pass/fail checks of its own | Experimental | A generic verify template, not a checker: it recomputes claims from data files and fails on a zero-claim file, so any user can adopt the 72-claim recomputation pattern. It proves only the claims you wrote — a claim it never checks is a claim it never proves. |
| `incident-response` | None (not applicable) | — | None | Running an incident needs judgement, roles and communication; a script cannot declare severity, assign a commander, write a status update, or decide to roll back. |
| `agent-frameworks` | None (not applicable) | — | None | Choosing a framework needs judgement about requirements, determinism and safety in code; no script can pick the framework for you. |
| `deterministic-agent-harness` | `patch-harness-check.py` | PHC-01–PHC-04 (4) | Experimental | Runs the four required concurrency and crash tests against the standalone reference in `examples/deterministic-agent-harness/` (or a module of your own with `--path`): sequential double-approval, barrier-synchronised parallel approval, mid-persistence kill roll-forward, and post-reservation double-restart. The crashes are injected through hooks, not a real power cut — the skill says so. |
| `system-design-fundamentals` | None (not applicable) | — | None | The skill ships with no script: a script cannot read your traffic, judge whether the bottleneck is the database or the queue, or decide whether a shard key will hotspot. The checks are human checks — measure the bottleneck, run the worked check for the concept you added, and confirm the limits are written down. |
| `otel-genai-tracing` | None (not applicable) | — | None | The skill ships with no script: a script cannot read your backend's exported spans, judge whether a span name matches the conventions, or decide whether a redacted value is really gone. The checks are human checks — export a trace, read the span JSON, run the redaction test. |
| `document-ingestion-and-ocr` | `doc-layout-check.py` | DOC-01–DOC-07 (7) | Experimental | Checks a parsed document's layout against a JSON representation: overlapping blocks, interleaved multi-column order, broken tables (cell overlap, ragged rows, cells outside the table box), uncaptioned figures, and OCR confidence. DOC-03 counts effective columns after row_span and col_span are counted, so a merged header cell is not a ragged row. DOC-04 checks the caption_id link first — a linked caption passes whatever its text says — and the caption pattern accepts Arabic شكل as well as English Figure/Fig. It checks the parse, not the document — whether the extractor itself is right still needs a document you built yourself. |
| `prompt-compilation-and-post-training` | None (not applicable) | — | None | The skill ships with no script: a script cannot tell whether a behaviour can be written as words, whether a verifier is truly deterministic, or whether a high scorer is actually good. The checks are human checks — read the outputs, run the frozen sets, and climb one rung at a time. |
| `judge-calibration` | `judge-eval.py` | JUDGE-01–JUDGE-07 (7) | Experimental | Calibrates an automated judge on a human-labelled split: Cohen's kappa against humans, position-bias flip rate, verbosity bias and self-enhancement bias (a positive gap means the judge agrees less with humans on its own model's picks), with pre-registered thresholds and a JSON report. It calibrates the judge — it does not judge whether the human labels are right. |
| `workload-authorization-grants` | None (not applicable) | — | None | The skill ships with no script: grant validation runs inside your authorization server and its JWT library, and a script here could check only a copy of the rules. The checks are tests you run against your own server — the discovery metadata check, the negative-grant suite, the no-refresh-token check and, for a Claude Tag gateway, the Control subject test. |
| `executable-decision-graphs` | None (not applicable) | — | None | The skill ships with no script: the substitution logic lives in your harness. The checks are the certificate audit (six fields per omitted callback), the fallback test on a failing step, and the whole-task token ledger compared with the baseline on the same tasks, plus the reference repository's own demos. |
| `unhobbling-agent-harnesses` | None (not applicable) | — | None | The skill ships with no script: the audits are the claude-api skill's `/claude-api harness-audit` and `/claude-api prompt-audit` and Claude Code's `/doctor prompt-audit`, and the proof is a paired before-and-after run, compared with `eval-check.py` from evals-and-testing. Whether a rule still earns its place needs a person reading the result. |
| `recursive-improvement-loop` | `recursive-improvement-check.py` | RIL-01–RIL-06 (6) | Experimental | Validates a recursive self-grading harness improvement loop run record (grounded in Harness²): frozen disjoint editing/selection/holdout splits with 64-hex SHA-256, deterministic patches restricted to the declared editable surface (rejecting path escapes and reserved runner scripts), reversible staging distinct from the live harness with base snapshot hashes, winner-only promotion strictly beating the incumbent on the full selection set (the incumbent carries over between rounds, and round numbers run 1, 2, 3 in order), no grader-verdict leakage markers plus budget ceiling, and untouched holdout evaluation. Checks the run record, not live execution — it cannot prove that network egress to Hugging Face or GitHub was blocked or that the grading rubric is unbiased. |
| `terse-agent-chat` | `terse-chat-check.py` | TAC-01–TAC-09 (9) | Experimental | Validates a terse-agent-chat session record: structured working-mode bullets with no filler or verbose prose (`TAC-01`), zero dropped decisions/blockers/approval numbers (`TAC-02`), exact verified numbers without silent rounding (`TAC-03`), monotonic intact working-turn IDs (`TAC-04`), an explainer only when a deliverable was requested, complete in end mode (`TAC-05`), recomputed before/after line and word counts (`TAC-06`), a delta handoff of four typed fields (`TAC-07`), targeted file reads (`TAC-08`), and bulky output kept out of the chat (`TAC-09`). It reads a record the agent writes about itself and works from closed word lists, so exit 0 means no listed breach was found, not that the chat was terse. Fails closed with exit 2 and POSIX paths. |
| `how-to-build-a-skill` | `skill-build-check.py` | SBC-01–SBC-13 (13) | Experimental | Checks one skill folder, or every skill and the shared files of the repo with `--all`, against the repo's build standard: folder structure (`SBC-01`), forbidden figures in every text file the skill ships or names, read through digits, number words, thousands separators and line breaks (`SBC-02`), restricted figures quoted with their required words (`SBC-03`), a source type on the same line as every token or cost figure (`SBC-04`), provenance in `SOURCES.md` (`SBC-05`), docs that match the code (`SBC-06`), a checker that can fail (`SBC-07`), no crash on non-ASCII input under a cp1252 console (`SBC-08`), Windows portability rules (`SBC-09`), a test for every script and, with `--base`, for every change (`SBC-10`), a stated licence for every linked repo and installed package (`SBC-11`), an install proof (`SBC-12`) and the token rules (`SBC-13`). A part that cannot run is reported as not run, never as passed: that covers a skill with no Python script to probe and a script in another language. A file that cannot be read and a folder that is a link fail; the folders `.git`, `node_modules` and `__pycache__` are named as not read. A probed script that hangs, floods its output or fails its own `--self-test` fails. Probes get a short list of environment variables and their own process group, which is hygiene and not a sandbox. Off Windows the console is simulated, which is not a Windows run. It does not open links, so it cannot tell whether a source says what the skill says. |

## Test suites

Every standard has a regression suite in `scripts/tests/`. Run them all
from the repo root with `python -m unittest discover -s scripts/tests
-v` (`python3` on macOS and Linux if `python` is missing). CI runs the
same command on Linux and on Windows on every push and pull request.

- `test_audit_vibecode.py` — 82 tests for `audit-vibecode.py`.
- `test_memory_eval.py` — 49 tests for `memory-eval.py`.
- `test_rag_eval.py` — 45 tests for `rag-eval.py`.
- `test_eval_check.py` — 42 tests for `eval-check.py`.
- `test_harness_audit.py` — 72 tests for `harness-audit.py`.
- `test_airgap_check.py` — 81 tests for `airgap-check.py`.
- `test_cost_check.py` — 67 tests for `cost-check.py`.
- `test_parametric_fixture.py` — 6 tests for the memory-vs-rag-research trial fixture.
- `test_pipeline_check.py` — 32 tests for `pipeline-check.py`.
- `test_deploy_check.py` — 28 tests for `deploy-check.py`.
- `test_loadtest_check.py` — 25 tests for `loadtest-check.py`.
- `test_db_check.py` — 46 tests for `db-check.py`, including its `--self-test`.
- `test_db_waivers_example.py` — 3 tests that `scripts/db-waivers.example.json` holds only complete DB waivers, that it waives the DB-02 finding of the migration file it names under `--strict`, and that database-design names it and its install carries it.
- `test_rag_route_check.py` — 21 tests for `rag-route-check.py`.
- `test_doc_layout_check.py` — 30 tests for `doc-layout-check.py`.
- `test_patch_harness_check.py` — 30 tests for `patch-harness-check.py`.
- `test_approval_store.py` — 10 tests for the `approval_store.py` reference implementation in `examples/agent-harness-safety/`.
- `test_harness_orchestrate.py` — 22 tests for `harness-orchestrate.py`.
- `test_harness_prompt_lint.py` — 16 tests for `harness-prompt-lint.py`.
- `test_mcp_schema_check.py` — 18 tests for `mcp-schema-check.py`.
- `test_judge_eval.py` — 25 tests for `judge-eval.py`.
- `test_launch_gate_check.py` — 33 tests for `launch-gate-check.py`.
- `test_verify_template.py` — 28 tests for the `verify-template.py` template in `examples/ship-and-signal/`.
- `test_js_statements.py` — 28 tests for the shared `js_statements.py` statement normalizer.
- `test_pre_tool_guard.py` — 117 tests for the `pre-tool-guard.py` runtime hook, 10 of them expected failures that pin eight groups of its known gaps and two known false blocks.
- `test_pre_tool_guard_fields.py` — 49 tests for how `pre-tool-guard.py` judges a tool it does not know by name: its command, URL and path fields, and the query-injection check on MCP tools.
- `test_pre_tool_guard_widen.py` — 20 tests for the deletes, wrappers, downloaders, `.env` printers, guard-file writes and spellings `pre-tool-guard.py` blocks, each paired with an ordinary command that passes.
- `test_pre_tool_guard_allow.py` — 4 tests that ordinary agent calls (git, npm, test runs, file edits, fetches to an allowlisted host) pass `pre-tool-guard.py`.
- `test_documented_counts.py` — 11 tests pinning the counts in this file to the collected suite, and the skill count, skill lists and version across README.md, this file, prompts/build-a-system.md, CHANGELOG.md and VERSION.
- `test_launch_fastapi_example.py` — 20 tests for the `app_after.py` FastAPI example in `examples/launch-security-checklist-fastapi/` (run under stubbed `fastapi`/`pydantic` modules).
- `test_install.py` — 50 tests for `install.py` (the skill installer) and its `install.sh` wrapper.
- `test_skill_structure.py` — 11 tests checking every skill folder: frontmatter, names and descriptions matching `skill.yaml`, and bundled-file paths written as `${CLAUDE_SKILL_DIR}/...`.
- `test_verify_claims.py` — 20 tests for `rag-quality/scripts/verify_claims.py`.
- `test_pre_tool_guard_hook.py` — 50 tests running the `pre-tool-guard.py` hook end to end on real hook payloads.
- `test_wcag_deslop_check.py` — 5 tests that `wcag-deslop-check.mjs` in `examples/real-world-testing/` runs when Node starts it, from the repo, an installed copy, a folder whose name needs URL escaping and a linked folder, and runs nothing when imported (skipped without `node` on PATH).
- `test_recursive_improvement_check.py` — 16 tests for `recursive-improvement-check.py`, covering RIL-01 through RIL-06, `--json`, `--strict`, `--self-test`, fail-closed exit 2 on missing/malformed/deep JSON, Windows backslash normalisation, and cross-directory execution.
- `test_console_utf8.py` — 2 tests running all 24 CLI scripts under `PYTHONIOENCODING=cp1252` with non-ASCII Unicode input and verifying dedicated exit code 3 on unexpected crashes.
- `test_pre_tool_guard_destructive.py` — 8 tests for the destructive commands `pre-tool-guard.py` blocks beyond the first round, each paired with an ordinary command that passes.
- `test_r3_regressions.py` — 28 tests, one per behaviour fix from the round 3 review of the security, deployment, database, pipeline and load checkers.
- `test_r3_regressions_b.py` — 13 tests, one per behaviour fix from the round 3 review of `rag-eval.py`, `rag-route-check.py`, `doc-layout-check.py`, `memory-eval.py` and the shared tokeniser.
- `test_skill_gates.py` — 10 tests for `.github/skill-gates-compare.py`, the known-failures list and the workflow text of the three quality gates (the three outside tools and GitHub Actions are not run by the suite).
- `test_codemode_bridge.py` — 2 tests wrapping `codemode.test.mjs` (122 unified functional + security Node tests covering progressive search, mandatory pins, policy tightening, refusal of unknown keys, wrongly typed `authPolicy` values and a non-JSON `servers/.servers.json`, the type check of each `mcpServers` entry, strict reading of the two home configs, the config check in `generate`, path traversal + live generate skip, gitleaks + Unicode + Luhn + base64 tokeniser, delta-RSS memory cap on the worker + process-group kill, fail-closed `srt` isolation, sixth-row retrieval, polling deadline, and three proofs of what `--os-sandbox none` now denies under Node's permission model: a file read (a key in another process's environment included), a child process, and a file write, worker thread or native binding; and the choice of the `srt` scratch folder with `CODEMODE_TMPDIR`; 5 of the 122 need `srt` and are skipped without it: tests 14, 24 and 112 to 114, which show by a real run on Linux what `srt` does to `/proc`, to a detached child and to a child's memory) and running `mcp-schema-check.py` on `./servers/`.
- `test_terse_chat_check.py` — 13 tests for `terse-chat-check.py`, covering TAC-01 through TAC-06, `--measure`, `--json`, `--self-test`, fail-closed exit 2, preservation of decisions/blockers/numbers, and end-mode demo artifact validation.
- `test_r4_regressions_a.py` — 20 tests, one per behaviour fix from the round 4 review of `pre-tool-guard.py` (SQL clients inside a container, namespace deletes, a WHERE on the next line), `launch-gate-check.py` (plain-result reading of observed results) and `deploy-check.py` (whole-number sample sizes, waivers that cannot hide an unreadable record).
- `test_r4_regressions_b.py` — 47 tests, one per behaviour fix from the round 4 review of `audit-vibecode.py` and `airgap-check.py` (SQL shapes, unusual line breaks), `memory-eval.py` (one negation rule for scoring and placement) and `terse-chat-check.py` (fail-closed input errors, Windows console output, fenced blocks, listed filler, opt-in explainer).
- `test_skill_build_check.py` — 227 tests for `skill-build-check.py`: a throwaway fixture repo with one failing and one passing case per rule of SBC-01 through SBC-13, a table of 197 rewordings of the forbidden figures that must be caught, 79 harmless lines that must pass, the 18 rewordings that are known to slip and the 7 lines known to raise a false alarm, every kind of shipped file, unreadable and oversized input, linked folders and paths that leave the skill folder, folders that are named as not read, input built to make a pattern slow, a file in the checker's folder named like a standard module, scripts that hang, flood their output, fail their own self-test or leave a child process running, one failing and one passing line per restricted figure, a test that the caller's other environment variables do not reach a skill's script, the command line (`--json`, `--strict`, `--only`, `--no-run`, `--base`, `--probe-timeout`, `--list-forbidden`, `--output`, `--self-test`, exit 2 with one line on bad input), and repo tests that the new skill passes its own standard, that no skill or shared file holds a forbidden figure, that the forbidden-figures reference equals the checker's own listing, and a ratchet on unlabelled figure lines in older skills.
- `test_r5_fail_closed.py` — 9 tests for the round 5 fail-closed fix: `airgap-check.py`, `audit-vibecode.py` and `db-check.py` exit 2 on a folder where no file was read (empty, wrong file types, UTF-16, random bytes, NUL bytes), `rag-eval.py` exits 2 on a file with no record, and an unreadable file beside readable ones is counted and stops the run with exit 2 (changed in round 9; before that it failed only `--strict`).
- `test_r5_unreadable_bytes.py` — 3 tests that `doc-layout-check.py`, `judge-eval.py` and `rag-eval.py` answer non-UTF-8 input with one plain line and their documented exit code, never an internal error, and that `examples/harness-anatomy/minimum_viable_harness.py` names UTF-8 on every text read and write.
- `test_r5_guard_containers.py` — 13 tests for the container and volume commands `pre-tool-guard.py` now blocks (compose down with volumes, volume rm and prune, system prune with volumes, podman system reset, rm -v, database drops through a container, kubectl delete of a pvc or pv), each family beside harmless look-alikes that must stay allowed.
- `test_r5_docs_licences_install.py` — 10 tests that the vibecode-security docs name only check ids `audit-vibecode.py` has, that each repository and package a skill points at has a SOURCES.md entry stating its licence, and that every installed skill whose script names `scripts/waivers.example.json` in `--help` carries that file.
- `test_r6_no_pycache_in_install.py` — 8 tests that a script run from an installed skill leaves no `__pycache__` folder there: every installed Python script is started with `--help` and with `--self-test`, the guard gets a real hook call, `patch-harness-check.py` runs its four checks and two scanners read a small project, each with `PYTHONDONTWRITEBYTECODE` and `PYTHONPYCACHEPREFIX` taken out of the environment; and every shipped script that loads another Python file sets `sys.dont_write_bytecode = True` before the first load.
- `test_r7_pins_install.py` — 8 tests that `install.py` ships the `mcp-code-mode` reference catalogue with its pin file: `servers/.pins.json` and every pinned file are in the installed copy and equal the repo's byte for byte, `verify` with no `--root` passes there, a changed tool file is refused by `verify` and by `call` with `HASH_DRIFT`, an unchanged install gets past the pin check, and no other skill brings the catalogue along. The four tests that start the bridge need Node and are skipped without it.
- `test_r9_partly_unreadable.py` — 10 tests for the round 9 rule on a partly unreadable scan: `airgap-check.py`, `audit-vibecode.py` and `db-check.py` exit 2 with one line on stderr in every mode (plain, `--strict`, `--json`, both) when they read some files and could not read others (UTF-16, random bytes, a NUL, a broken link, a link that leaves the folder, more than five such paths), still print the report and a real finding from the files they read, and behave as before on a folder they read in full.
- `test_max_ci.py` — 12 tests reading the two workflow files, the known-failures list and four skill wordings as text: no action that targets Node 20, `actions/setup-node` with package caching off, the list row by row, and the wordings SkillSpector 2.13.8 misread. They do not run GitHub Actions or the gate tools.
- `test_max_gA_airgap.py` — 22 tests from the max test for `airgap-check.py`; classes named `...Guard` were already green.
- `test_max_gA_audit.py` — 30 tests from the max test for `audit-vibecode.py`; classes named `...Guard` were already green.
- `test_max_gA_examples.py` — 5 tests that the TypeScript approval store demo in `examples/agent-harness-safety/` runs from a folder whose name has a space or a non-ASCII letter (the run tests skip where `node` cannot run a `.ts` file).
- `test_max_gA_guard.py` — 21 tests from the max test for `pre-tool-guard.py`, each deny form beside the nearest ordinary command that must pass.
- `test_max_gA_launch.py` — 25 tests from the max test for `launch-gate-check.py`.
- `test_max_gB.py` — 140 tests from the max test for `cost-check.py`, `deploy-check.py`, `db-check.py` (DB-09 to DB-13 among them), `pipeline-check.py` and `loadtest-check.py`.
- `test_max_gC_evals.py` — 44 tests from the max test for `eval-check.py`, `judge-eval.py`, `rag-eval.py` and `rag-quality/scripts/verify_claims.py`.
- `test_max_gC_layout_route_memory.py` — 44 tests from the max test for `rag-route-check.py`, `doc-layout-check.py` and `memory-eval.py`.
- `test_max_gD.py` — 149 tests from the max test for `terse-chat-check.py` (TAC-07 to TAC-09 among them), `harness-audit.py`, `harness-prompt-lint.py`, `harness-orchestrate.py`, `recursive-improvement-check.py`, `patch-harness-check.py` and the deterministic-agent-harness reference stores.
- `test_max_gE.py` — 29 tests from the max test for `skill-build-check.py`: planted faults the checker let through, and guards beside them.
- `test_max_gE_msc.py` — 19 tests from the max test for `mcp-schema-check.py`: a commented-out export, a value built from parts, a field stated twice, a second exported object and a file that is not UTF-8.
- `test_max_gF.py` — 35 tests that pin document facts of the eight skills with no checker script: hand-offs, source-type labels on figure lines, claims against SOURCES.md.
- `test_max_gG.py` — 32 tests from the max test for `examples/ship-and-signal/verify-template.py`.
- `test_max_gG_docs.py` — 9 tests of README.md, this file, SOURCES.md and `docs/` against the code: links, the skills table, the check-id count of every index row, the installer paragraph, the adaptation guide.
- `test_max_gG_gates.py` — 17 tests for `.github/skill-gates-compare.py` on known-failures files with a byte order mark, UTF-16, bytes that are not UTF-8, a form feed inside a comment and a very long bad line.
- `test_max_gG_install.py` — 35 tests for `install.py` and `install.sh`: a target inside the repo's own source folders is refused, and `--dry-run` ends the way the real run would.
- `test_max_gG_wcag.py` — 21 tests running `wcag-deslop-check.mjs` end to end against a stand-in `playwright` package (a small fake DOM, not Chromium).
- `test_max_jobA.py` — 32 tests from the real FastAPI + React job of the max test: faults that `db-check.py`, `loadtest-check.py`, `launch-gate-check.py`, the safe-deployment reference and `verify-template.py` showed on the app's real artefacts.
- `test_max_jobP.py` — 25 tests from the real blending-pipeline job of the max test: faults that `pipeline-check.py` and `audit-vibecode.py` (VIB-10) showed on the pipeline's real artefacts.
- `test_max_w1.py` — 34 tests for `audit-vibecode.py`: the five checks VIB-13 to VIB-17 on planted faults and on honest code, their documentation, the line that says warnings do not fail the run, a whole static query inside generated code (VIB-03) and a host set through the environment (VIB-10). Its cases live in `test_max_w1_cases.py`, a data module with no tests.
- `test_max_w1_airgap.py` — 46 tests for `airgap-check.py`: a byte order mark on a Python file, keys under quoted names and environment writes, stand-in keys for a local server, a URL built from a name and a path, a host filled in at run time, a hosted URL held in a name the call cannot resolve, lock-file hosts listed once, the scan time on many functions, and every finding id explained in the skill.
- `test_max_w1_guard.py` — 7 tests for `pre-tool-guard.py`: a cloud or platform delete behind an option that takes its value as the next word (`gcloud --project shop sql instances delete main-db`), beside the reads and lists that must pass.
- `test_max_w2.py` — 47 tests from the second pass of the max test over `db-check.py`, `deploy-check.py`, `cost-check.py`, `loadtest-check.py` and `pipeline-check.py`: DB-14 (pointer column with no foreign key), DB-13 with a WHERE only in a subquery, no DB-01, DB-02 or DB-08 on a table the same file creates, a remediation in `--json` for DB-09 to DB-13, a 400-digit minimum sample, a negative, boolean or unknown price key, a JSON key given twice, and that the skill files name every check id and flag.
- `test_max_w3.py` — 35 tests from the second pass of the max test: an id of spaces only in `eval-check.py`; a key stated twice, integer and string copies of one id and a line nested too deeply in `judge-eval.py`; a key stated twice, a numeric claim with an empty cited list and `--strict` with a skipped NLI hook in `rag-eval.py`; a column named twice and a boolean tolerance in `verify_claims.py`; `--show-misses` below 0 in `memory-eval.py`; quoted keys in `mcp-schema-check.py` and `codemode.mjs`; and in the bridge the doubled error code, `--args` that is not an object, `--code` with `--file`, and code that returns no value (`NO_RESULT`).
- `test_max_w4.py` — 59 tests from the second pass of the max test for `terse-chat-check.py`, `harness-audit.py`, `harness-orchestrate.py`, `harness-prompt-lint.py`, `recursive-improvement-check.py`, `patch-harness-check.py` and three skill documents; 20 are guards.
- `test_p97_fx_dep03_waiver.py` — 4 tests that a deploy-check waiver hides only the finding it names: an unnamed DEP-03 waiver matching two findings waives none, and `"finding"` limits it to the one whose message holds that text.
- `test_p97_fx_lgc08_privacy_waiver.py` — 4 tests that a waived privacy-policy item no longer needs `launch_night.privacy_policy_live`, while a passed one still does and an expired waiver still fails.
- `test_p97_fx_lgc09_failed_status.py` — 3 tests that an unknown launch-gate item whose status is not passed, waived or inapplicable (e.g. `failed`) fails LGC-04 without `--strict`, while an unknown passed item stays a warning.
- `test_p97_fx_orch_status_conflicts.py` — 4 tests that harness-orchestrate rejects a blocked sprint whose last attempt passed and a passed sprint that carries a handoff (ORC-05).
- `test_p97_fx_vib01_inline_html.py` — 3 tests that inline `<script>` bodies of `.html`/`.htm` files are scanned with HTML line numbers, and markup, `src=` and JSON script blocks are not.
- `test_p97_fx_vib10_argparse.py` — 4 tests that VIB-10 reads an argparse host/bind option with `default="0.0.0.0"`, and not a loopback default or an allowlist option.
- `test_p97_fx_vib12_fetch_credentials.py` — 3 tests that fetch `credentials: "same-origin"`/`"include"`/`"omit"` is not reported as a hardcoded secret, while a real secret under that key still is.
- `test_p97_fx_vib17_set_cookie_var.py` — 4 tests that VIB-17 reads a Set-Cookie value built in a variable of the same function and sent with `send_header`, and not a flagged, csrf or other-function value.
- `test_p97_g1_airgap.py` — 5 tests for `airgap-check.py`: a URL host written with a fullwidth, ideographic or halfwidth full stop, or with fullwidth letters, is read as IDNA reads it (`api.openai．com` is `api.openai.com`, AIR-01), a fullwidth `localhost` is local, and text in another script straight after a hosted URL does not hide it.
- `test_p97_g1_launch.py` — 2 tests for `launch-gate-check.py`: a placeholder in fullwidth letters (`ＴＢＤ`, `ｎ／ａ`, `ＴＯＤＯ：`) is still a placeholder, and real text in any script is not.
- `test_p97_g1_sbc.py` — 2 tests for `skill-build-check.py` SBC-12: a doc command that runs `scripts/x.py` without `${CLAUDE_SKILL_DIR}/` fails even when another line names the same file with the prefix.
- `test_p97_g1_vibecode.py` — 7 tests for `audit-vibecode.py`: VIB-17 reads `document.cookie = "session=..."` (plain, concatenated and template forms) and leaves consent, CSRF and theme cookies alone; VIB-15 and VIB-17 judge a development class by the words of its name, so `DeviceSyncConfig`, `LocaleSettings` and `ContestConfig` are not development classes while `DevelopmentConfig`, `DevConfig`, `LocalSettings` and `TestingConfig` still are.
- `test_p97_g2_db_default_null.py` — 4 tests that DB-04 treats `DEFAULT NULL`, `DEFAULT NULL::type` and `DEFAULT (NULL)` as no default, and still passes real defaults.
- `test_p97_g2_db_lexer.py` — 5 tests that `db-check.py` does not let quoted text hide a statement: a DROP TABLE after an E'' string with a backslash-escaped quote, after a string holding `--`, or after one holding `/*` fails DB-01; the same words inside strings and comments stay clean.
- `test_p97_g2_identity.py` — 10 tests that `pipeline-check.py` and `deploy-check.py` refuse a name of only invisible characters and an unexpanded template (`{{ ds }}`, `${RUN_ID}`, `${RELEASE_VERSION}`), and treat check names, flag keys and supersession ids that differ only by spaces or a zero-width space as the same.
- `test_p97_g2_load_error_gate.py` — 3 tests that LOAD-04 compares the higher of the error count and the stated error rate with the maximum, in flat and k6 files, also when the two agree within the 0.0005 band.
- `test_p97_g2_vt_env.py` — 3 tests that `verify-template.py` refuses echo or true run through env, and still runs a real program behind env.
- `test_p97_g3_doc_band.py` — 2 tests that DOC-02 catches columns interleaved around a full-width block (a footer read between two columns) and still lets columns restart under one.
- `test_p97_g3_doc_playbooks.py` — 3 tests for the otel span-status rule, the McNemar requirement for a climb in prompt-compilation-and-post-training, and the source label of the 30-day trace retention figure.
- `test_p97_g3_judge_selfpref.py` — 3 tests that JUDGE-04 fails a judge favouring its own model and passes one favouring the rival (the gap is other-pick agreement minus own-pick agreement).
- `test_p97_g3_memory_unicode_minus.py` — 3 tests that `memory-eval.py` reads the minus sign U+2212 as a sign.
- `test_p97_g3_rag_arabic_decimal.py` — 3 tests that `rag-eval.py` reads the Arabic decimal and thousands separators (٫ ٬) as numbers in RAG-08.
- `test_p97_g3_route_dupkeys.py` — 2 tests that `rag-route-check.py` refuses a record stating a key twice (ROUTE-01).
- `test_p97_g4_audit_allow_echo.py` — 5 tests that `harness-audit.py` reads an explicit allow decision as no denial (HAR-08) and an echo-only npm test as no check (HAR-11).
- `test_p97_g4_orch_placeholders.py` — 3 tests that `harness-orchestrate.py` refuses evidence promised for later and full-width placeholders.
- `test_p97_g4_ril_incumbent.py` — 4 tests that `recursive-improvement-check.py` carries the promoted incumbent across rounds and requires round numbers 1, 2, 3 in order.
- `test_p97_g4_terse_numbers.py` — 4 tests that `terse-chat-check.py` finds required numbers and exact values only as whole numbers (`213 passed` is not in `1213 passed`, `0.874` is not in `10.874`).
- `test_p97_g4_terse_reads_percent.py` — 7 tests that TAC-08 compares normalised read paths (`./a`, `a\b`), and TAC-03 reads `percent` as a percentage and `less than` as no saving.
- `test_p97_g4_wag_skew.py` — 2 tests that workload-authorization-grants states the Managed Agents clock skew in its time check.
- `test_skillspector_wording_airgap.py` — 5 tests that `airgap-check.py` reads the same dotenv file names as before its reworded `is_env_file` (the old body is kept in the test and compared over every short name and 100,000 random ones) and that the reference's config-file example is still reported as AIR-01.
- `test_skillspector_wording_vibecode.py` — 5 tests that `audit-vibecode.py` reads the same dotenv file names as before its reworded `is_env_file`, compared the same way, that VIB-09 and `is_code_file` give the old answers, and that the reworded docstring still states the dotenv rule and the PyJWT verify keyword.

2738 tests in total. A suite proves what its standard catches and what it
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

The eighteen checkers follow the same conventions:

- A positional path is the thing to audit: `python3 scripts/<name>.py
  /path/to/your/app`.
- `--json` prints findings as JSON instead of text.
- `--strict` (on checkers that emit warnings) makes warnings fail the run as well as failures; it does not decide what happens to unreadable paths: on file-tree scanners (`audit-vibecode.py`, `airgap-check.py`, `db-check.py`) an unreadable path stops the run with exit 2 with or without it. Checkers that emit only failures (`patch-harness-check.py`, `harness-orchestrate.py`, `harness-prompt-lint.py`, `mcp-schema-check.py`) do not take `--strict`.
- `--no-evidence` (audit-vibecode.py and airgap-check.py only) strips
  evidence excerpts from text and JSON output, for sharing findings by
  rule, file, line, and field name alone; excerpts may hold unrelated
  private data.
- Exit code 0 means no failing check; 1 means at least one check failed.
  Without `--strict`, warnings alone do not fail the run. Exit code 2
  means the input could not be used (missing, unreadable or malformed),
  on the checkers that fail closed. Exit code 3 means the script itself
  crashed on an unexpected error: treat it as "not checked", never as a
  pass or as an ordinary finding.
- File-tree scanners (`audit-vibecode.py`, `airgap-check.py`, `db-check.py`, `harness-prompt-lint.py`) report how many files they scanned and any unreadable paths; a file that is not UTF-8 text counts as unreadable, and `audit-vibecode.py`, `airgap-check.py` and `db-check.py` exit 2 with one line when they read no file at all, because nothing was checked, and exit 2 when they read some files but not all: they print the report for the files they read, then one line on stderr that names the unreadable paths, and give no verdict, even when that report has failures; single-record JSON checkers report the record checked and its item/field counts.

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

A finding is waived when its check id matches, the waiver's file equals
the finding's path relative to the scanned folder (a `\` in the waiver
is read as `/`), and today is on or before the expiry date. A waiver with an empty `file` is
skipped with a warning. Waived findings print as `WAIVED` (severity `WAIVED` in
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
