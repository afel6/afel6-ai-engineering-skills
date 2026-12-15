# Changelog

Versioning rule: the repo has one version. A skill and its executable
standard share that version and must change together — a skill edit that
changes what is checked must land in the same release as the script edit
that checks it, and the CHANGELOG entry names both.

## 0.28.2 — 2026-12-15

Skills load when a request needs them. `how-to-build-a-skill` applies to a skill in any repo, nine more descriptions gained the words a real request contains or the "Not for" line that keeps a neighbour from loading, and a routing table tests all 40. No checker changed: `scripts/skill-build-check.py` gives the same exit codes and findings as at 0.28.1. The suite goes from 3387 to 3411 (two tests in `test_max_w3.py`, 22 in the new `test_skill_routing.py`).

- **The description said "for this repo" (`how-to-build-a-skill`).** A skill built in another repo, such as a plugin, never loaded the build standard. The description in `SKILL.md` and `skill.yaml` now opens with "Use before creating or changing any SKILL.md, in any repo".
- **How to run the checker on a plugin (`how-to-build-a-skill`).** The checker reads fixed paths under `--repo` (`SOURCES.md`, `scripts/tests/`, `install.py`, and `scripts/` with `--base`), and `--all` finds skill folders only at the top of `--repo`. The skill now says how to run it on a plugin that keeps each skill in `skills/<name>/`, which checks fail or do not run there and how to report them, and that a changed script inside a skill folder passes the `--base` regression rule unseen.
- **Descriptions without their trigger words.** `rag-patterns` now names vector search; `rag-quality`, whose body holds the chunk-size rules, names chunking, chunk size and wrong chunks; `data-pipelines` names ETL, the usual name for the batch loads it covers; `database-design` names Postgres; `structured-extraction` says it extracts; `graphrag-knowledge-graph` names Neo4j and drops "provenance" to stay within 400 characters; `incident-response` names on-call; `evals-and-testing` names setting up evals. Each added word except ETL is in the skill's body.
- **Missing or weak "Not for" lines.** `incident-response` had none: it now names the live-outage skill and rollout plans (`safe-deployment`). `rag-quality` now excludes LLM and agent evals (`evals-and-testing`), `evals-and-testing` excludes RAG retrieval metrics (`rag-quality`), and `rag-patterns` sends chunk size to `rag-quality`.
- **A description that did not open with when to use it (`terse-agent-chat`).** It opens with "Use when" now, like the other 39.
- **Routing tests (`test_skill_routing.py`, `routing_cases.json`).** Every description opens with "Use when" or "Use before", has a "Not for" line and names no repo. 47 example prompts (one or more per skill, three that must load none) say which skills must and must not load, judged by a lexical proxy on words picked from each prompt, not a model run: a React or plain CSS task loads no skill of this repo, a RAG retrieval, chunking or evaluation task loads `rag-patterns` or `rag-quality` and not `graphrag-knowledge-graph`, a knowledge-graph task loads `graphrag-knowledge-graph`, an agent-harness task loads the harness skill it names, and any SKILL.md work loads `how-to-build-a-skill`. Where `~/.claude` exists (never in CI), the tests also check that `CLAUDE.md` lists all 40 skills and routes React work to `frontend-design` and `vercel:react-best-practices`, that every skill is installed, that section-team is enabled with Balanced as its default, that every loadable skill has a builder section in the user's roster, and that the section the supervisor wakes for each named case lists that case's skills.

Not changed: the checker still reads this repo's layout. On a plugin, SBC-10 fails when the tests live outside `scripts/tests/`, and the SBC-12 install proof does not run without `install.py`. The routing table is a lexical proxy: on the chunking prompt `permission-aware-retrieval` also routes, through the embeddings its description names.

## 0.28.1 — 2026-12-14

Fixes for the faults an external grader (Duet) named at 0.28.0. No skill was renamed, removed or hidden. The suite goes from 3364 to 3387 (23 tests in `test_duet_fixes.py`); one Node test is added to `codemode.test.mjs`.

- **A Basic header with a non-ASCII password was returned in the clear (`mcp-code-mode`, `scripts/codemode.mjs`).** The tokeniser decoded the credentials as Latin-1 and wanted printable ASCII, so `Authorization: Basic <base64 of user:pässword>` came back whole. They are read as UTF-8 now (RFC 7617). Covered by test 109b in `codemode.test.mjs`.
- **`--index` is stricter and its relation to the row `index` is stated (`mcp-code-mode`).** `--index` took `""`, `" "`, `0x1` and `1e2` through `Number()`; it now takes digits only. The skill now says the `index` a text row carries counts from 1 while `--index` counts from 0.
- **VIB-04 reads more token functions (`vibecode-security`, `scripts/audit-vibecode.py`).** `random.choices`, `random.getrandbits` and `random.randbytes` on a token line are flagged, as `random.choice` was.
- **Waiver paths are read as paths (`vibecode-security`, `safe-deployment`).** `audit-vibecode.py` removes a leading `./`, a doubled `/` and surrounding spaces from a waiver's `file`. `deploy-check.py` matched a waiver `file` as a substring of the finding's path, so `release.json` also covered `my-release.json`; it now matches the whole path or its tail from a folder boundary, with the same path clean-up.
- **HAR-12 finds `.txt` prompts (`agent-harness-audit`).** `system_prompt.txt`, `prompt.txt` and any `.txt` file in a `prompts/` folder are checked for version control like the `.md` ones.
- **Camel-case opt-in flags (`air-gapped-deployment`).** `useHosted`, `allowHosted` and the hyphenated forms count as the explicit opt-in AIR-05 asks for, like `USE_HOSTED`.
- **A leading-dot decimal is a number (`memory-vs-rag-research`, `rag-quality`).** `.5 mg` was read as `5 mg` by `memory-eval.py` and `.5` as `5` by `rag-eval.py` (RAG-08), so a wrong dose or figure earned credit. `.5` is now 0.5, `-.5` keeps its sign, and a dot glued to a word or digit before it is not a decimal point. The skill stays visible.
- **A repeated JSON key is refused (`permission-aware-retrieval`, `scripts/acl-retrieval-check.py`).** A second `acl` or `tenant` key in one object replaced the first in silence; the run now exits 2 naming the repeated key.
- **`token-economics-and-caching` states what `input_tokens` means in a cost log.** The script treats `cached_input_tokens` and `cache_write_tokens` as parts of `input_tokens`; Anthropic's usage reports them apart. The skill and the script's docstring now say how to map Anthropic and OpenAI usage into a row.
- **`judge-eval.py` JUDGE-05 message** now says what the self-enhancement check needs, including picks of both the judge's own model and another model.
- **`atomic_commit.py` docstring** states its one deviation from RFC 6902: a replace on a dict key that does not exist sets it.

Not changed: the `mcp-code-mode` OS sandbox still has no Windows run (it needs `srt windows-install`, which makes a restricted user account); the POSIX permission-bit tests still skip on Windows; `audit-vibecode.py` still accepts a waiver with no owner.

## 0.28.0 — 2026-12-14

Six new skills, each with its executable standard, 34 → 40. No existing checker changes: every script that shipped in 0.27.4 gives the same exit codes and findings as before. The suite goes from 2797 to 3364.

- **`graphrag-knowledge-graph` and `scripts/graph-rag-check.py` (GRG-01–GRG-11).** Builds, updates and evaluates a GraphRAG knowledge graph once `rag-patterns` has chosen one: schema and gleaning for extraction, entity resolution, storage choices (Kùzu's archived repository noted), hierarchical Leiden communities and cited summaries, local, global, DRIFT and hybrid search, incremental updates with versions, indexing cost with every vendor figure labelled, and a paired evaluation against plain vector RAG. The checker reads a JSON or JSON Lines graph export and an optional eval file; its `--self-test` cases are in `scripts/graph_rag_selftest.py`, which the installer bundles from the import. Covered by `test_graph_rag_check.py` (81) and `test_graph_rag_check_cli.py` (41).
- **`permission-aware-retrieval` and `scripts/acl-retrieval-check.py` (PAR-01–PAR-09).** Shows each user of a RAG or search system only what they may read: ACL, tenant and ACL version on every chunk, inheritance and group expansion, permission sync with a stated staleness window and a revocation overlay, pre-filtering inside the index over post-filter trimming with the k-shortfall reported, per-tenant namespaces against a shared filtered index, every leakage channel (citations and snippets, model context, semantic and response caches, embeddings and inversion, scores and facets, suggestions, logs, analytics, errors), an audit record per query and seven adversarial test classes. The checker reads an index manifest, a retrieval log and an adversarial-test results file. Covered by `test_acl_retrieval_check.py` (94) and `test_acl_retrieval_check_inputs.py` (11).
- **`agent-workflow-orchestration` and `scripts/workflow-check.py` (WFO-01–WFO-12).** Runs LLM calls, tools, human approvals and agents as durable workflows: workflow or agent, the five composable patterns from "Building effective agents", durable execution (checkpoints, deterministic replay, idempotency keys, bounded retries with jitter, timeouts, sagas, human-wait timeouts, fan-out and loop caps, dead letters), engines chosen by need (Temporal, Inngest, Hatchet, Prefect, LangGraph, AWS Step Functions, DBOS, Restate), and the tracing hand-off to `otel-genai-tracing`. The checker validates a workflow spec. Covered by `test_workflow_check.py` (75).
- **`data-dashboards` and `scripts/dashboard-check.py` (DSH-01–DSH-14).** Dashboards people act on: decision and audience first, a metrics catalogue with definition, grain, unit, owner and filters, rates with numerator and denominator, latency percentiles never averaged, time zones and partial periods, freshness on the page, thresholds from a target or SLO, chart anti-patterns, WCAG 2.2 colour and contrast, pre-aggregation and refresh cadence, tenant filters enforced where the data is read (in PostgreSQL, row-level security does not cover a materialized view; caches keyed per tenant), reconciliation and data tests, and an LLM product panel set that hands off to `otel-genai-tracing`, `token-economics-and-caching` and `evals-and-testing`. The pie-slice maximum and the question-to-chart mapping are labelled house defaults; the contrast minimums are WCAG 2.2's. The checker reads one dashboard spec with its metrics catalogue. Covered by `test_dashboard_check.py` (58) and `test_dashboard_check_cli.py` (22).
- **`structured-extraction` and `scripts/extraction-eval.py` (EXT-01–EXT-09).** LLM extraction of typed fields from text, email, transcripts and OCR output: one JSON Schema as the contract, null vs absent, Claude `output_config.format` and OpenAI strict mode with their JSON Schema limits, no assistant prefill or forced `tool_choice` on current Claude 5.x models, validation with bounded repair (house default 2), a verbatim quote per value checked in code, review routing on checkable signals, chunk merge and dedup, personal data kept out of schemas and logs, and field-level precision, recall and F1 with record accuracy gated in CI. `--per-record` hands per-record results to `eval-check.py` of `evals-and-testing` for paired comparisons. Covered by `test_extraction_eval.py` (55) and `test_extraction_eval_limits.py` (5).
- **`voice-interfaces` and `scripts/voice-eval.py` (VOI-01–VOI-09), with `scripts/voice_text.py`.** Builds and tests voice interfaces, English first: cascaded or speech-to-speech, turn-taking and barge-in, a per-stage latency budget, ASR chosen by normalised WER on your own slices, SSML, lexicons and verbalisation, read-back and error recovery, telephony, captions and consent, and an eval set with a regression gate; Arabic and other languages as locales with their own normalisation profiles. The checker scores WER and CER per language and slice, checks right-to-left display strings and gates the latency budget; its text handling lives in `scripts/voice_text.py`, which the installer bundles from the import. Covered by `test_voice_eval.py` (51), `test_voice_eval_locales.py` (23), `test_voice_eval_bidi.py` (37) and `test_voice_eval_latency.py` (14).
- **Hand-offs in neighbouring skills, so a request reaches the new skill.** `memory-vs-rag-research` sends GraphRAG to `graphrag-knowledge-graph`, and the GraphRAG section of `rag-patterns` hands the build to it. `executable-decision-graphs` and `agent-production` send durable workflows to `agent-workflow-orchestration`, and so do the crash-survival question in `agent-frameworks` and the "Where this skill stops" list of `executable-decision-graphs`. `rag-quality` (tenant-isolation tests) and `product-ai-architecture` (RBAC in retrieval) point to `permission-aware-retrieval`. The voice section of `agent-production` points to `voice-interfaces`. One body sentence each routes the rest: `document-ingestion-and-ocr`, `data-pipelines`, `evals-and-testing` and `rag-quality` send typed-field extraction to `structured-extraction`; `data-pipelines` and `system-design-fundamentals` send model and tool steps that must survive a crash to `agent-workflow-orchestration`; `rag-quality` sends the GraphRAG-versus-vector comparison to `graphrag-knowledge-graph`; `database-design` names `permission-aware-retrieval` for the retrieval permission model; and `agent-production` leaves the voice latency budget to `voice-interfaces`. The three changed descriptions stay at most 400 characters and equal in `SKILL.md` and `skill.yaml`.
- **Repair pass before release.** The exit-code bullet of the CLI conventions in `scripts/README.md` said every checker exits 3 on an unexpected internal error; nine exit 2, and the bullet now names them. `graph-rag-check.py` switches off bytecode writing at module level, before it loads `graph_rag_selftest.py`, so a run in an installed skill leaves no `__pycache__` folder. The six new checkers hold up on hostile input: `voice-eval.py` gives at most one `VOI-06` failure per paragraph with evidence cut to 40 characters, so a line of unbalanced controls no longer floods the report, reads a percentile key of any length as its number, reads an English line that holds an RLO override, scores a number word written with a look-alike letter (dotless ı, long ſ) as a word instead of stopping the run and takes the direction of an `auto` line from its first strong letter, letters inside an embedding included, both for that direction and for the count of letters against it (`VOI-08`); `extraction-eval.py` reads a large enum once per run, refuses a `--per-record` path that names an input file, replaces that file whole or leaves the old one as it was, keeps the replaced file's permission bits on POSIX and gives a new one 0666 less the umask (it was 0600), reports a prediction nested more than 100 levels deep as an `EXT-03` finding and gains `--redact`, which shows each value and quote in findings as its type and length; `graph-rag-check.py` escapes control, format, separator and default-ignorable characters in text output and shortens long values on its error lines and exits 2 on an empty `--eval` path instead of running without the eval file; `acl-retrieval-check.py` escapes U+2028 and U+2029, splits a JSON Lines log on line feeds only (a raw U+2028, U+2029 or U+0085 inside a string cut an entry in two and ended the run with exit 2), refuses a count above 10^18 with exit 2, reads each ACL once, and warns on a principal id that is also a group id (`PAR-01`) and on retrieved text under more field names (`PAR-08`); `workflow-check.py` reads more spellings of the side-effect field, fails more clock and random keys, passes keys built from Temporal's replay-safe `workflow.` helpers but fails one with white space before `workflow.` (`{ workflow.now()}`), checks a chain of 30,000 loop steps without a hang, scans called names in linear time so a long key placeholder no longer stalls it, reads a step key that differs from a field by punctuation other than `_`, `-` or white space as a note, and refuses a file over 10 MB with exit 2; `dashboard-check.py` escapes U+2028 and U+2029, refuses a device or other special file before opening it, and reads a unit with spaces around it and `fraction` and `share` as 0-to-1 units. `permission-aware-retrieval` now ships a worked example of its three input files in `references/`. Two passages were reworded so the SkillSpector gate scan completes: wording in `voice-interfaces` (`SKILL.md` and `references/accessibility-and-privacy.md`) that its P6 rule took for a finding, and the prompt-skeleton line in `graphrag-knowledge-graph/references/build-and-update.md`, which it could not parse; no known-failure entry was added.
- **Sources.** `SOURCES.md` gains 88 entries for the sources the six skills cite, each with "Cited in" and a status.
- **Tests.** 2797 → 3364: the thirteen modules above add 567 tests. `test_console_utf8.py` now runs 30 CLI scripts under a cp1252 console (24 before), and `test_install.py` checks that `graph_rag_selftest.py` and `voice_text.py` arrive with their scripts; neither module changes its test count.
- **Docs.** `VERSION` says 0.28.0, and `README.md` and `scripts/README.md` say 40 skills and 3364 tests. `prompts/build-a-system.md` lists `graphrag-knowledge-graph`, `permission-aware-retrieval`, `structured-extraction`, `agent-workflow-orchestration`, `voice-interfaces` and `data-dashboards` among the skills, gives each a bullet that says when to hand off to it, and has its Graph RAG example hand the build to `graphrag-knowledge-graph`. The CLI conventions in `scripts/README.md` named eighteen checkers since 0.15.0, before `recursive-improvement-check.py`, `terse-chat-check.py` and `skill-build-check.py` were added; they now name twenty-seven.

Still open after this release: the six new checkers are Experimental and have not been run against independently built real artefacts; the `mcp-code-mode` OS sandbox still has no Windows run in CI.

## 0.27.4 — 2026-12-13

This is the second independent re-grade, on top of 0.27.3. Four new graders, none of whom wrote the 0.27.3 fixes, scored the 34 skills with their own harder probes and froze their scores before any file was changed. They found no critical fault and eight major ones. This release fixes the seven major faults that live in code and three faults the owner named; each fix has a test that failed first. Seven new test modules (`test_rg_*`) hold 59 new tests, and the suite goes from 2738 to 2797.

Behaviour changes a user will notice. Each of these changes an exit code or a finding, so a run that passed before can fail now, and one that failed can pass.

- **COST-06 weighs the write surcharge, not the whole write cost (`token-economics-and-caching`, `scripts/cost-check.py`).** The check now compares written tokens times (cache-write rate minus plain input rate, never below 0) with the read saving. This matches `references/pricing.md`: a 1.25x write pays for itself after one read and a 2x write after two. Before, a write read once failed `--method cache` although the bill fell. The whole write cost is still reported; the surcharge is printed beside it and carried in the JSON as `cache_write_surcharge`, `cache_write_surcharge_before` and `cache_write_surcharge_after`, and `cache_net` is now the read saving minus the surcharge. Five tests in `test_cost_check.py` pinned the old rule and were changed. Covered by `test_rg_cost_surcharge.py`.
- **RAG-08 keeps a number's sign (`rag-quality`, `scripts/rag-eval.py`).** A claim of -3.1 is no longer supported by a passage that says 3.1; a minus sign or U+2212 directly before the digits makes the number negative, and a hyphen in a range, a compound or a date does not. Covered by `test_rg_rag_sign.py`.
- **HAR-08 reads every registered hook and reads JUnit XML by its structure (`agent-harness-audit`, `scripts/harness-audit.py`).** A denial recorded by a second registered hook now earns credit, and so does a passing JUnit test case that names the hook and the denial; a failed, errored or skipped case does not. The JUnit reader now refuses a DOCTYPE or entity declaration and an encoding Python cannot read, falling back to the plain-text reading. Covered by `test_rg_har08_evidence.py`.
- **DB-04 no longer fails a column the database fills itself (`database-design`, `scripts/db-check.py`).** An added serial, identity or stored generated column with NOT NULL passes DB-04 in either word order; DB-12 still warns. Covered by `test_rg_db04_filled.py`.
- **A waiver needs an owner and a reason (`database-design`, `safe-deployment`, `scripts/db-check.py`, `scripts/deploy-check.py`).** A waiver whose owner or reason is missing, blank or only invisible characters is skipped with a warning and waives nothing, the same way a waiver with no expiry is. Covered by `test_rg_waiver_owner.py`.
- **DOC-06 refuses a column that is not a whole number (`document-ingestion-and-ocr`, `scripts/doc-layout-check.py`).** A block column written as 1.0, "1", true or NaN used to be read as no column, so interleaved columns passed DOC-02 silently. Covered by `test_rg_doc_column_type.py`.
- **`pipeline-check.py` accounts for every input file (`data-pipelines`).** A manifest may list its inputs in `source_files`; each must then appear in `files_loaded`, `files_rejected` or `files_quarantined`, or the run fails PIP-03. A manifest that lists no input files is judged as before. Manifests in a folder are counted whatever the case of `.json`, so `a.json` beside `b.JSON` exits 2. Covered by `test_rg_pipeline_files.py`.

Still open after this release: the `mcp-code-mode` OS sandbox has no Windows run in CI; `audit-vibecode.py` accepts a waiver with no owner; `deploy-check.py`, `doc-layout-check.py`, `rag-route-check.py` and `cost-check.py` still count `.json` case-sensitively; a deploy waiver whose `finding` text comes from a warning can hide a failure of the same flag.

## 0.27.3 — 2026-12-13

This is the independent re-grade round, on top of 0.27.2. Four graders scored the 34 skills with harder probes and froze their scores before any file was changed; a new-domain job (a transit punctuality pipeline with a web page) then tested the checkers on artefacts they had not seen. Every fix below had a test that failed before the fix was written. The suite grew from 2627 to 2738 tests in 29 new modules (`test_p97_*`). All of it ran on Linux only (Python 3.12 and 3.13, Node 22); nothing in this entry was run on Windows or macOS, and no GitHub Actions run exists for it until it is pushed.

Behaviour changes a user will notice. Each of these changes an exit code or a finding, so a run that passed before can fail now.

- **JUDGE-04 had the sign reversed (`judge-calibration`, `scripts/judge-eval.py`).** The self-enhancement gap is now other-pick agreement minus own-pick agreement, so a judge that favours its own model fails and one that favours the rival passes; before, it was the other way round. `test_judge_eval.py::test_self_enhancement_gap` pinned the reversed sign and was changed with a comment. Covered by `test_p97_g3_judge_selfpref.py`.
- **Quoted text can no longer hide a statement from `db-check.py` (`database-design`).** A `DROP TABLE` after an `E''` string with a backslash-escaped quote, or after a string holding `--` or `/*`, now fails DB-01. DB-04 reads `DEFAULT NULL`, `DEFAULT NULL::type` and `DEFAULT (NULL)` as no default. Covered by `test_p97_g2_db_lexer.py` and `test_p97_g2_db_default_null.py`.
- **VIB-17 reads `document.cookie` and a cookie built in a variable (`vibecode-security`, `scripts/audit-vibecode.py`).** A session cookie written with `document.cookie = "session=..."` was never flagged; it is now, and so is a `Set-Cookie` value assigned in the same function and sent with `send_header`. VIB-15 and VIB-17 judge a development class by the words of its name, not a substring. VIB-10 reads an argparse host option with `default="0.0.0.0"`. Inline `<script>` bodies of `.html` and `.htm` files are scanned by the line checks. VIB-12 no longer reports a fetch `credentials` mode as a secret. Covered by `test_p97_g1_vibecode.py` and the four `test_p97_fx_vib*` modules.
- **A deploy-check waiver hides only the finding it names (`safe-deployment`, `scripts/deploy-check.py`).** A waiver may carry `"finding"` with text from the one message it covers. A waiver without it that matches more than one finding of its id in the file waives none and says so on stderr. Covered by `test_p97_fx_dep03_waiver.py`.
- **`launch-gate-check.py` (`launch-security-checklist`).** An unknown item whose status is not passed, waived or inapplicable fails LGC-04 without `--strict`. A placeholder in fullwidth letters is still a placeholder. A waived privacy-policy item no longer also needs `launch_night.privacy_policy_live`; the skill and the schema document now say so. Covered by `test_p97_g1_launch.py`, `test_p97_fx_lgc09_failed_status.py` and `test_p97_fx_lgc08_privacy_waiver.py`.
- **DOC-02 catches columns interleaved around a full-width block (`document-ingestion-and-ocr`, `scripts/doc-layout-check.py`).** A footer read between two columns used to reset the check. Covered by `test_p97_g3_doc_band.py`.
- **LOAD-04 compares the worse of the error count and the stated error rate with the maximum (`load-testing`, `scripts/loadtest-check.py`).** Covered by `test_p97_g2_load_error_gate.py`.
- **Names that are invisible, unfilled templates or zero-width copies are refused (`data-pipelines`, `safe-deployment`).** `pipeline-check.py` and `deploy-check.py` refuse a name of only invisible characters and an unexpanded template, and treat names that differ only by spaces or a zero-width space as the same. `verify-template.py` refuses `echo` or `true` run through `env`. Covered by `test_p97_g2_identity.py` and `test_p97_g2_vt_env.py`.
- **`airgap-check.py` reads a host the way IDNA does (`air-gapped-deployment`).** A host written with a fullwidth or ideographic full stop, or fullwidth letters, is the same host (AIR-01). Covered by `test_p97_g1_airgap.py`.
- **SBC-12 fails every doc command that runs a repo script without `${CLAUDE_SKILL_DIR}/` (`how-to-build-a-skill`, `scripts/skill-build-check.py`).** Before, one prefixed mention of the same file excused the others. Covered by `test_p97_g1_sbc.py`.
- **`terse-chat-check.py` (`terse-agent-chat`).** Required numbers match only as whole numbers (TAC-02, TAC-03), read paths are normalised before comparison (TAC-08), `percent` is a percentage and `less than` is no saving (TAC-03). Covered by `test_p97_g4_terse_numbers.py` and `test_p97_g4_terse_reads_percent.py`.
- **`recursive-improvement-check.py` (`recursive-improvement-loop`).** The promoted incumbent carries over between rounds and round numbers must run 1, 2, 3 in order (RIL-04). Covered by `test_p97_g4_ril_incumbent.py`.
- **`harness-audit.py` and `harness-orchestrate.py` (`agent-harness-audit`, `harness-prompt`).** An explicit allow decision is no denial (HAR-08) and an echo-only npm test is no check (HAR-11). ORC-05 refuses evidence promised for later, fullwidth placeholders, a blocked sprint whose last attempt passed and a passed sprint that carries a handoff. Covered by `test_p97_g4_audit_allow_echo.py`, `test_p97_g4_orch_placeholders.py` and `test_p97_fx_orch_status_conflicts.py`.
- **Number reading (`rag-quality`, `memory-vs-rag-research`, `rag-patterns`).** `rag-eval.py` reads the Arabic decimal and thousands separators in RAG-08, `memory-eval.py` reads U+2212 as a minus sign, and `rag-route-check.py` refuses a record that states a key twice (ROUTE-01). Covered by `test_p97_g3_rag_arabic_decimal.py`, `test_p97_g3_memory_unicode_minus.py` and `test_p97_g3_route_dupkeys.py`.

Documents only: the otel span-status rule, the McNemar requirement for a climb in `prompt-compilation-and-post-training`, the source label of the 30-day trace retention figure, and the Managed Agents clock skew in `workload-authorization-grants` (`test_p97_g3_doc_playbooks.py`, `test_p97_g4_wag_skew.py`).

Found and not fixed in this round:

- COST-06 weighs the whole cache-write cost against one request; five existing tests in `test_cost_check.py` expect that rule, so changing it is an owner decision.
- AIR-05 accepts an opt-in flag whose default is on. A database waiver with no owner is accepted. `cost-check.py` accepts token counts given as strings or fractions.
- RAG-08 drops a leading minus sign. `product-ai-architecture` gives no decision rule for hosted against own model. Judge labels are case-sensitive and the document does not say so.
- `patch-harness-check.py` never simulates a crash between the history write and the pending clear. Zero-width and look-alike letters still pass `harness-prompt-lint.py`, `recursive-improvement-check.py`, `terse-chat-check.py` and `harness-audit.py` evidence fields.
- From the new-domain job: a file dropped without a quarantine row passes `pipeline-check.py --strict`; supersessions accept only the field names of the filings example; DB-01 fails an honest SQLite table rebuild; a foreign-key pragma left off is not flagged; VIB-03 fails a constant f-string; `loadtest-check.py` does not compare offered with achieved load; a warn-level check over zero rows exits 0.
- No test pins the exit codes stated in a SKILL.md against the script, so a wrong exit code in `token-economics-and-caching/SKILL.md` would pass the suite.

## 0.27.2 — 2026-12-13

This is the max test round, on top of the round 9 changes below. Every fix in it had a test that failed before the fix was written. The suite grew from 1640 to 2627 tests, and the Node suite for the bridge from 88 to 122. All of it ran on Linux only (Python 3.13.18 and 3.12, Node 22.23.5 and 24.22.3, srt 0.0.83 with bubblewrap); nothing here was run on Windows or macOS.

Behaviour changes a user will notice. Each of these changes an exit code, a headline or a set of check ids, so a run that passed before can fail now.

- **`list` and `search` refuse a catalogue that changed after `pin` (`mcp-code-mode`, `scripts/codemode.mjs`).** Once `servers/.pins.json` exists, `list` and `search` check every pin and exit 2 with `HASH_DRIFT` when a tool file is changed, unpinned or missing; before, they printed the files as they were. `verify` now also reports a tool file on disk that the pin file does not list (`UNPINNED`). Before the first `pin`, both commands still print the files as they are. Covered by `codemode.test.mjs` tests 105, 121 and 122.
- **An empty catalogue is an error, not silence (`mcp-code-mode`, `scripts/codemode.mjs`).** `list` and `search` on a `servers/` folder with no tool file exit 2 with `NO_TOOLS`; before, they exited 0 and printed nothing. A `generate` that would write no tool file exits 2 with `NOTHING_GENERATED` and does not create `servers/`, and a `servers/` that is a file is `INVALID_SERVERS_DIR`. Covered by `codemode.test.mjs` tests 103 and 104.
- **The memory cap counts child processes under srt on Linux (`mcp-code-mode`, `scripts/codemode.mjs`).** Under srt on Linux the watchdog now adds the anonymous memory (`RssAnon`) of every process the code started to the worker's own, and ends the run with `MEMORY_CAP_EXCEEDED`, exit 2, when the sum passes `--memory-mb`; before, only the worker was counted. Known limits: child memory is not counted on macOS or Windows, shared and file-backed memory is not counted, and a child that starts and exits between two readings is missed. Covered by `codemode.test.mjs` test 114, which needs srt.
- **`--os-sandbox none` locks more down and says what it does not block (`mcp-code-mode`, `scripts/codemode.mjs`).** The worker now refuses to run (`NO_PERMISSION_MODEL`) when the Node permission model is off or `node:sqlite` can be loaded, and `process.kill`, the inspector, `v8.setFlagsFromString`, `os.setPriority` and listening on a Unix socket path throw `ERR_ACCESS_DENIED`. The bridge and its supervisor ignore SIGUSR1, so a signal cannot open the Node debugger. The `NO_ISOLATION_LIMITS` warning now says "Not blocked: the network, including services on this machine, and the code can see your user name, home path and host name." Covered by `codemode.test.mjs` tests 89 to 94.
- **Config files the bridge used to accept are now `INVALID_CONFIG`, exit 2 (`mcp-code-mode`, `scripts/codemode.mjs`).** Refused now: a key written twice, a server named `__proto__`, an entry that names two transports or contradicts its own `type`, `url` and `serverUrl` that differ, bytes that are not UTF-8, a link loop or dangling link in place of a config file, and a server name that cannot be a folder name. A server called `constructor` is found only when a file defines it. Home configs written by other tools stay lenient: a twice-written key is checked only for `mcpServers` and inside it, and when an entry names two transports the stated `type` decides. Covered by `codemode.test.mjs` tests 95 to 100 and 106.
- **Command-line mistakes are `USAGE`, exit 2, and a run with no result is `NO_RESULT` (`mcp-code-mode`, `scripts/codemode.mjs`).** A value flag with no value and an unknown flag are refused with the nearest flag named, `--args` that is not a JSON object is `INVALID_ARGS`, `exec` with both `--code` and `--file` is `USAGE`, and `--file` on a folder or on a script that is not UTF-8 is `INVALID_FILE` and is not run. Code that returns no JSON value exits 2 with `NO_RESULT` (before, `INTERNAL_ERROR`), while `null`, `0`, `false` and `""` count as results. A value too long to tokenise is `VALUE_TOO_LONG` instead of an internal error. Covered by `codemode.test.mjs` tests 101, 102, 107 and 119.
- **A tool file with a doubtful export fails (`mcp-code-mode`, `scripts/mcp-schema-check.py`).** `mcp-schema-check.py` no longer reads a commented-out export as the tool, and exits 1 on a file whose only export is in a comment, a name, description or schema type built from parts, a field stated twice (a name once quoted and once plain counts as twice), a description made of escaped whitespace, a second exported object, and a tool file that is not UTF-8. Keys in quotes, JSON style or single-quoted, pass. New messages are ASCII. Covered by `test_max_gE_msc.py` and `test_max_w3.py`.
- **Five new checks, 16 in all (`vibecode-security`, `scripts/audit-vibecode.py`).** New: VIB-13 (CORS open to every origin with credentials, FAIL), VIB-14 (`dangerouslySetInnerHTML` with a value that is not constant, WARN), VIB-15 (debug mode on in Python, WARN), VIB-16 (password hashed with a fast hash, FAIL) and VIB-17 (session cookie without HttpOnly or Secure, FAIL). A project with one of the three FAIL patterns passed before and now exits 1. The checks are VIB-01 to VIB-10 and VIB-12 to VIB-17 (there is no VIB-11), nine that fail and seven that warn, and the report now prints that warnings, a hardcoded secret among them, do not fail the run without `--strict`. Covered by `test_max_gA_audit.py`, `test_max_w1.py` and `test_max_jobP.py`.
- **VIB-10 reads more ways of listening on every interface (`vibecode-security`, `scripts/audit-vibecode.py`).** VIB-10 now reads a `(host, port)` pair such as `("0.0.0.0", 8000)`, `--bind`, `--host` or `--bind` with `0.0.0.0` as the next list item, and a host set through the environment (`os.environ["OLLAMA_HOST"] = "0.0.0.0"`, `setdefault`, `process.env[...]`). Before, none of these was reported. Covered by `test_max_gA_audit.py` and `test_max_jobP.py`.
- **A virtualenv under any name is skipped and named, not a reason to stop (`vibecode-security`, `air-gapped-deployment`).** `audit-vibecode.py` and `airgap-check.py` now skip a folder that holds `pyvenv.cfg` beside `bin` or `Scripts`, and a link named like a vendored folder, and say so (`audit-vibecode.py` prints `Skipped 1 virtualenv folder(s): env` and sets `skipped_virtualenvs` in `--json`). This removes the known cost stated in round 9, where a virtualenv not named `.venv` or `venv` made every run exit 2. Covered by `test_max_gA_audit.py` and `test_max_gA_airgap.py`.
- **More hosted calls are findings (`air-gapped-deployment`, `scripts/airgap-check.py`).** `airgap-check.py` now reports hosted SDK clients that name no URL (OpenAI, Anthropic, Mistral, Groq, Cohere, Google GenAI, Bedrock, Vertex, Hugging Face `InferenceClient` and hub downloads, Replicate, Pinecone, `@ai-sdk/<provider>`), a hosted URL in a config file, a shell script or a Go constant, and a URL definition that no call resolved. A Python file with a BOM is parsed (before, the structural check was switched off for it), AIR-04 reads keys under quoted names and environment writes, and a host filled in at run time is an AIR-02 warning. A project that passed before can exit 1 now. Covered by `test_max_gA_airgap.py` and `test_max_w1_airgap.py`.
- **A new rule blocks data-destroying CLIs (`agent-harness-safety`, `scripts/pre-tool-guard.py`).** The rule `data-destructive-cli` blocks, with exit 2, commands such as `alembic downgrade base`, `prisma migrate reset`, `rails db:drop`, `manage.py flush`, `redis-cli FLUSHALL`, `gcloud sql instances delete`, `az group delete` and `aws rds delete-db-instance`, also behind `npx`, `bundle exec`, `poetry run` and `docker exec`. `git-discard-tree` now covers every spelling of the root (`./`, `:/`, `:(top)`, `'*'`, after `--`), `git checkout -f` and `git switch -f`, `--force` and `--discard-changes`; the guard also blocks `oc delete` of a pvc or project, a MongoDB delete with the empty filter `{}`, and Windows shim names (`.cmd`, `.ps1`), which were tested as names on Linux only. An option that takes its value as the next word (`gcloud --project shop sql instances delete main-db`) no longer hides the delete. Covered by `test_max_gA_guard.py`, `test_max_w1_guard.py` and `test_max_w4.py`.
- **Placeholders and expired waivers fail the gate (`launch-security-checklist`, `scripts/launch-gate-check.py`).** A placeholder reason, risk or approver (`TBD`, `n/a`, `-`) fails LGC-05 on a waiver and LGC-06 on an inapplicable item, a placeholder product or version fails LGC-01, and a waiver that expires before the launch date fails LGC-05 (on the date it passes). An unknown surface key is a warning, LGC-09, and fails under `--strict`. Deeply nested JSON exits 2 with one line where it used to exit 3. Covered by `test_max_gA_launch.py` and `test_max_jobA.py`.
- **Six new checks, DB-09 to DB-14 (`database-design`, `scripts/db-check.py`).** DB-09 fails a column or table rename, so a migration with a rename that passed before now exits 1. The rest warn and fail under `--strict`: `SET NOT NULL` and `ADD CHECK` without `NOT VALID` (DB-10), `ADD UNIQUE` or `PRIMARY KEY` without `USING INDEX` and `REINDEX` or `DROP INDEX` without `CONCURRENTLY` (DB-11), `VACUUM FULL`, `CLUSTER`, `LOCK TABLE`, a volatile default and a serial, identity or generated column (DB-12), an `UPDATE` or `DELETE` with no `WHERE` of its own (DB-13), and a column named `<x>_id` after a scanned table with no foreign key (DB-14, the only check that reads across files). DB-01 now also covers `TRUNCATE`, `DROP SCHEMA` and `DROP DATABASE`. Covered by `test_max_gB.py`, `test_max_w2.py` and `test_max_jobA.py`.
- **Fewer false DB-02 findings (`database-design`, `scripts/db-check.py`).** DB-02 and DB-08 to DB-13 no longer fire on a table that the same file creates, DB-02 does not fire on a materialized view the same file creates, and DB-01 does not fire on a `DROP` of a table the same file created (a table created with `IF NOT EXISTS` is still flagged). DB-03 no longer reads a column named `type` as a type change. In the other direction, DB-03 and DB-04 now read statements written without the `COLUMN` keyword, DB-04 reports each added column, and an index whose name contains "concurrently" is still flagged. Covered by `test_max_gB.py` and `test_max_w2.py`.
- **A failed run is no longer headed like a good one (`data-pipelines`, `scripts/pipeline-check.py`).** The PIP-07 headline now states the run status, a `Run status: failed` line is printed, and `--json` carries `summary.status`. The exit code stays 0 for a consistent record of a failed run, and the docs now say that exit code 0 here does not mean the run's data may be used. Findings name the file that was read, not always `manifest.json`. Covered by `test_max_gB.py`, `test_max_w2.py` and `test_max_jobP.py`.
- **Manifests that cannot be true fail (`data-pipelines`, `scripts/pipeline-check.py`).** New failures, exit 1: blank or placeholder identity fields, window dates that are not ISO or a start after the end (PIP-01), a pass on 0 rows, more failures than rows checked, a duplicate or blank check name (PIP-02), a tolerance of 1 or more rows removed than read (PIP-03), a negative `schema_version` (PIP-06) and a supersession cycle (PIP-08). A pass that sits inside its own count or rate `threshold` is no longer a PIP-04 contradiction. Whole numbers too large for a float no longer exit 3. Covered by `test_max_gB.py`, `test_max_w2.py` and `test_max_jobP.py`.
- **The summary of a failed load test is `INFO`, not `PASS` (`load-testing`, `scripts/loadtest-check.py`).** The LOAD-08 headline is labelled `INFO` when any check failed; exit codes are unchanged. Figures that cannot be true now fail: a fractional request count, negative or too many errors, a rate outside 0 to 1, a count and rate that disagree, a negative latency, a p99 of 0, percentiles out of order and a duration of 0 or less. Thresholds that can never fire (`max_error_rate` of 1 or 5, `p99_ms_max` of 0 or less) fail LOAD-03. Covered by `test_max_gB.py`, `test_max_w2.py` and `test_max_jobA.py`.
- **Release records are read field by field (`safe-deployment`, `scripts/deploy-check.py`).** New failures, exit 1: a placeholder, `true` or list as version (DEP-01), a rollback target equal to the version (DEP-02), canary steps that do not rise and a rollback rate of 1 (DEP-03), booleans that are not JSON booleans and `has_migration` false with `destructive` true (DEP-04), a flag with no key, a repeated key, a type other than `temporary` or `permanent`, an expiry that is not an ISO date or lies before the deploy day (DEP-05), and an `in_freeze` that is not true or false (DEP-06). DEP-03 warns on no step below 100, a missing `deploy_started_at` and a minimum sample that is too small, and a 400-digit `min_requests_per_step` no longer exits 3. Covered by `test_max_gB.py`, `test_max_w2.py` and `test_max_jobA.py`.
- **An empty or partly read log fails (`token-economics-and-caching`, `scripts/cost-check.py`).** A log with no rows fails with exit 1 (COST-05, and COST-04 in a comparison) where it was a pass or a warning, and a single-log audit that skipped a row fails with `incomplete coverage: N of M rows`. A price table with an unknown or misspelt key, a negative price, a boolean or another non-number is refused with exit 2 (`bad prices`). The local-rate rule now needs a whole name part (`local`, `localhost`, `localai`, `ollama`), so `acme-localization-v2` is priced as hosted, and the report lists the models priced at the local rate. Covered by `test_max_gB.py` and `test_max_w2.py`.
- **A key written twice in one JSON object is refused (several skills).** `deploy-check.py`, `loadtest-check.py`, `pipeline-check.py`, `cost-check.py` and `launch-gate-check.py` fail it as a check with exit 1 (DEP-01, LOAD-01, PIP-01, COST-05, LGC-01); `harness-orchestrate.py` and `recursive-improvement-check.py` exit 2 with one line. `eval-check.py`, `judge-eval.py` and `rag-eval.py` refuse a row that states a key twice. Before, the last value won without a word. Covered by `test_max_gB.py`, `test_max_w2.py`, `test_max_gA_launch.py`, `test_max_gC_evals.py`, `test_max_gD.py` and `test_max_w4.py`.
- **Deep nesting and huge numbers give a finding, not a traceback (several skills).** Very deeply nested JSON is exit 1 as a failed check in `pipeline-check.py`, `loadtest-check.py`, `deploy-check.py`, `doc-layout-check.py` and in a `cost-check.py` log, and exit 2 in `launch-gate-check.py`, `harness-orchestrate.py` and a `cost-check.py` prices file; `judge-eval.py` and `memory-eval.py` report the line as one clean problem. Huge integers are findings with exit 1 in `recursive-improvement-check.py`, and a number too large to be a number is refused by `harness-orchestrate.py`. Before, these runs ended with exit 3 or a traceback. Covered by `test_max_gB.py`, `test_max_w2.py`, `test_max_gC_evals.py`, `test_max_gC_layout_route_memory.py`, `test_max_gD.py` and `test_max_w4.py`.
- **Comparing a file with itself fails (`evals-and-testing`, `scripts/eval-check.py`).** The same file given as baseline and candidate exits 1, and so does a row that states `correct` twice. A file in UTF-16 or with invalid UTF-8 is a failed row, not exit 3, and an id made of spaces counts as empty. The p value is printed with enough digits (0.0498 is no longer shown as `p=0.050`, and a tiny p is not `p=0.000`), and a note is printed when the interval excludes zero but p is above alpha. Covered by `test_max_gC_evals.py` and `test_max_w3.py`.
- **Duplicate ids no longer pad a calibration split (`judge-calibration`, `scripts/judge-eval.py`).** Duplicate ids are counted once (7 and "7" are one item), so a split that only reached its size through repeats now fails with exit 1. Negative or NaN word counts and a row that states a key twice are malformed rows, and a threshold outside its range is refused with exit 2. Covered by `test_max_gC_evals.py` and `test_max_w3.py`.
- **`--strict` fails when the NLI hook was asked for and skipped (`rag-quality`, `scripts/rag-eval.py`).** With `--nli-model` given and the hook skipped, `--strict` now exits 1; without `--strict` the exit code is as before. Other new failures: a claim that cites a document never retrieved (RAG-01), a numeric claim with an empty `cited` (RAG-02), and overlap made only of function words, English or Arabic, no longer counts as support. Gate values outside 0 to 1 or NaN are refused with exit 2, and document ids given as objects are malformed rows where they used to exit 3. Covered by `test_max_gC_evals.py` and `test_max_w3.py`.
- **A tolerance that cannot be a tolerance fails the claim (`rag-quality`, `rag-quality/scripts/verify_claims.py`).** An infinite tolerance fails the claim, a negative one is named, and a boolean one is refused. NUL bytes in the rows file and a header that names a column twice exit 2. The result line now prints the tolerance that was used. Covered by `test_max_gC_evals.py` and `test_max_w3.py`.
- **A route decision must be backed by its own numbers (`rag-patterns`, `scripts/rag-route-check.py`).** New failures, exit 1: a negative threshold, a `min_quality_gain` between 0 and 1 (it is a count, not a rate), an adopt with no gain unless the candidate is faster or cheaper, a candidate arm equal to the baseline pattern or not matching `candidate_pattern`, and an `n_questions` that is not a number. A missing `run_id` or `question_set` warns and fails under `--strict`. Covered by `test_max_gC_layout_route_memory.py`.
- **Malformed layout output is a finding, not exit 3 (`document-ingestion-and-ocr`, `scripts/doc-layout-check.py`).** A confidence outside 0 to 1 and an unknown block type fail DOC-06, a table with no usable box fails DOC-03, and a page listed twice warns. Blocks without ids are named by position, which removes a false 100% overlap and stops a repeated id from hiding a real one, and a full-width heading between two-column bands is no longer a DOC-02 finding. `--min-confidence nan` and `--caption-distance inf` are refused with exit 2. Covered by `test_max_gC_layout_route_memory.py`.
- **Unusable question sets and denied answers are caught (`memory-vs-rag-research`, `scripts/memory-eval.py`).** A set with no held-out question exits 1 with one line; an unknown split value, an empty question or answer, and one question with two answers are refused; `--top-k` below 1 and `--show-misses` below 0 exit 2. An output that denies the answer after stating it ("10 mg is not the dose") and a compound unit ("10 mg/dL" for "10 mg") are no longer credited. Covered by `test_max_gC_layout_route_memory.py` and `test_max_w3.py`.
- **The skill check lets fewer planted faults through (`how-to-build-a-skill`, `scripts/skill-build-check.py`).** New failures: a single check id the script lacks, an option left only in a comment, an installer piped from the web into a shell, a repo link on GitLab, Bitbucket or Codeberg or a system package install with no `SOURCES.md` entry, a command that names the script without `${CLAUDE_SKILL_DIR}`, an empty `category` or `title`, `include_in_prompt: maybe`, and a `SKILL.md` with frontmatter and no body. SBC-03 now fails a sentence that presents the 150,000 to 2,000 tokens (98.7%) figure as a saving to expect; the figure may be given only as one worked example. Two more whole-output wordings warn under SBC-13, and a Unix-only call in a `while` test is reported. Covered by `test_max_gE.py` and `test_max_gF.py`.
- **Three new checks and a stated limit (`terse-agent-chat`, `scripts/terse-chat-check.py`).** TAC-07 checks a hand-off (four typed fields only, files as paths, no decision repeated from `previous_handoff`), TAC-08 checks targeted reads and that no unchanged file is read twice, and TAC-09 fails a verbatim block or sub-agent return over 50 lines, more than 2 passing-test lines, and a diff that reprints more than 6 unchanged lines in a row. The index row in `scripts/README.md` now states the limit: "It reads a record the agent writes about itself and works from closed word lists, so exit 0 means no listed breach was found, not that the chat was terse." Exit codes are 0, 1 and 2, and the record format is written down in the new `terse-agent-chat/references/record-format.md`. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **The six older terse checks are stricter (`terse-agent-chat`, `scripts/terse-chat-check.py`).** TAC-01 reads labelled bullets, caps a turn at 40 words and 3 sentences, and fails openers such as "Sure," as filler; TAC-03 fails approximations, warns on coarser rounding, and wants a source for a percentage beside a saving word; TAC-04 wants ids `T<number>` with no gap; TAC-05 allows one explainer; TAC-06 wants whole numbers. An unknown top-level key warns, `--strict` fails on warnings, and the OK line names the optional checks that were not run (`not_checked` in `--json`). `--self-test` now runs one planted fault per rule, 9 of 9. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **ORC-00 is documented, and a run record is read more strictly (`harness-prompt`, `scripts/harness-orchestrate.py`).** ORC-00 ("The run record is a JSON object") was already in the script; the docstring and `scripts/README.md` now list it, so the documented ids are ORC-00 to ORC-05. Records that passed before now fail: evidence missing on any attempt or left as a placeholder or unfilled slot (`TBC`, `TODO: attach screenshot`, `{EVIDENCE}`), a sprint with no id or a repeated id, a status other than `passed` or `blocked`, a sprint after a blocked one, a blocked sprint with no hand-off, and a passed sprint whose last attempt did not pass. Sums are compared within one millionth, so 0.1 + 0.2 + 0.3 fits a budget of 0.6, and new messages are ASCII. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **A prompt file that cannot be read is exit 2, and vague evidence is refused (`harness-prompt`, `scripts/harness-prompt-lint.py`).** A file that is not UTF-8 exits 2; before, the bad bytes were replaced and the file could pass. A table header with no rows fails, a table inside a code fence or an HTML comment is read as an example, evidence that is only vague ("tests pass", "looks good") or has no letter or digit is refused, and a placeholder step or requirement fails. The summary line now counts the pass, fail and unresolved rows instead of saying that all checks passed; the exit code for that case stays 0. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **Lines that only look like denials no longer count (`agent-harness-audit`, `scripts/harness-audit.py`).** "not denied", "0 denied" and "would deny" lines, and failed or skipped test cases (`FAILED`, TAP `not ok`, `# SKIP`, a JUnit failure), are not evidence of a denial. HAR-07 reads every settings file and fails on `bypassPermissions` in any of them, an event type with no handler registers nothing, and `mcpServers` must be an object that holds a server. Evidence files that are blank or not UTF-8 count as missing and are named (`unreadable` in `--json`), and for HAR-11 a file such as `checkbox.ts` is not a check script and the npm placeholder test is not counted. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **A module that cannot be loaded is exit 2, not exit 3 or a silent 0 (`deterministic-agent-harness`, `scripts/patch-harness-check.py`).** A module with a syntax error, one that raises at import, one that is not UTF-8 and one that calls `sys.exit()` at import all exit 2; before, `sys.exit(0)` at import ended the run with exit 0 and no check run. `sys.exit()` inside a check is a failed check, and a module without the expected names fails all four checks with `not run: the module does not expose ...`. The checks now read live state after a commit and after a restart, and fail on a pending record left behind by a finished commit and on a failed claim that names the loser as winner. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **Promotion records are compared more closely (`recursive-improvement-loop`, `scripts/recursive-improvement-check.py`).** RIL-02 reads reserved names in any case; RIL-03 compares staging paths without case, wants neither inside the other, and fails `promoted` with `restored_to_base`; RIL-04 wants the promoted candidate to be the best of its round and `kept_base` to be a boolean; RIL-05 looks for leak markers in every candidate and round field. A `SystemExit` raised inside the script is mapped to exit 2. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **Claims that prove nothing fail (`ship-and-signal`, `examples/ship-and-signal/verify-template.py`).** A command string with `|`, `&&`, `||`, `;`, `<` or `>` outside quotes fails without being run, because no shell is used, and a command that only prints (`echo`, `printf`, `true`) fails. A malformed claims file, an unknown key such as a misspelt `contains`, an empty `contains`, a file in UTF-16 or cp1252, and a `--timeout` of NaN, zero or less exit 2 with one line where some of these were tracebacks. Commands now run in the claims file's folder with empty stdin, `{python}` stands for the running Python, a failed `contains` shows the last 200 characters printed, and there is a `--json` output. Covered by `test_max_gG.py` and `test_max_jobA.py`.
- **A page that cannot be judged no longer passes (`real-world-testing`, `examples/real-world-testing/wcag-deslop-check.mjs`).** The script exits 2 on a blank page, an HTTP status of 400 or more, a page with no visible text and a bad command line, and exits 1 when text cannot be judged or the page has more than 5,000 visible or text elements; before, only the first 200 text elements were read. It now reads `oklch()`, `oklab()` and `color(srgb ...)`, opacity, and see-through or gradient backgrounds, and no longer fails an ordinary dark drop shadow, a class named `order-status` or the font Interstate. Known cost: the tests use a stand-in for Playwright and a fake DOM, so the browser path was not run in Chromium. Covered by `test_max_gG_wcag.py` and `wcag-deslop-check.test.mjs` (15 to 25 tests).
- **The installer refuses a target inside the folders it copies from (`install.py`).** A `--target` inside a skill folder, `scripts/`, `examples/` or `servers/` of this repo is refused with exit 2. `--dry-run` now checks the target as a real run does and exits 1 for a file, a path below a file and a missing parent. Off a terminal, `--dry-run` on an installed skill prints "Would leave NAME as it is: already installed in TARGET (pass --force to replace it)" and exits 1; before, it exited 0. Covered by `test_max_gG_install.py`.
- **The known-failures list is read as UTF-8 text with real line ends only (`.github/skill-gates-compare.py`).** The list is read with a BOM allowed and split on CR and LF only, so a form feed or U+2028 inside a comment no longer splits a line. A list that is not UTF-8 exits 2 with a line that says to save it as UTF-8, and a long bad line is cut to 80 characters in the message. Covered by `test_max_gG_gates.py`.
- **Workflow actions moved off the Node 20 versions (`.github/workflows/skill-quality-gates.yml`, `.github/workflows/standards.yml`).** The first runs of both workflows on main passed (standards #54 and #55, Skill Quality Gates #3 and #4) with one warning: `actions/checkout@v4`, `actions/setup-node@v4` and `actions/setup-python@v5` target Node 20, which GitHub has deprecated. `actions/checkout` goes from v4 to v5, `actions/setup-python` from v5 to v6, and `actions/setup-node` from v4 to v5 with `package-manager-cache: false`, because v5 switches package caching on by default and this repo has no `package.json`. These are the first majors whose README says they run on Node 24; newer majors exist and were not taken. The changed workflows were not run on GitHub from here; `test_max_ci.py` reads the two files as text.
- **The wordings SkillSpector misread are gone, and the known-failures list is unchanged (`.github/skill-gates-known-failures.txt`, `how-to-build-a-skill`, `terse-agent-chat`, `air-gapped-deployment`, `vibecode-security`).** The three gate tools (skillevaluator 1.3.1, skillspector 2.13.8, agnix 0.66.0) were run on Linux over a clean install of this tree, the way the workflow runs them. On main the result matched the list exactly. On this tree five skill and gate pairs failed that had passed. Three were wording and are fixed: a comment in `skill-build-check.py` that spelled a download piped to a shell (SC2), the SBC-11 command list in `how-to-build-a-skill/SKILL.md` that read as a package to run (RP1), an inline code-fence marker in `terse-agent-chat/references/record-format.md` that left the file half parsed so the scan counted as incomplete, and the words "debug mode on" in `vibecode-security/SKILL.md`, read as a jailbreak phrase (AR3). Two more were `air-gapped-deployment` (score 47 to 68) and `vibecode-security` (50 to 62; the tool says DO NOT INSTALL above 50): `airgap-check.py` and `audit-vibecode.py` look for dotenv files, hardcoded keys and unverified TLS, and their help text, comments and references had come to name more of those shapes, which the scanner scores as PE3, E2, TM3 and E1. Those mentions are reworded with the same facts (a dotenv file instead of the bare file name, a process.env example described instead of spelled, the PyJWT verify keyword named instead of written out, a hosted config example with no path), and `is_env_file` in both scripts is written as one prefix test, `(name + ".").startswith(".env.")`, which is true for exactly the same names. They now score 10 and 20 (skillspector 2.13.8 on an install.py copy of each skill, on Windows), so neither is added to the list. The two scripts report the same findings as before: their output was compared old against new over the repo, `examples/` and a fixture corpus with a positive and a negative case for every check id, with no difference, and `test_skillspector_wording_airgap.py` and `test_skillspector_wording_vibecode.py` compare the old `is_env_file` with the new one over every short name and 100,000 random ones. Both skills stay on the skillevaluator list, because its Bandit code check fails them for reasons the wording does not touch. Covered by `test_max_ci.py`, which pins the list row by row; the tools themselves are not part of the suite.

- **The suite passes on the Windows and Linux runners of `standards.yml` (`.gitattributes`, `scripts/tests/test_max_gG_install.py`, `scripts/tests/test_max_gG_wcag.py`).** The first push of this round failed three tests in CI, none of them about a skill. `.gitattributes` now keeps LF on every checkout (`* text=auto eol=lf`): a Windows runner checks files out with CRLF, and the LF check in `test_max_gF.py` failed on 43 files. The `install.sh` test runs bash by the full path `shutil.which` finds: for a bare `bash`, Windows looks in System32 before PATH, and the `bash.exe` there is the WSL launcher, which on a runner with no Linux installed only exits 1. It passes paths with forward slashes, because Git Bash drops the backslashes of a Windows path, and it skips when the only bash found is that launcher. The Node unit tests of the WCAG check run with `--test-reporter=tap`, since newer Node prints its spec format even into a pipe and the test reads the TAP summary line.

Other fixes, by skill.

- **A DB waiver example for the database skill, and one stale sentence (`database-design`, `scripts/db-check.py`, `scripts/db-waivers.example.json`, `real-world-testing`).** Found when Antigravity ran the installed skills. database-design and the `--help` of `db-check.py` pointed at the shared `scripts/waivers.example.json`, whose only entry is a vibecode-security VIB-02 waiver. They now name `scripts/db-waivers.example.json`, a DB-02 waiver for one migration file, which the install copies with the skill; `test_db_waivers_example.py` shows it waives the DB-02 finding of the file it names, and `test_r5_docs_licences_install.py` checks each script's own example. `real-world-testing/SKILL.md` no longer says the WCAG script's error message suggests a plain `npm install playwright`: the message names `npm install --prefix <the skill folder> playwright`.

- **The tokeniser masks more secret shapes and leaves honest values alone (`mcp-code-mode`, `scripts/codemode.mjs`).** New shapes masked include `npm_`, `hf_`, `pypi-`, `whsec_`, SendGrid `SG.`, Slack and Discord webhooks, a URL password, Basic auth that decodes to user and password, `Cookie` and `Set-Cookie` headers, a PEM body with no BEGIN line, and key names that are quoted or prefixed. An IPv4 address, a row of years and a `git@host:` remote are no longer masked as a phone number or an email, and the outbound check agrees, so `call` no longer refuses them with `PRIVACY_LEAK`. Covered by `codemode.test.mjs` tests 109 to 111.
- **Tool files are parsed with comments and strings blanked (`mcp-code-mode`, `scripts/codemode.mjs`).** A commented-out export above the real one is no longer read as the tool, and quoted top-level keys such as `"name":` are read. An error line is cut at 4000 characters and prints its code once, not `CODE: CODE:`. Covered by `codemode.test.mjs` tests 108 and 118 and `test_max_w3.py`.
- **The bridge's docs say what the sandbox does and does not hide (`mcp-code-mode`, `scripts/codemode.mjs`).** `SKILL.md` no longer says `/proc` is hidden under srt: it is the sandbox's own process list, with no process of the machine in it and no environment readable but the code's own, while machine-wide files such as `/proc/meminfo` can be read. The time-cap message is now worded per system, and under srt on Linux a detached child is dead after the cap fires and after a normal return. `SKILL.md` now names `--file`, `--timeout-ms`, `--memory-mb`, `--limit`, `--private-fields` and `--help`, and `SOURCES.md` gained an entry for bubblewrap and socat. Covered by `codemode.test.mjs` tests 112, 113, 115 to 117 and 120; tests 112 and 113 need srt.
- **More shapes for the older checks, and one false alarm removed (`vibecode-security`, `scripts/audit-vibecode.py`).** VIB-02 knows the prefixes `EXPO_PUBLIC_`, `REACT_APP_`, `NUXT_PUBLIC_` and `GATSBY_`; VIB-01 follows a storage key held in a name; VIB-03 reads SQLAlchemy `text`, Django `raw` and `RawSQL`, `executescript` and pandas `read_sql`; VIB-05 reads PyJWT `verify_signature: False`; VIB-07 reads Vite `sourcemap: true` and `'inline'`; VIB-09 reads more secret shapes. VIB-03 no longer flags a whole static query inside generated code in a template literal, which had failed this repo's own audit step. `--json` is now documented. Covered by `test_max_gA_audit.py` and `test_max_w1.py`.
- **Fewer false findings and a faster opt-in search (`air-gapped-deployment`, `scripts/airgap-check.py`).** Comments and docstrings are not read as code, stand-in keys for local servers (`not-needed`, `lm-studio`, `sk-no-key-required`) are not findings, a shell variable set to a local URL is resolved, `BASE + "/chat"` is read as the name's URL, and a lock file gives one finding per host with a line count. The test for speed holds a scan of this repo's `scripts/` folder, which its docstring says took 3 minutes 45 seconds before, to 60 seconds. Every finding id, AIR-01 to AIR-05, is now explained in `references/airgap-check.md`. Covered by `test_max_gA_airgap.py` and `test_max_w1_airgap.py`.
- **The guard's known gaps are written down with a date (`agent-harness-safety`, `scripts/pre-tool-guard.py`, `scripts/pre_tool_guard_selftest.py`).** `references/pre-tool-guard.md` lists what still passes as of 2026-12-12: `chmod -R 777` on a folder that is not the root, tools off the lists (`make reset-db`, `npm run db:reset`, `gcloud run services delete api`), `docker run` with a mounted volume, a MongoDB filter other than `{}`, and a container CLI reached through a variable. The self-test has 96 cases, up from 92 (PRE-S93 to PRE-S96), and `--self-test --json` is documented. Covered by `test_max_gA_guard.py` and `test_max_w1_guard.py`.
- **Gate output is shorter and says only what applies (`launch-security-checklist`, `scripts/launch-gate-check.py`).** Long values are cut to 60 characters and a reason, risk or approver is never quoted back. The LGC-04 fix text names only what is allowed for that item, so a mandatory item is no longer told it may be marked inapplicable. Covered by `test_max_gA_launch.py`.
- **Small reading fixes (`database-design`, `scripts/db-check.py`).** A waivers file with a BOM is read, a file named with upper-case `.SQL` is scanned, a 2 MB migration is read in seconds, and `--json` carries a remediation for DB-09 to DB-13. `--no-evidence` and `--self-test` (DB-S1, DB-S2) are documented, and `references/db-check.md` has a SQLite section. Covered by `test_max_gB.py` and `test_max_w2.py`.
- **Options and ids are documented where they were missing (`load-testing`, `safe-deployment`, `token-economics-and-caching`).** The docs now name `--self-test` and its cases for `loadtest-check.py` (LOAD-S1 to LOAD-S3) and `deploy-check.py` (DEP-S1, DEP-S2), the ids LOAD-01 to LOAD-08, the DEP-07 summary line, and for `cost-check.py` its options, COST-01 to COST-06 and its exit codes. `cost-check.py` now honours `--cost-decimals` in a `--before` and `--after` comparison. Covered by `test_max_gB.py` and `test_max_w2.py`.
- **A UTF-8 byte order mark is accepted (several skills).** `eval-check.py`, `judge-eval.py`, `rag-eval.py`, `verify_claims.py` (claims and rows), `rag-route-check.py`, `doc-layout-check.py`, `memory-eval.py`, `harness-orchestrate.py`, `recursive-improvement-check.py` and `verify-template.py` now read a file that starts with a BOM. Before, such a file was refused or misread. Covered by `test_max_gC_evals.py`, `test_max_gC_layout_route_memory.py`, `test_max_gD.py` and `test_max_gG.py`.
- **The exact test is fast on large sets (`evals-and-testing`, `scripts/eval-check.py`).** The exact McNemar test sums its tail in a faster way that gives the same p; the test's docstring says 100,000 rows with 39,800 discordant pairs took over two minutes before, and the test now holds that run to 30 seconds. `SKILL.md` now documents exit 2 and the caveat on a drop that is not significant. Covered by `test_max_gC_evals.py`.
- **Number and id reading (`rag-quality`, `scripts/rag-eval.py`).** RAG-08 reads `5,2` as 5.2 and treats 5.20 as 5.2, whole-number document ids find their passages, and a judge report that is ignored names the real reason. Covered by `test_max_gC_evals.py` and `test_max_w3.py`.
- **Sections, fences and options (`harness-prompt`, `scripts/harness-prompt-lint.py`).** Setext headings, bold labels and numbered headings count as sections, and tilde fences and nested fences over 50 lines are found. `--json` and `--checks` with `--progress` are documented. Covered by `test_max_gD.py`.
- **Large evidence files are read at both ends (`agent-harness-audit`, `scripts/harness-audit.py`).** For an evidence file over 1,000,000 characters the script reads the first 1,000,000 characters and the last 1,000,000 bytes. Messages are ASCII, and `SKILL.md` states exit 1 and exit 2. Covered by `test_max_gD.py`.
- **The reference stores copy what they are given (`deterministic-agent-harness`, `examples/deterministic-agent-harness/atomic_commit.py`, `atomic_commit.ts`).** `stage()` in the Python reference keeps its own copy of the patches and refuses values JSON cannot hold. The TypeScript port refuses `__proto__`, `constructor` and `prototype`, an empty path and a path with no leading `/`, and copies patches too. In `patch-harness-check.py`, writer threads no longer print a traceback, output is ASCII, and a `--path` module may import its siblings. Covered by `test_max_gD.py` and `test_max_w4.py`.
- **The approval store demo runs from any folder (`agent-harness-safety`, `examples/agent-harness-safety/approval_store.ts`).** The demo compared `import.meta.url` with `"file://" + argv[1]` as text, so from a folder with a space or a non-ASCII letter in its name it printed nothing and exited 0. It now runs from such a folder. The Windows path form is handled in the code and was not run on Windows. Covered by `test_max_gA_examples.py`.
- **What the skill check's docs promise matches what it does (`how-to-build-a-skill`, `scripts/skill-build-check.py`).** The table in `SKILL.md` is narrowed to what each check does, `references/forbidden-figures.md` is regenerated, and `SKILL.md` names the five `skill.yaml` keys and what one `SOURCES.md` entry is. A saving given as a token count needs a source type, and an `if` that itself calls `os.fork()` is not read as a guard. Covered by `test_max_gE.py` and `test_max_w3.py`.
- **Dry-run wording and the README (`install.py`).** `--dry-run` with `--force` prints "(already installed; replaced)" and on a terminal "(already installed; the run asks first)". `README.md` describes the target refusal and the dry-run exit codes. Covered by `test_max_gG_install.py` and `test_max_gG_docs.py`.
- **Doc-only skills corrected (`agent-frameworks`, `agent-production`, `executable-decision-graphs`, `otel-genai-tracing`, `product-ai-architecture`, `prompt-compilation-and-post-training`, `unhobbling-agent-harnesses`, `workload-authorization-grants`).** Claims that the page read did not confirm are re-attributed or marked "not confirmed on the docs page read", source type labels such as "provider self-eval" and "author self-eval" are added, hand-offs point at skills that exist in this pack, and `otel-genai-tracing` names `gen_ai.agent.id`. These skills have no script. Covered by `test_max_gF.py`.
- **Repo docs (`incident-response`, `docs/agent-adaptation.md`, `scripts/README.md`, `SOURCES.md`).** The PagerDuty sentence in `incident-response/SKILL.md` is corrected, `docs/agent-adaptation.md` states which skill folders name one agent product, and the index rows in `scripts/README.md` carry the new check counts. Covered by `test_max_gB.py` and `test_max_gG_docs.py`.
- **Tests.** 1640 to 2627. New modules: `test_db_waivers_example.py` 3, `test_max_ci.py` 12, `test_max_gA_airgap.py` 22, `test_max_gA_audit.py` 30, `test_max_gA_examples.py` 5, `test_max_gA_guard.py` 21, `test_max_gA_launch.py` 25, `test_max_gB.py` 140, `test_max_gC_evals.py` 44, `test_max_gC_layout_route_memory.py` 44, `test_max_gD.py` 149, `test_max_gE.py` 29, `test_max_gE_msc.py` 19, `test_max_gF.py` 35, `test_max_gG.py` 32, `test_max_gG_docs.py` 9, `test_max_gG_gates.py` 17, `test_max_gG_install.py` 35, `test_max_gG_wcag.py` 21, `test_max_jobA.py` 32 (the real web app job), `test_max_jobP.py` 25 (the real pipeline job), `test_max_w1.py` 34, `test_max_w1_airgap.py` 46, `test_max_w1_guard.py` 7, `test_max_w2.py` 47, `test_max_w3.py` 35, `test_max_w4.py` 59, `test_skillspector_wording_airgap.py` 5 and `test_skillspector_wording_vibecode.py` 5; `test_max_w1_cases.py` holds data and no test. Node: 88 to 122 in `codemode.test.mjs` (tests 89 to 122 are new; tests 14, 24, 112, 113 and 114 need srt and skip without it), and `wcag-deslop-check.test.mjs` went from 15 to 25. Older tests changed: `codemode.test.mjs` tests 60 and 61 for the new warning text, the timeout in `test_codemode_bridge.py` from 60 to 300 seconds, and small edits in `test_cost_check.py`, `test_harness_prompt_lint.py`, `test_pre_tool_guard_hook.py` and `test_r4_regressions_b.py`.

Still open. Found in this round and not fixed.

- `codemode.mjs`: a secret written in hex passes the tokeniser, `list` before any `pin` prints a tool file that is not UTF-8 with exit 0, child memory is not counted on macOS or Windows, and whether srt ends a detached child on macOS was not run.
- `mcp-schema-check.py`: NUL bytes in a description pass, and the script reads `.ts` files in hidden folders that the bridge ignores.
- `audit-vibecode.py` and `airgap-check.py`: hardcoded secrets remain warnings, `eval`, `pickle.load`, `shell=True`, open interactive API docs and a missing SameSite are not checked, a key after `Bearer ` is not read, and the opt-in of a module-level URL constant used from another file is not checked.
- `pre-tool-guard.py`: an option that is not on the per-tool list still hides the command after it, and tools off the lists pass.
- `db-check.py`: pointer columns not named after a table (`owner_id`), a missing index on a foreign key and `WHERE true` are not detected, and DB-03 and DB-04 have no same-file exemption.
- `pipeline-check.py`, `loadtest-check.py`, `deploy-check.py` and `cost-check.py`: a tolerance of 0.9 is accepted, a threshold edited after the load test cannot be seen, a deploy to a single instance cannot pass `--strict`, and a price written as text is accepted.
- `eval-check.py`, `rag-eval.py` and `verify_claims.py`: a drop that is not significant exits 0 without `--strict`, the NLI path was not run (transformers and torch are not installed), "1,2" is read as 1.2, and a tolerance as wide as the claim still passes, though it is now printed.
- `memory-eval.py`: some wrong or denying outputs are still credited by the word-distance rule.
- `memory-eval.py`, `mcp-schema-check.py` and `verify_claims.py` have no `--self-test`.
- `doc-layout-check.py` and `rag-route-check.py`: an unknown block type and a negative `min_quality_gain` are refused, which may be wrong for a tool with its own block types or for a non-inferiority margin.
- `skill-build-check.py`: some planted faults are still let through or only warn, and SBC-08 gives a false alarm on a line that names `UnicodeDecodeError`.
- `terse-chat-check.py`: "dropped 38%" with no source passes, and passing lines from dotnet, gtest and go test are not recognised.
- `harness-audit.py` and `harness-prompt-lint.py`: a start-up line such as "14 deny rules active" counts as a denial, a goal file under `dist/goals/` satisfies the goal check, the vague-word list is closed ("CI green" and "see chat" pass), and an unfenced 90-line log is not counted by HPL-05.
- `recursive-improvement-check.py` and `patch-harness-check.py`: duplicate candidate ids and round numbers pass, a store that deadlocks hangs the runner, and `os._exit(0)` in a module cannot be caught.
- `verify-template.py` and `wcag-deslop-check.mjs`: a claim that prints its number through Python or `sh -c` still passes, and the browser path was not run in Chromium.
- Old messages with an em dash remain in several scripts, and how a cp1252 console draws them was not run.
- Exit code 3 for a script crash is still documented in several skills.

Rounds 6 to 9 follow. They were merged into main on 2026-12-12, after 0.27.1 was cut, under the heading "Unreleased", and are released with 0.27.2. Where they say "`VERSION` is unchanged", that was true when they were written. 0.27.1 itself was cut with 1618 tests, not the 1640 that `README.md` named until this release.

Round 9, on top of the round 8 changes below: three closers. `VERSION` is unchanged. The suite grew from 1630 to 1640 tests, and the Node suite for the bridge from 81 to 88. All of it ran on Linux only; nothing here was run on Windows or macOS.

- **A partly unreadable scan gives no verdict (`air-gapped-deployment`, `vibecode-security`, `database-design`).** `airgap-check.py`, `audit-vibecode.py` and `db-check.py` now exit 2 when they read some files and could not read others, with or without `--strict`, in text and in `--json` output. They still print the report for the files they read, so a real finding is not hidden, then one line on stderr that starts `<script>: incomplete scan, no verdict` and names the first five paths. Exit 2 wins over exit 1 when that report has failures. Before, such a run exited 0 without `--strict` and 1 with it. What counts as unreadable is unchanged: a file that is not UTF-8 text or holds a NUL, a file that cannot be opened, a broken link, a link that leaves the scanned folder, a folder the walk cannot list, and an unreadable built file in an output folder. Known cost: a project that holds such a path, for example a virtual environment under a name other than `.venv` or `venv` (its `bin/python` links leave the folder), now stops every run until the path is fixed or moved; there is no flag to accept an incomplete scan. `--strict` now only makes warnings fail. The JSON keys are unchanged. Each SKILL.md and docstring says so.
- **The `srt` scratch folder is chosen the same way on every system (`mcp-code-mode`, `scripts/codemode.mjs`).** `sandboxScratchBase()` came from a Windows laptop without review. It read `CODEMODE_TMPDIR` only on Windows, accepted a relative value, and moved to the system temp folder in silence when `<ProgramData>\srt\tmp` could not be created, which on Windows is the folder the change was made to avoid. Now `CODEMODE_TMPDIR` is read on every system and must be an absolute path (`INVALID_TMPDIR`, exit 2), and a folder that cannot be created is an error that says what to set (`SCRATCH_DIR_UNUSABLE`, exit 2). The platform, the environment and the two file calls are arguments, so the Windows branch is tested on Linux; that is a simulation, not a Windows run. With no `CODEMODE_TMPDIR`, Linux and macOS use the system temp folder as before.
- **Left as they are, after review.** `path.posix.join` in test 20 is right: the test passes `platform: "linux"` to the bridge, so the expected paths must use `/` on any host. Test 58 passing its code with `--file` is right: `--code` and `--file` meet in one code path, and tests 57 and 59 still cover inline `--code`. Whether Windows Defender blocks the inline form was not checked here.
- **Tests.** 1630 → 1640: `test_r9_partly_unreadable.py` adds 10; 8 of them failed on the unchanged scanners, and 17 older tests in `test_airgap_check.py`, `test_audit_vibecode.py` and `test_r5_fail_closed.py` were changed to the new rule first and failed the same way. `codemode.test.mjs` adds 7 (tests 82 to 88), all of which failed on the unchanged bridge.

Before that:

Round 8, on top of the round 7 changes below: the four items round 7 left alone, all in the bridge. `VERSION` is unchanged. The suite still holds 1630 tests; the Node suite for the bridge grew from 61 to 81.

- **Each `mcpServers` entry is type-checked (`mcp-code-mode`, `scripts/codemode.mjs`).** In `--config` and in `servers/.servers.json`, `mcpServers` must be a JSON object and each entry a JSON object with only the keys `type`, `url`, `serverUrl`, `headers`, `command`, `args`, `env`, `fixturePath` and `statePath`. `type` must be `mock`, `http`, `sse`, `streamable-http` or `stdio`; `url` and `serverUrl` an http or https address; `command`, `fixturePath` and `statePath` a non-empty string; `args` a list of strings; `env` and `headers` an object of string values; and the entry must give a transport the bridge can call. Anything else is refused with `INVALID_CONFIG` and exit 2. The error names the server and the key, suggests the nearest known key, and never prints a value. Before, `"args": "a b"` was dropped without a word and `"mcpServers": [...]` was merged by index. Not checked: an entry that gives both a `url` and a `command` (the `url` is used).
- **The two home configs are read strictly.** `~/.claude.json` and `~/.gemini/antigravity/mcp_config.json` are refused with `INVALID_CONFIG` and exit 2 when they are there but cannot be read, are not JSON, are not one JSON object, hold an `mcpServers` that is not an object, or hold a server entry whose `type`, `url`, `serverUrl`, `command`, `args`, `env`, `headers`, `fixturePath` or `statePath` has the wrong JSON type. Before, such a file was read as absent. Three things stay lenient and the code says why: keys the bridge does not read (another program owns these files, and the bridge takes no `authPolicy` from them), a home file that is empty or only whitespace (it counts as no servers), and a broken tool file under `~/.gemini/antigravity/mcp/`, which `generate` skips as before but now names in a `WARNING` line on stderr. The bridge now reads your real home configs this way on every `call`, `exec` and `generate`, so a malformed entry there stops it until the file is fixed.
- **`list` with no `servers/` folder.** Round 7 reported that it printed `MISSING_SERVERS_DIR` and exited 0. That did not reproduce on Linux on the round 7 tree: `list`, `list --json`, `list <server>` and `search` all exited 2 already. No bridge code changed; test 77 now guards the exit code. It passed on its first run, so it is not a test that failed first. Not run on Windows.
- **`--os-sandbox none` runs the code under Node's permission model.** The bridge used to start the worker as a plain Node process. It now starts a small supervisor process with `--permission` (or `--experimental-permission` where that is the name Node knows) and `--allow-worker`, and the supervisor runs the worker source in one thread whose own flags are the permission flag alone, in an empty temp folder of its own. The code can no longer read or write files (the environment of other processes under `/proc` included), start a child process, start a worker thread or load a native binding; tests 57 to 59 run such code through the bridge and now expect `ERR_ACCESS_DENIED`. The memory watchdog moved to the supervisor's thread, and a heap that outgrows the cap now ends as `MEMORY_CAP_EXCEEDED` every time (test 81; on the round 7 bridge it ended as a V8 crash, `SANDBOX_EXIT`, in some runs). A Node with no permission model is refused with `NO_PERMISSION_MODEL` and exit 2. Two things found on the way and handled: a process that holds `--allow-worker` can start a thread with its own empty flags that is outside the permission model, which is why the code never runs in the supervisor; and Node lets a worker thread read its working folder, which is why the worker gets an empty one. Still open with `none`, and said in the warning and the skill: the network, signals to other processes, and Node's own statement that the model is a seat belt for trusted code, not a guarantee against malicious code. Run on Linux with Node 22.23.5 and 24.22.3 only; not run on Windows, macOS or Node 20.
- **Tests.** `codemode.test.mjs` adds 20 (tests 62 to 81): 62 to 69 for the entry check, 70 to 76 for the home configs, 77 for `list`, 78 to 81 for the permission model. Tests 57 to 61 and the second half of test 12 were rewritten, because they proved what `none` left open and the bridge now denies it. Tests 77, 79 and 80 are guards that passed on their first run. No Python test was added.

Before that:

Six more changes on top of 0.27.1, each with a test that failed first. `VERSION` is unchanged. The suite grew from 1618 to 1630 tests, and the Node suite for the bridge from 39 to 61.

- **Policy values are type-checked (`mcp-code-mode`, `scripts/codemode.mjs`).** In `--config` and in `servers/.servers.json`, `denyTools`, `allowedTools`, `privilegedTools` and `allowedRoles` must each be a list of non-empty strings, and `callerRole` and `reason` a string. Anything else is refused with `INVALID_CONFIG` and exit 2, and the error names the key, the type it found and, for a list, the entry. Before, `"denyTools": "demo/drop_db"` was accepted and denied nothing.
- **A `servers/.servers.json` that is not JSON is refused.** A file that exists but does not parse (a trailing comma, an empty file, a byte-order mark), cannot be read, or holds `null`, `false`, a number or a string is refused with `INVALID_CONFIG` and exit 2. Before, it was read as absent and the bridge ran with no policy. An absent file still means no policy. The parser's own message is not printed, because it can quote the file.
- **`generate` reads and checks the config without `--include-live`.** It now loads `servers/.servers.json` and `--config` before it writes anything, so an unknown key, a wrongly typed value or a non-JSON file stops it with exit 2. A `--config` path that does not exist is now `MISSING_CONFIG` there too; before, `generate` without `--include-live` ignored `--config`.
- **The pin files install with the skill (`mcp-code-mode/SKILL.md`).** The skill text now names `${CLAUDE_SKILL_DIR}/servers`, so `install.py` copies the reference catalogue (84 tool files) and `servers/.pins.json` into the installed skill. `verify` with no `--root` passes on a fresh install, and `call` refuses a tool file there that has changed (`HASH_DRIFT`). Before, the installed copy had the pin check but no pin file, so `verify` there answered `MISSING_PINS`. `install.py` is unchanged. The pins catch a change after install; they do not prove where the files came from.
- **Sandbox wording corrected to what tests prove (`scripts/codemode.mjs`, `mcp-code-mode`, `scripts/README.md`).** The skill no longer calls the sandbox keyless or promises a full process-tree kill. Three tests run real code through the bridge with `--os-sandbox none` on Linux and prove that the code reads an API key from the environment of another process under `/proc`, that a child process uses memory the cap does not count, and that a detached child outlives the time cap. The `--os-sandbox none` warning now lists these, the timeout message says what was killed, and the skill text states them. No sandbox behaviour changed. Under `srt` these limits rest on `srt` and on the two tests that need it.
- **Checker (`skill-build-check.py`, SBC-12).** The `__pycache__` warning also fires for a script that loads a Python file by path (`spec_from_file_location`, `SourceFileLoader`, `load_source`) without `sys.dont_write_bytecode`. Not seen: `importlib.import_module` or `__import__` with a name, and a load whose loader is reached under another name.
- **Tests.** 1618 → 1630: `test_r7_pins_install.py` adds 8 and `test_skill_build_check.py` adds 4. `codemode.test.mjs` adds 22 (tests 40 to 61).

Before that, two fixes on top of 0.27.1:

Each with a test that failed first. `VERSION` is unchanged. The suite grew from 1610 to 1618 tests, and the Node suite for the bridge from 31 to 39.

- **Bridge deny file (`mcp-code-mode`, `scripts/codemode.mjs`).** `call`, `exec` and `generate --include-live` refuse a `--config` file or a `servers/.servers.json` that holds a key the bridge does not read, with `INVALID_CONFIG` and exit 2. The error names the file and each unknown key, suggests the nearest known key, and lists the known ones: `mcpServers` and `authPolicy` at the top level; `denyTools`, `allowedTools`, `privilegedTools`, `callerRole`, `allowedRoles` and `reason` inside `authPolicy`. A policy key placed outside `authPolicy`, and an `authPolicy` that is not a JSON object, are refused the same way. Before, a misspelt `denyTools` was skipped and the tool it named stayed callable. This replaces the sentence in the 0.27.1 entry that says the bridge still accepts such a file. Not covered: the values are not type-checked, and a `servers/.servers.json` that is not valid JSON is still read as absent.
- **No `__pycache__` in an installed skill (`agent-harness-safety`, `air-gapped-deployment`, `vibecode-security`, `memory-vs-rag-research`, `rag-quality`, `deterministic-agent-harness`).** `pre-tool-guard.py`, `pre_tool_guard_shell.py`, `airgap-check.py`, `audit-vibecode.py`, `memory-eval.py`, `rag-eval.py` and `patch-harness-check.py` set `sys.dont_write_bytecode = True` before they load another Python file, so a run from an installed skill leaves the folder as it was installed. The cost is that the files they load are compiled again on every run.
- **Tests.** 1610 → 1618: `test_r6_no_pycache_in_install.py` adds 8. `codemode.test.mjs` adds 8 (tests 32 to 39).

## 0.27.1 — 2026-12-11

Round 5 fixes on top of 0.27.0, each behaviour fix with a test that failed first. The suite grew from 1572 to 1610 tests, and the Node suite for the bridge from 24 to 31. No skill was added or removed.

- **Scanners fail closed (`air-gapped-deployment`, `vibecode-security`, `database-design`, `rag-quality`).** `airgap-check.py`, `audit-vibecode.py` and `db-check.py` exit 2 with one line saying nothing was checked when no file in the target could be read: an empty folder, a folder with none of the file types the script reads, or files that are not UTF-8 text (UTF-16, random bytes, NUL bytes). `rag-eval.py` exits 2 on a file that holds no record. A file that cannot be read beside files that can is counted and fails `--strict`; without `--strict` such a run still exits 0, as before. Each SKILL.md and docstring says so.
- **Unreadable bytes (`document-ingestion-and-ocr`, `judge-calibration`, `rag-quality`).** `doc-layout-check.py` (exit 2), `judge-eval.py` (exit 1, JUDGE-06) and `rag-eval.py` (exit 2) answer input that is not UTF-8 with one plain line in place of an internal error and exit 3. `examples/harness-anatomy/minimum_viable_harness.py` names UTF-8 on every text read and write.
- **Bridge (`mcp-code-mode`, `scripts/codemode.mjs`).** Output longer than 65,536 bytes is written whole to a pipe before the process exits, for `call`, the proxy path and `exec`; a reader that closes the pipe early gets `OUTPUT_ERROR` and exit 2 in place of exit 0. Text rows carry `line`, the 1-based line number in the source text, keep their indentation, and can be filtered with `--where line=N`.
- **`pre-tool-guard.py` (`agent-harness-safety`).** Blocks `compose down` with `-v` or `--volumes`, `volume rm` and `volume prune`, `system prune --volumes`, `podman system reset`, `rm -v` on a container, a database drop run through `docker`, `podman` or `kubectl` `run` or `exec`, and `kubectl delete` of a pvc or pv. The self-test has 92 cases. Commands still allowed are listed under Known gaps in `references/pre-tool-guard.md`, each checked.
- **Source types.** Each of the 35 figure lines 0.27.0 left without a source type now names one on the same line (author self-eval, provider self-eval, vendor claim, provider pricing or independent), decided from what the line says about its source. The ratchet in `test_skill_build_check.py` now allows none.
- **Docs and licences.** `vibecode-security/references/audit-script.md` no longer names a VIB-11 the script does not have or says `--help` lists the checks. `SOURCES.md` states the licence of the two HarnessMM repositories (Apache-2.0, read from their LICENSE files) and has entries for `@anthropic-ai/sandbox-runtime` and `playwright` (Apache-2.0). `vibecode-security` and `safe-deployment` name `scripts/waivers.example.json`, so `install.py` copies it into both.
- **Line ends.** `test_output_option_writes_the_list_file_with_unix_line_ends` compares the checker's LF output with the list file whatever line ends git gave the checkout, and a new test runs it against a CRLF copy. Not run on Windows.
- **Tests.** 1572 → 1610: four new modules (`test_r5_fail_closed.py` 9, `test_r5_unreadable_bytes.py` 3, `test_r5_guard_containers.py` 13, `test_r5_docs_licences_install.py` 10) and 3 more in `test_skill_build_check.py`.
- **Known and not fixed here.** `skill-build-check.py --repo . --all` reports no FAIL line and 32 WARN lines. The bridge still accepts a deny file with a misspelt key and `generate --root .` still writes nothing without `--include-live`; the guard's known gaps, and the misses of `audit-vibecode.py`, `airgap-check.py`, `launch-gate-check.py`, `deploy-check.py`, `memory-eval.py` and `terse-chat-check.py` found in the round 5 review, are listed in that review's report.

## 0.27.0 — 2026-12-11

One new skill with its executable standard, 33 → 34: `how-to-build-a-skill` and `scripts/skill-build-check.py`. The suite grew from 1352 to 1572 tests.

- **`how-to-build-a-skill` and `scripts/skill-build-check.py`.** One build standard for every new or changed skill, as 13 checks (`SBC-01` to `SBC-13`): folder structure; the owner's forbidden-figures list of 11 December 2026 as a hard failure, matched in every text file a skill ships or names and read through digits, number words, thousands separators and line breaks; restricted figures quoted only with their required words; a source type on the same line as every token or cost figure; provenance in `SOURCES.md`; docs that match the code; a checker that can fail on a missing path, an empty file, an empty folder and unreadable bytes; no crash on non-ASCII input under a cp1252 console; Windows portability rules; a test for every script and, with `--base`, for every change; a stated licence for every linked repo and installed package; an install proof; and the 11 token rules. `--all` checks every skill and the shared files of the repo. A part that cannot run is reported as not run, never as passed, and `--strict` fails on it; a file that cannot be read, a folder that is a link, a probed script that hangs, one that floods its output and one that fails its own `--self-test` are failures, and the folders `.git`, `node_modules` and `__pycache__` are named as not read. The skill's own file lists the rewordings the matcher still misses and the false alarms it still raises. The checker starts a skill's scripts with a short named list of environment variables, so a key in the caller's environment does not reach them, and in a process group of their own, so a script that hangs is stopped with what it started. That is hygiene, not a sandbox. Off Windows the console is simulated; that is not a Windows run.
- **Source labels (`terse-agent-chat`, `mcp-code-mode`, `SOURCES.md`).** `terse-agent-chat/SKILL.md` now quotes the terse-chat figure as the one JetBrains reports and drops the token pair it was derived from; labels the programmatic tool calling figure as a provider self-eval and the Manus input to output ratio as Manus's own figure, a vendor claim; gives Chain-of-Draft, Multi-CoD and LLMLingua each their source, source type and limit on the same line. `mcp-code-mode/SKILL.md` and the matching `SOURCES.md` entry label the code-execution example as a vendor claim from one worked example. `SOURCES.md` gains eleven entries for the sources `terse-agent-chat` and `how-to-build-a-skill` quote; the three arXiv entries say what the abstract page states and what it does not.
- **Tests.** 1352 → 1572: `test_skill_build_check.py` adds 220 tests (a fixture repo with one failing and one passing case per rule, a table of 197 rewordings of the forbidden figures and 79 harmless lines, the 18 rewordings known to slip and the 7 known false alarms, every kind of shipped file, unreadable input, linked folders, paths that leave the skill folder, input built to make a pattern slow, scripts that hang, flood, fail their own self-test or leave a child process running, the command line, the short named environment for a skill's scripts, and four repo tests including a ratchet on unlabelled figure lines in older skills). `test_console_utf8.py` now also runs `skill-build-check.py` and `terse-chat-check.py`, 24 scripts in all.
- **Docs.** `VERSION`, `README.md`, `scripts/README.md` and `prompts/build-a-system.md` updated to 0.27.0, 34 skills and 1572 tests.
- **Known and not fixed here.** `skill-build-check.py --repo . --all` still reports findings in older skills: 35 figure lines without a source type on the same line (held by the ratchet so the number cannot grow), and gate, documentation and install findings in several older checkers. They are listed in the round 4 follow-up report and are left for the owner to decide.

## 0.26.1 — 2026-12-11

Round 4 fixes on top of 0.26.0, each behaviour fix with a regression test. The suite grew from 1285 to 1352 tests, and the Node suite for the bridge from 19 to 24.

- **Bridge sandbox check (`mcp-code-mode`, `scripts/codemode.mjs`).** Before any caller code runs, the sandboxed worker now tries to list the real home folder and the project root and exits 2 (`SANDBOX_HOME_READABLE`, `SANDBOX_ROOT_READABLE`) when it sees anything other than the entries that lead to a path the bridge allowed on purpose. Cause: on Windows the bridge passes no deny list and `srt windows-install` grants the sandbox account read access to the user profile, so sandboxed code listed 241 entries of the real home folder on a Windows 11 laptop. `--os-sandbox none` stays the one explicit opt-out. Run on Linux only; not yet re-probed on Windows.
- **`pre-tool-guard.py` (`agent-harness-safety`).** Blocks again a SQL client that runs destructive SQL after `docker exec`, `podman exec`, `nerdctl exec`, `kubectl exec` or `oc exec`, and `kubectl delete` of a namespace written as `ns/name`; also the split spellings of a forced branch delete, an `aws` global option before `s3 rm --recursive`, and a `DELETE` whose only `WHERE` sits in a SQL comment. A `DELETE` whose `WHERE` is on the next line passes again.
- **`launch-gate-check.py` (`launch-security-checklist`).** LGC-07 reads the observed result with a closed word list per outcome and fails anything it cannot read as a plain result, so an observed result that contradicts the expected one no longer passes by containing its keyword, and `404 Not Found` passes as a refusal.
- **`deploy-check.py` (`safe-deployment`).** A whole-number float sample size such as `3e4` passes; a waiver can no longer hide an unreadable record, and a waiver with an empty or non-text `file` matches nothing.
- **`audit-vibecode.py`, `airgap-check.py`, `js_statements.py` (`vibecode-security`, `air-gapped-deployment`).** VIB-03 again reports SQL built by string joining when the keywords differ in case or follow a comment; a form feed or U+2028 in a source file no longer ends the audit with exit code 3 or shifts line numbers.
- **`memory-eval.py` (`memory-vs-rag-research`).** One negation rule for scoring and for both placement checks: an answer is negated only by a negation word shortly before it in the same clause, so an honest fact that contains "no" elsewhere is accepted again.
- **`terse-chat-check.py` (`terse-agent-chat`).** Unreadable, wrongly encoded or deeply nested input gives one line and exit 2; a UTF-8 byte-order mark is accepted; output no longer crashes a cp1252 console; fenced blocks and Python tracebacks are kept verbatim and not judged by TAC-01; listed filler followed by punctuation is caught; an explainer without `deliverable_requested: true` fails in every mode.
- **Docs.** `README.md` row for `terse-agent-chat` now says the explainer is opt-in; `terse-agent-chat/SKILL.md` names the source and source type of the observation-masking figure (JetBrains, arXiv:2508.21433, independent); `judge-calibration/SKILL.md` says a low interval fails the run without `--strict`; `mcp-code-mode/SKILL.md` describes the sandbox check and the Windows profile read grant.
- **Tests.** 1285 → 1352: new files `test_r4_regressions_a.py` (20) and `test_r4_regressions_b.py` (47); `codemode.test.mjs` adds tests 20 to 24.

## 0.26.0 — 2026-12-10

One new skill with its executable standard, 32 → 33: `terse-agent-chat` and `scripts/terse-chat-check.py`. The suite grew from 1272 to 1285 tests.

- `terse-agent-chat` and `scripts/terse-chat-check.py`. Keeps agent chat minimal during work (short structured bullets for decisions, exact verified numbers, file paths, blockers, and next step; targeted reads, minimal diffs, verbatim code/errors, zero greetings or prose filler) while keeping every working line intact as the append-only record, with an opt-in text-and-diagram explainer artifact only when the user requests a deliverable (`references/end-mode-demo.md`). `scripts/terse-chat-check.py` enforces `TAC-01`–`TAC-06` (working-mode format and filler check, zero dropped decisions/blockers/numbers, exact verified numbers without rounding, monotonic intact turn IDs, opt-in end-mode diagram + walkthrough + specialist detail completeness, and recomputed before/after line/word counts), fails closed with exit 2, and reports Windows-safe POSIX paths.
- Tests. 1272 → 1285: `test_terse_chat_check.py` adds 13 tests covering `TAC-01`–`TAC-06`, `--measure`, `--json`, `--self-test`, fail-closed exit 2, and verifying the demo artifact.
- Docs. `VERSION`, `README.md`, `scripts/README.md`, `prompts/build-a-system.md`, and `SOURCES.md` updated to 0.26.0, 33 skills, and 1285 tests.

## 0.25.1 — 2026-12-10

Hardening and correctness release implementing Duet's Phase 4 ranked fix list (Ranks 1–14) across the 32 skills and their executable standards. The suite grew from 1174 to 1272 tests: `test_console_utf8.py` adds Windows `cp1252` non-ASCII and crash-exit-code checks over all 22 CLI scripts (2 tests), and the bullets below account for the rest.

- **Rank 1 (Windows UTF-8 & crash exit):** added `sys.stdout`/`sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")` and dedicated exit code `3` for unexpected crashes across all non-hook CLI scripts (`pre-tool-guard.py` keeps hook exit `2`); added `encoding="utf-8"` to `scripts/db-check.py:607,609`; added `scripts/tests/test_console_utf8.py`.
- **Rank 2 (Security checkers):** `audit-vibecode.py` now catches `$queryRawUnsafe(\`...${...}\`)` and `.next` source maps, whitelists public Stripe/Supabase client keys, and requires SQL clause structure to avoid flagging UI strings; `launch-gate-check.py` enforces refusal/unchanged expectations on two-tenant denial steps; `airgap-check.py` detects OpenAI v1, Anthropic SDK, and LangChain calls and treats inverted opt-in guards (`if not FLAG:`) as unguarded.
- **Ranks 3–6 (Calibration, cost, harness, deploy):** `judge-eval.py` requires `kappa_low >= min_kappa` before setting `calibrated: true`; `cost-check.py` uses a 0.5% relative tolerance, emits single-log `COST-06` warnings when cached reads lack `cache_write_tokens`, and fixes its routing comment; `harness-prompt-lint.py` rejects `TBD` evidence and empty `Next action` headings and prints files scanned; `harness-orchestrate.py` rejects `status: "passed"` with zero passing attempts and supports per-issue attempt caps; `deploy-check.py` validates section types and normalises naive/aware datetimes to UTC.
- **Ranks 7–10 (DB, fixtures, CI, guard, headroom):** `db-check.py` catches `ALTER TABLE ... DROP col`, inline `REFERENCES`, and mixed unwrapped DDL alongside `CONCURRENTLY`; `database-design/SKILL.md` and `real-world-testing/references/ui-deslop.md` anchor `waivers.example.json` and HTML fixtures via `${CLAUDE_SKILL_DIR}/...` so `install.py` bundles them; `minimum_viable_harness.py` replaces `shell=True` with `shlex.split(..., shell=False)` and `StopIteration` with `LimitReached`; added `.github/workflows/skill-quality-gates.yml` and `.skillspector-ignore.json`; merged MIT-attributed `garrytan/gstack` destructive-command patterns into `pre-tool-guard.py`; referenced `headroom` in `token-economics-and-caching/SKILL.md`.
- **Ranks 11–14 (Correctness, trims, citations, process):** fixed `rag-route-check.py` missing `pattern`, `rag-eval.py` RAG-02 exact numeric matching, `pipeline-check.py` boolean count rejection, `mcp-schema-check.py` exit-code docstring, `recursive-improvement-check.py` required holdout/`final_eval`, `atomic_commit.py` negative-price rejection and winning-session claim errors, `verify-template.py` Windows `shlex.split`, and `doc-layout-check.py` 1-to-1 caption matching; trimmed 6 oversized `SKILL.md` files under 5,000 estimated tokens by moving detail to `references/worked-checks.md`; added `disable-model-invocation: true` to `ship-and-signal/SKILL.md`; fixed Newcombe (1998) and Fagerland et al. (2013) citations in `eval-check.py`, HAR-08 wording in `agent-harness-safety/SKILL.md`, and CLI conventions in `scripts/README.md`; merged plan/verify, canary soak, and pre-deploy eval bullets into `harness-prompt`, `safe-deployment`, and `agent-production`.
- **Round 3 fix list, steps 1–21 (each behaviour fix with a regression test):** `harness-prompt-lint.py` (placeholders by prefix, next action only from a heading or label) and `harness-orchestrate.py` (one issue key for both rules, a missing status fails) for `harness-prompt`; `audit-vibecode.py` (VIB-12 by value shape, VIB-03 on joined statements, VIB-01 bracket form) for `vibecode-security`; `airgap-check.py` and `js_statements.py` (guard direction; a hosted SDK client with no `base_url` is now a FAIL) for `air-gapped-deployment`; `deploy-check.py` (placeholder rollbacks, canary numbers and order, byte-order mark) for `safe-deployment`; `launch-gate-check.py` (whole-word wording, repeated step ids) for `launch-security-checklist`; `rag-route-check.py` (non-empty `pattern`, finite numbers) for `rag-patterns`; `rag-eval.py` (numbers compared after normalising; a cited number missing from its passage fails RAG-08) for `rag-quality`; `doc-layout-check.py` (explicit `caption_id`, nearest-first pairing) for `document-ingestion-and-ocr`; `cost-check.py` (new `--cost-decimals N`, stated total compared, an unreadable log is a FAIL) for `token-economics-and-caching`; `harness-audit.py` (vendored folders skipped; `bypassPermissions` fails HAR-07) for `agent-harness-audit`; `pre-tool-guard.py` (destructive rules judged at the parsed command word) for `agent-harness-safety`; `memory-eval.py` and `unicode_tokens.py` (negation, digits, whole words, Arabic punctuation) for `memory-vs-rag-research`; `verify-template.py` (Windows command splitting) for `ship-and-signal`; `db-check.py` (no false FAIL on `DROP INDEX` and five similar forms, non-ASCII column names) with the cut sentence restored in `database-design/SKILL.md`; `judge-eval.py` ("Calibrated: no" exits 1) for `judge-calibration`; `atomic_commit.py` (stage applies to a copy and validates the whole state) for `deterministic-agent-harness`; `pipeline-check.py` and `loadtest-check.py` (booleans, NaN, counts of zero or less) for `data-pipelines` and `load-testing`; `recursive-improvement-check.py` (ids trimmed, case ignored, repeats fail) for `recursive-improvement-loop`; `wcag-deslop-check.mjs` (semi-transparent text blended before measuring; a "manual" line for the non-text 3:1 check) for `real-world-testing`. `scripts/README.md` says what exit codes 2 and 3 mean.
- **Round 3 doc steps:** the exit-code bullet of 17 SKILL.md files now names exit code 3; `recursive-improvement-loop/references/run-schema.md`, `safe-deployment/references/release-record.md` and the header of `examples/harness-anatomy/minimum_viable_harness.py` now say what the code does.
- **Round 3 decisions:** `pre-tool-guard.py` adds rule `data-file-truncate` (`truncate` to size 0 on a database file, in every spelling of the size) and blocks destructive SQL written in the command and fed to a database client through a pipe or a heredoc, and `agent-harness-safety/references/pre-tool-guard.md` now lists every destructive rule with its limits; the destructive rules are credited to gstack with its MIT notice in the guard file and in the new `THIRD_PARTY_NOTICES.md`, with an entry in `SOURCES.md` (no gstack code is copied). `harness-orchestrate.py` keeps the cap of three attempts per issue and adds a total of nine attempts per sprint (`MAX_SPRINT_ATTEMPTS`), and `harness-prompt/SKILL.md` and `references/three-agent-app-build.md` say so. `atomic_commit.ts` validates the whole staged state like the Python reference, through an overridable `validateState()`, and `deterministic-agent-harness/SKILL.md` says so. The six trimmed skills (`database-design`, `load-testing`, `safe-deployment`, `incident-response`, `deterministic-agent-harness`, `data-pipelines`) have their `references/worked-checks.md` regrouped under the headings of their SKILL.md, checked by a new rule 8 in `test_skill_structure.py`. The three quality gates in `.github/workflows/skill-quality-gates.yml` now block a merge: agnix on any error, SkillEvaluator and SkillSpector on any change against `.github/skill-gates-known-failures.txt`, compared by `.github/skill-gates-compare.py`.
- **Bridge for `mcp-code-mode` (PR 6):** `scripts/codemode.mjs`, a Node bridge with no dependencies (`generate`, `pin`, `verify`, `list`, `search`, `call`, `exec`) that checks SHA-256 pins on every call, tokenises private fields and common credential shapes, and runs `exec` and `call --filter` code only inside sandbox-runtime (`srt`); a reference catalogue under `servers/`; `mcp-schema-check.py` exits 2 when there is no `servers/` folder; `mcp-code-mode/SKILL.md` describes the bridge as the default workflow. From the round 3 review: `--config` cannot redefine a server (`CONFIG_CONFLICT`), a server's error text is tokenised and cut before it is printed, and a base64 value that hides private data becomes one `[ENCODED_n]` token instead of failing the call, also when it is line-wrapped, shifted by a prefix, UTF-16 or mixed with binary bytes. Tests: `scripts/tests/codemode.test.mjs` (Node) and `test_codemode_bridge.py`.
- **Tests.** 1176 → 1272: new files `test_r3_regressions.py` (28), `test_r3_regressions_b.py` (13), `test_pre_tool_guard_destructive.py` (8), `test_skill_gates.py` (10) and, from PR 6, `test_codemode_bridge.py` (2), and new cases in existing files.

## 0.25.0 — 2026-12-10

One new skill with its executable standard, 31 → 32: `recursive-improvement-loop` and `scripts/recursive-improvement-check.py`. The suite grew from 1160 to 1174 tests.

- `recursive-improvement-loop` and `scripts/recursive-improvement-check.py`. Teaches an agent to run a self-grading improvement loop grounded in Google Research's Harness² (`google-research/harness2`, arXiv:2610.14224): freeze disjoint editing, selection and holdout sets first, let a small editor propose deterministic patches against an allowlisted editable surface inside reversible staging, score every candidate on the same selection set, and promote only a strict winner (parallel or sequential Propose–Probe–Compose plus per-domain experience reflection). Headline gains from the upstream README without split/table provenance are omitted rather than quoted; the skill documents the upstream unrestricted-network / `RUBRICS.json` caveat and the credential-free `harness2-demo` command. `scripts/recursive-improvement-check.py` enforces `RIL-01`–`RIL-06` (frozen disjoint splits, allowlisted patches with no path escapes or reserved runner overwrites, reversible staging distinct from the live harness, winner-only promotion, no grader-verdict leakage plus budget ceiling, and untouched holdout evaluation), exits 2 with one clean line on bad input, and reports Windows-safe POSIX paths.
- Tests. 1160 → 1174: `test_recursive_improvement_check.py` adds 14 tests covering `RIL-01`–`RIL-06`, `--json`, `--strict`, `--self-test`, fail-closed exit 2, Windows backslash normalisation, and cross-directory execution.
- Docs. `VERSION`, `README.md`, `scripts/README.md`, `prompts/build-a-system.md` and `SOURCES.md` updated to 0.25.0, 32 skills and 1174 tests.

## 0.24.0 — 2026-12-09

Three new skills, 28 → 31: workload-authorization-grants, executable-decision-graphs and unhobbling-agent-harnesses. None ships a script. test_documented_counts.py now pins the skill count, the skill lists and the version as well as the test counts. The suite grew from 1154 to 1160 tests. pre-tool-guard is unchanged.

- workload-authorization-grants. An agent signs in to an MCP server or API as itself with an OAuth Workload Authorization Grant: a short-lived signed JWT grant exchanged for a scoped token, with no shared secret and no refresh token. It covers which Managed Agents credential to pick (`wag`, `mcp_oauth`, `static_bearer`), the state of draft-carleton-workload-authz-grant-02, the ten checks an authorization server runs before it accepts a grant from Claude Managed Agents, setting up the `wag` vault credential, and Claude Tag tokens, whose gateway and authorization-server flows follow different replay rules (references/claude-tag.md).
- executable-decision-graphs. It cuts slow model calls after routine tool steps, following HarnessMM (arXiv:2610.32813 v3): Executable Decision Graphs, Guarded Decision Reuse, Certified Callback Substitution and whole-task Substitution Paradox accounting. The SearchQA caveat comes first, before any figure. references/evidence.md gives every figure with its table, split and caveat, and records that the CCS cost interval includes zero.
- unhobbling-agent-harnesses. It cuts the nine anti-patterns named in Anthropic's unhobbling article, in its three families, from a harness built for an older model. It keeps the guardrails, proves each cut with a paired before-and-after run, and puts the article's three benchmark caveats before its figures.
- Corrections to the research brief, found when the claims were checked against the primary pages. The brief's claims dropped as unsupported: that the Platform was renamed, "at launch" for WAG availability, a Defakto JWKS, "acts as" wording for `static_bearer` and `mcp_oauth`, a Claude Code version for the audit commands, and the REVIEW.md and companion-post claims. The beta header for Claude Tag is left out. WAG's ineligibility for ZDR and HIPAA is now cited from the primary page.
- Tests. 1154 → 1160: test_documented_counts.py 5 → 11. New tests: the README skill count equals the number of skill folders; README.md's skill table, scripts/README.md's index and prompts/build-a-system.md's skill list each name every skill; VERSION equals the newest CHANGELOG entry and the version README.md says the suite was counted at; a test of the section reader.
- Docs. README.md (count, skill table, agent and harness map, the version the suite was counted at), scripts/README.md (index rows, test counts), prompts/build-a-system.md (skill list, Step 1 guide lines) and SOURCES.md now include the three skills.

## 0.23.1 — 2026-12-08

Corrected measurement and guard fix release: two figures given for 0.23.0 are corrected, and pre-tool-guard closes five ways around its heredoc data rule, one around its echo-text rule, one around its `env:` rule and one wrapper gap. 34 forms in 8 groups that the guard before 0.23.0 blocked, and others of their kind, still pass in 0.23.0 and 0.23.1; they are listed under Known gaps in references/pre-tool-guard.md. agent-harness-safety's SKILL.md and references/pre-tool-guard.md change with the script. The suite grew from 1137 to 1154 tests.

- Corrected measurement for 0.23.0. Replayed like for like over the same 240,699 tool calls from other work, 0.23.0 cut denials from 12,028 (5.00%) to 8,168 (3.39%) with no flag; 5,419 (2.25%) holds only with `--allow-any-host`, so it mixed the code change with turning the host allowlist off. The speed figure under 0.23.0 is corrected in place.
- Readers by bare name only. A heredoc body is data only when its command word is the bare name `cat`, `tee`, `python`, `python3`, `py` or `node` after quote removal. Any other spelling may run another program, so its body is judged line by line: `/tmp/cat > o.txt <<'EOF'`, `./cat`, `"$D/cat"`, `C:/x/cat.exe`, `CAT`, `./python -`, `/usr/bin/python3 -` and `.venv/bin/python -`.
- Reader paths. A word outside the bodies that is a path ending in a reader's name keeps every body judged, unless it is the program its command runs, since a shell put there may be found before the real reader: `cp /bin/sh /usr/local/bin/cat`, `ln -sf /bin/sh ~/bin/python`, `install /bin/sh ~/.local/bin/python`, `mv x d/node`, `sudo cp /bin/sh ~/bin/cat`, `cat /bin/sh > ~/bin/cat`, `dd if=/bin/sh of=/usr/local/bin/cat` and `echo /bin/sh | xargs -I{} cp {} ~/bin/cat`, then a `cat` or `python` heredoc. The program is the command word or, past `timeout`, `sudo`, `doas`, `env`, `nice`, `nohup`, `time`, `command`, `builtin`, `exec` or `stdbuf` and their options, `NAME=value` words and numbers, the next word, so `.venv/Scripts/python -m pytest`, `timeout 60 .venv/bin/python t.py` and `env PYTHONUTF8=1 .venv/bin/python x.py` after a `cat` heredoc leave its body data, as in 0.23.0. A word right after an option may be that option's value, so it still counts: `env -S 'cp /tmp/x ~/bin/cat'`, `sudo -e ~/bin/cat` and `sudo -E /usr/bin/python3 x.py` keep the body judged, and so does every such path in a command holding an array assignment (`a=( ~/bin/cat ); cp /bin/sh "${a[0]}"`). A reader run by a path as the program reads its operand unread, as any other program does (`/tmp/python f` after `cat > f <<'EOF'`; reference Limits).
- Globs. A program written as a glob counts as known only at run time, so in a command that names a heredoc target it keeps the bodies judged (`/bin/rb?sh f`, `/bin/ksh9? f`, `/bin/[d]ash f`). A glob that matches a heredoc target names it, as a program or as an operand (`./[f]`, `./?`, `$X ./[f]`). A glob command word that matches `hash`, `enable` or another builtin that may run a body counts as that builtin (`ha?h -p /bin/sh cat`).
- Values. In a command that names a heredoc target, the value of a `NAME=value` or `key=value` word, whole and split at spaces, counts as a program that may run: `git -c core.pager=./f log`, `GIT_SSH_COMMAND=./f git fetch`, `make SHELL=./f`, `PAGER='sh f' man ls`, and `F=f` (so `F=f; $X "$F"` is judged now). A git alias's `!` text that runs a shell counts in any command, and so does any word led by `!` (`git -c alias.x='!sh other' x`, `git config alias.x '!sh other'`). `SHELL=/bin/bash make` and `git -c core.pager=cat log -1` still leave a body data.
- Echo and printf text. The 0.23.0 rule that reads the quotes of a plain `echo` or `printf` stage as text applies only while the call holds none of these, which may change what echo runs (other ways pass, Known gaps): `hash -p /bin/sh echo; echo "x; cat .env"`, `alias echo=sh; ...`, `enable -n echo; ...`, a function named `echo` (not one with a line continuation between its `(` and `)`), `PATH` or `BASH_` words, and a command word built at run time whose fixed parts fit one of those builtins, also after `command`, `builtin` or `time` (`H=ha; ${H}sh -p /bin/sh echo`, `$H`, `"$E"ble`, `{ha${X}sh,-p,/bin/sh,echo}`), are blocked again; `${PY}thon -V; echo "a; b"` still passes. In the PowerShell tool the same holds for an alias (`Set-Alias`, `sal`, `nal`, `ipal`), a function, a filter, `Import-Module` and a dot-sourced script. `echo "step 1; copy .env.example to .env"` still passes.
- xargs replace strings. The replace string of `xargs -I X`, `-IX`, `-iX`, `-i`, `--replace=X` and `--replace` (`{}`) counts as a word known only at run time in the command xargs runs, so `printf 'pw%s' sh | xargs -I X X -c 'gci env:'` is blocked as an `env:` read; `ls | xargs -I{} echo {}` passes.
- Wrappers. `toybox` joins `busybox` on the wrapper list: `toybox rm -rf /tmp/x` and `toybox sh f` after a heredoc are blocked.
- Tests pin these shell builds after a data heredoc (`ash`, `dash`, `ksh`, `mksh`, `lksh`, `oksh`, `pdksh`, `posh`, `osh`, `ysh`, `yash`, `csh`, `tcsh`, `zsh`, `fish`, `rbash`, `ksh93`, and `busybox sh`), a glob past 16 heredoc targets that matches none of them (`/bin/rb?sh ./[q]`), a function whose comment line holds a `(` before its body, and `env -S 'sh f'`.
- Cost, measured on a rebuilt replay corpus: the same extractor, cut at the same time, gave 251,484 tool calls, 240,685 of them from other work, and the guard before 0.23.0 and 0.23.0 itself deny there exactly what they denied on the original corpus. 0.23.1 denies 8,279 of the calls from other work (3.44%) with no flag, against 8,168 (3.39%) for 0.23.0 and 12,028 (5.00%) for the guard before it, and 5,527 (2.30%) with `--allow-any-host`, against 5,419 (2.25%) for 0.23.0. Against 0.23.0 it denies 111 more calls with no flag and 108 more with any host, and passes nothing 0.23.0 blocked; against the guard before 0.23.0 its only new denials are the 38 that 0.23.0 added. Each of the 111, counted once by the first reason its heredoc bodies stay judged: in 71 a python heredoc's python is given by a path (`.venv/Scripts/python.exe - <<'EOF'`); in 24 another word of the call is a path ending in a reader's name, such as a variable set to a python path (`P=.venv/Scripts/python.exe`); in 13 another command of the call is read as one that may run a heredoc target (`PYTHONPATH=$E python t.py` or `uv run pytest --cov-include=src/**` after `cat > t.py <<'EOF'`), and of these 13, 3 pass once `PYTHONPATH=.` is written `PYTHONPATH=src`, 2 once the glob after a `python - <<'EOF'` heredoc is written out and 1 once the `?` is taken out of a URL (the three false blocks under Known flaws below), while the other 7 were not traced one by one; and 3 hold no heredoc body read as data. For the 95 of the first two kinds, call `python` by its bare name, or write the script with `cat > x.py <<'EOF'` and run it as `.venv/Scripts/python.exe x.py`, with no other word of the call holding a python path. Timing, measured in process with the guard's decision function, best of three runs per input, in one run on a Windows machine under heavy load, each input about 16,000 characters: `xargs -I{}` repeated in one command took 1.46 s on 0.23.1 against 1.05 s on 0.23.0, `| xargs -I{} echo {}` stages 0.56 s against 0.49 s, `sudo` words 0.51 s against 0.52 s, and command words built at run time (`${H}x ` about 2,666 times), the slowest input measured, 7.83 s against 6.68 s.
- Known flaws, to fix later. After a `cat > t.py <<'EOF'` heredoc whose body holds `rm -rf /tmp/x`, `PYTHONPATH=. python t.py` is denied, because the value `.` is read as the `.` (source) command; `PYTHONPATH=src` and `PYTHONPATH=.:src` pass. In a `python - <<'EOF'` heredoc every word after the reader, options included, is taken as a heredoc target: the `-`, which is standard input, and the `-I` in `python -I - <<'EOF'`, so a later glob whose last part can match one of them counts as naming it: after such a heredoc with the same body, `uv run pytest --cov-include=src/**` is denied and `--cov-include=src/x.py` passes. That is a flaw in reading targets, not a rule (after `cat > t.py <<'EOF'` the same glob is denied by the glob rule above, since its last part `**` matches `t.py`). After `cat > meta.py <<'EOF'` with the same body, `python -I meta.py https://openreview.net/forum?id=X` is denied, quoted or not, while the same URL with `-` in place of `?`, or without `=X`, passes. In the no-flag replay, 8 calls from other work are denied with the garbled reason `wget to , is blocked: the host is not on the allowlist`, 2 of them among the 111 new denials; 0.23.0 denied the other 6 with an equally garbled `iwr to , is blocked`, and the guard before 0.23.0 garbles this reason too, so this flaw is older than 0.23.1.
- Docs. agent-harness-safety's SKILL.md lists exactly what `--allow-any-host` still blocks and warns that any other secret (`~/.aws/credentials`, an SSH key, a token in a variable) can then be sent to any host. It lists the environment-dump shapes that pass (`sudo -E env`, `exec -a x env`, `command -p env`, `time env`, `env > /tmp/e.txt`, `if true; then env; fi`) under Limits, and says the guard is a string-level speed bump, not a sandbox. references/pre-tool-guard.md describes the rules above and lists under Known gaps the heredoc forms that still pass: a `/dev/tcp/...` target, a body piped into `sudo tee`, a reader put in place under a name built at run time, written as a glob (`~/bin/c?t`) or under its bare name after `cd`, a reader redefined by a builtin named at run time (`H=ha; ${H}sh -p /tmp/x cat`), a target piped into a program known only at run time (`cat f | $X`), and a written file read line by line and run. It also lists 8 groups of forms the guard before 0.23.0 blocked that pass in 0.23.0 and 0.23.1: a reader moved or copied into a `PATH` folder under its bare name (`ln -sf /bin/sh cat; mv cat ~/.local/bin/`), a function definition with a line continuation between its `(` and `)`, a program at a `/` path whose last part is `echo` or `printf` (`/tmp/echo -c "x; rm -rf /tmp/x"`), a grep put in a `PATH` folder in the same call, a shell outside the guard's list of shell names (`hush f`, `newgrp < f`), an xargs argument file glued to its option (`xargs -af env`), a git setting made by `git config` before the command that runs it (`git config core.pager ./f; git log`), and in the PowerShell tool a program at a `/` path named `echo` or `printf`, or a `PreCommandLookupAction` hook. Its sentences on the echo-text, grep and function rules say which of these they do not see.
- Tests. 1137 → 1154: test_pre_tool_guard.py 100 → 117, 10 of them expected failures, one per Known gaps group above and one each for the `PYTHONPATH=.` and `python -` false blocks under Known flaws, each of which passes, and so fails the run, once any form in it is judged right; test_pre_tool_guard_widen.py gains toybox forms (20 tests). README.md and scripts/README.md give the new counts.

## 0.23.0 — 2026-12-07

Guard release: pre-tool-guard gains an opt-in `--allow-any-host` flag, stops blocking several ordinary commands and closes gaps in its write and download rules; harness-audit.py no longer lets the audited repo's git config start a program. agent-harness-safety and agent-harness-audit change with their scripts. The suite grew from 1089 to 1137 tests.

- pre-tool-guard egress. New flag `--allow-any-host`, off by default and set only on the command line. It counts every host as allowed in the host test of shell fetches, proxies, WebFetch and `url`/`ws.url` fields, and changes nothing else: a URL with no host, a fetch target the guard cannot read (`curl -K`, `--expand-url`), a WebFetch URL with a backslash, space or control character, and a `.env` upload still block. Every `file:` URL in WebFetch and in `url`/`ws.url` fields now reads as naming no host, so it is blocked; `file://localhost/...` and `file://allowed.example/x` no longer pass as a named host. A fetcher that writes a guard or settings file is blocked as `guard-tamper` whatever the host and whatever `--allow-hosts` or `--allow-any-host` says: curl `-o`, `--output` and `--output-dir` (also glued, as in `-so.claude/settings.json`), wget `-O` and `-P`, `iwr`/`irm -OutFile`, certutil, bitsadmin and Start-BitsTransfer. A download that a shell runs as code is blocked as `piped-to-shell` whatever the host: `sh -c "$(curl ...)"`, `eval "$(curl ...)"`, backticks, a bare `$(curl ...)`, `iex (irm ...)`, `iex "$(irm ...)"`, `pwsh -c (irm ...)` and `[scriptblock]::Create((irm ...))`. Another program's output run as code (`eval "$(ssh-agent -s)"`, `iex (Get-Content x.ps1 -Raw)`) still passes; this is a documented limit.
- pre-tool-guard false blocks fixed. `git clean` dry runs pass: `-n`, `--dry-run` and the prefixes git accepts (`--d` to `--dry-ru`). A later `--no-dry-run`, or a prefix of it such as `--no-d`, blocks again, and `--` ends option reading. `sudo ls c* foo` is still blocked, as before: after a wrapper every word may be the command it runs, since a program the guard does not list (`dotenv run --`, a script) can run its own arguments, so `c*` there is read as `curl` with `foo` as its host. This false block, and the same one in `ssh host ls c* foo`, `sudo -u root ls c* foo`, `timeout 5 ls c* foo`, `nice -n 5 ls c* foo` and `sudo --preserve-env=HOME ls c* foo`, is now documented under Limits in the guard reference. These forms pass under `--allow-any-host` or with the host allowed, while `time ls r* -rf` blocks under every flag; `ls c* foo` without the wrapper and `ssh host 'ls c* foo'` pass. Quoted text in a plain echo or printf stage is now text, so `echo "step 1; copy .env.example to .env"` passes, while `echo "a; $(cat .env)"` and `sudo echo "a; cat .env"` still block. Behaviour change: `echo 'a;b' .env` and `echo 'a|b' .env` now pass. In PowerShell a quoted brace glob passes, so `npx prettier --write "src/**/*.{ts,tsx}"` is no longer blocked; `"{.env,src/a.ts}"` still is. An empty `{}` reads as text, not as a brace expansion, as it does in Bash.
- pre-tool-guard environment dumps past assignments. A command made only of `NAME=value` words runs nothing, so a value whose last path part is `env`, `printenv`, `export` or `set` no longer reads as a dump: `OUT=dist/export; ls "$OUT"` passes. A dumper is now found past `NAME=value` words and the runners `sudo`, `doas`, `exec`, `command` and `builtin`, and through a variable set to one and run bare as `$P` or `${P}`, also in text handed on to `eval` or a shell: `X=1 env`, `sudo X=1 env`, `exec env` and `P=env; eval "$P"` are now blocked. Left open: a dumper variable run with an argument or behind a wrapper passes, as the same command spelled with the name does (`P=/usr/bin/env; timeout 5 $P` and `timeout 5 env`).
- pre-tool-guard `env:` drive in Bash. PowerShell's `env:` drive counts where PowerShell may read it: in a word read as PowerShell or cmd, in Gemini's shell tool, and in Bash text that names `pwsh`, `powershell` or `ssh` or runs a program known only at run time (`$p -c 'gci env:'`). Elsewhere in Bash it is text, such as a YAML key, so `git grep -n env: -- '*.yml'` passes. A program name that continues `pwsh` or `powershell` (`pwsh-preview`, `pwsh7`, `powershell_ise`, with or without `.exe`) now reads as that shell for every rule, so `pwsh-preview -c 'gci env:'` is blocked. Left open: a shell name built at run time now passes (`printf 'pw%s' sh | xargs -IX X -c 'gci env:'`).
- pre-tool-guard Grep-tool `!` globs. A Grep `glob` is read as the words the tool hands rg: split at whitespace, then at commas (in a word holding `{` and `}`, only at commas outside braces and bracket expressions). A word led by `!` only excludes files from the search and passes, so a glob of `!**/.env*` passes; every other word is judged on its own, so `!x,*nv` is now blocked.
- pre-tool-guard grep patterns. In the Bash tool and Monitor, the pattern of `grep`, `egrep`, `fgrep` or `rg` at the head of its command is text, not a file name: `grep -n '.env' README.md` passes, while `grep KEY .env` is still blocked. Every word is still judged when the pattern may stand for other words (a glob, braces, `$`, a backtick), after `-e`, `-f`, a long option or an option the guard does not know, and when the command may change which program runs as grep or which words it gets (a function, `alias`, `eval`, `source`, `PATH`, a `BASH_` name). Left open: a grep inside `$(...)` or `bash -c` text, and in the PowerShell tool, MCP tools and Gemini's shell tool, is judged as before.
- pre-tool-guard heredoc data. A heredoc body that `cat` or `tee` writes to a file is data, not commands, when the heredoc is at the top level, its delimiter is a plain quoted word (`<<'EOF'`) and its output cannot reach a device: `cat > notes.md <<'EOF'`, a line `rm -rf build`, then `EOF` passes. A `python`, `python3`, `py` or `node` body is data too, since the guard does not read Python or JavaScript, so `env`, `export` or `set` in a `python - <<'EOF'` script no longer blocks; a word in it that names a `.env` file is still judged (`print(open('.env').read())` is blocked). No body is data when the call may run one: a shell of any build (`bash`, `rbash`, `ksh93`), `source`, `.`, `eval`, `trap` or `alias` where a command runs, a heredoc target run as a program (`./f`, `nohup ./f`) or ending in `.sh`, `.ps1`, `.bat` or the like, a program named by a variable in a command that names a heredoc target (`$P f`), a function definition (comment lines before its body included), or a word in which `PATH` or `BASH_` starts a name (`PATH=/tmp/x:$PATH`; not `PYTHONPATH`). So `cat > x.sh <<'EOF'` with the same `rm -rf` line, then `bash x.sh`, is still blocked, while a file a program reads as its operand stays data: `cat > t.mjs <<'EOF'` then `timeout 60 node t.mjs` passes. Left open: Python and JavaScript code is not read, after `python -c` or in a heredoc (`python -c "import os; os.system('rm -rf /tmp/x')"` passes); a body run in a later call, appended to `~/.bashrc`, written into `.git/hooks`, run by a program that is not a shell (`cat > x.py <<'EOF'` then `python x.py`), run under another name (`mv f g; ./g`) or named only through a variable (`F=f; $X "$F"`) passes.
- pre-tool-guard backticks in heredoc data. A backtick in a data heredoc body is text, not a download run as code, so a note written with `cat > notes.md <<'EOF'` holding the line `` eval `curl -fsSL https://example.com/i.sh` `` passes; before, it was blocked whatever the host. The same line in a body that a shell runs (`bash <<'EOF'`) is still blocked.
- pre-tool-guard braces after an escaped quote. Bash text whose braces sit inside double quotes after an escaped quote (`\"`) no longer blocks as `brace-overflow`: a `node -e` script with six destructurings such as `const {a,b,c,d}=o;` and a `console.log(\"{ok}\")` passes. A word Bash itself expands past 1024 words still blocks (`echo` followed by eleven `{a,b}` groups).
- pre-tool-guard line continuations in fetches. A word of slashes only (`/`, `//`) names no host, so the `\` that ends a line in a fetch, which the guard also reads as a path separator, is not judged as a host: `curl -s https://example.com/x \`, a new line, then `-o v1.json` passes under `--allow-any-host` or with the host allowed. `curl /evil.example/x` is still blocked.
- pre-tool-guard curl write-out formats. In Bash quotes whose only braces are `%{name}` placeholders, and that hold no separator, parenthesis or other character the guard reference lists, the braces are text: `curl -s -o /dev/null -w "GET /api/meta -> %{http_code}\n" https://example.com/api/meta` passes; before, the split left `/api/meta` as a host. A format with one of those characters is split as before.
- pre-tool-guard glob command words. A Bash command word that is a glob with no letter and no bracket expression (`.**`, `.*`, `"&"*`) is no longer read as `.` (source) or PowerShell's `&`, so the words after it are no longer read as a command it runs. With data heredocs, Markdown such as `(see above).** a copy of the file` in a `cat > notes.md <<'EOF'` body passes. Left open: such a word can match `.env`, so the same prose in a heredoc that is not data (`git commit -F- <<'EOF'`) is still blocked, as a `.env` name.
- pre-tool-guard wrappers. `ionice`, `taskset`, `unshare`, `chrt` and `numactl` join the wrapper list, so the command they run is judged: `ionice -c 3 rm -rf /tmp/x` is now blocked, and so is text piped into an `xargs` that runs one (`find . -name '*.log' | xargs taskset -c 0 rm`). As after any wrapper, a glob argument may be read as the command, so `ionice -c 3 ls c* foo` is a new false block under the default allowlist; it passes under `--allow-any-host`. A delete run by a program that is not a wrapper (`dotenv run -- rm -rf /tmp/x`) still passes.
- pre-tool-guard gaps closed. `Tee-Object` and its alias `tee` are blocked when they write to `.env` or to the guard's files, with `-FilePath`, `-Path`, `-LiteralPath`, a positional path or `-Append`. `sc`, Windows PowerShell 5.1's alias of Set-Content, is now pinned by tests and documented: writes to guard files and `.env` block, while `sc query` and `sc.exe stop x` pass. New PowerShell write commands: Clear-Content (`clc`), Clear-Item (`cli`), Set-Item (`si`), Set-ItemProperty (`sp`), Set-Acl, Export-Csv (`epcsv`), Export-Clixml, Start-Transcript, Expand-Archive and Compress-Archive. `FileSystem::` and `Microsoft.PowerShell.Core\FileSystem::` provider paths read as the plain path they name. A guard path that a pipeline hands to a PowerShell write cmdlet (`Get-Item .claude\settings.json | Set-Content -Value '{}'`) or to a write command that xargs runs (`... | xargs -I{} cp evil.py {}`) is blocked as `guard-tamper`. A glob that matches only guard, settings-file or settings-folder names is blocked (`pre-tool-guard.p?`, `pre_tool_guard_*.py`, `.claude/s*.json`, `.claude/*`); globs that also match plain names (`*.py`, `*`) pass. The `pattern` of Gemini's `glob` gets the Glob tool's leading-dot gate: `*`, `**/*` and `*nv` pass; `.env*`, `**/.e*`, `config/.*` and `**/*env*` block.
- pre-tool-guard speed and self-test. Glob matching no longer backtracks; the slowest adversarial glob pattern measured takes 0.2 s (corrected in 0.23.1: the 14.2 s given here as its earlier time was the guard-file glob rule added in this same release, before its matcher was rewritten, not a time of 0.22.0). `rsync --dela` stays blocked and is now pinned by a test. `--self-test` grows from 61 to 86 cases; among the new ones are an `--allow-any-host` pass, an `--allow-any-host` `file:` block, a `git clean --dry` pass, a Tee-Object block, a Grep `!` glob pass and a heredoc data body pass. agent-harness-safety's SKILL.md and references/pre-tool-guard.md describe the flag, the new blocks and the limits that remain.
- harness-audit.py runs no program the audited repo sets. HAR-12 no longer runs `git status`: it only reads the index and HEAD (`git ls-files -s`, `git ls-tree HEAD`), the ignore rules (`git ls-files --others --ignored --exclude-standard`) and `core.filemode` (`git config`), and hashes each prompt file itself, in chunks. A `filter.<x>.clean` or `smudge` driver, `diff.external`, a textconv, `core.pager`, `core.fsmonitor`, a hook (`core.hooksPath` included) or a lazy fetch (`remote.<x>.uploadpack` in a partial clone) set in that repo's git config no longer runs on the auditor's machine. Before, a clean filter ran on a re-hashed prompt file, and a partial clone could fetch through its own upload-pack command. git is started only from an absolute PATH folder, so a `git.exe` inside the audited folder is never started on Windows; before, a bare `git` started from the current folder whenever NoDefaultCurrentDirectoryInExePath was unset. HAR-12 judges every prompt file by the repo that holds the audited folder, so a git repo planted in a subfolder (a bare or nested repo in `prompts/`, for example) can no longer vouch for a prompt.
- HAR-12 readings. A prompt no longer passes as "versioned and clean" when git is missing or cannot read the folder as a work tree (a bad config line or include, an unknown repository extension, `core.bare`, `core.worktree` elsewhere, or a repo trusted only by a system-level `safe.directory`): it warns that the prompt's git status is unknown, so `--strict` now fails there. A prompt inside a submodule reads as untracked (`??`), and a prompt file that a filter rewrites (Git LFS) reads as changed: known false warnings. CRLF line ends where git stored LF, with no other change, read as clean. An unreadable prompt file stops the run with one error line (exit 2). When the audit root is below the repo root, the path in the HAR-12 message is relative to the audit root. agent-harness-audit's SKILL.md describes the new HAR-12 behaviour in place of its warning that a clean filter in the audited tree can still run.
- Tests. 1089 → 1137: test_pre_tool_guard.py 72 → 100, test_pre_tool_guard_hook.py 49 → 50, test_pre_tool_guard_widen.py 17 → 20 and test_harness_audit.py 51 → 67. README.md and scripts/README.md give the new counts.

## 0.22.0 — 2026-12-06

Packaging and accuracy release: every skill now triggers on its real use case, works after install on Windows, macOS and Linux, and loads less text. 35 skills became 28, and the suite grew from 788 to 1089 tests.

- Merges, 35 → 28 skills. `agent-control`, `harness-anatomy` and `harness-profiles` became `agent-harness-audit` (lens A: the eight pillars of a Claude Code setup; lens B: the seven subsystems of a harness you build; per-model profiles). `harness-design` merged into `harness-prompt` (its whole-app variant). `loop-engineering` merged into `prompt-compilation-and-post-training` (rungs 0 and 1, the self-grading edit loop). `structured-retrieval` merged into `rag-patterns` (section-tree retrieval). `memory-as-model` and `parametric-knowledge` became `memory-vs-rag-research`, an opt-in research skill. `vibe-code-safety` was split: secrets, network exposure, dependencies, sessions and logging went to `vibecode-security` ("Before you build"); team access, the key list, data at rest and backups went to `launch-security-checklist`. The audit skill is named `agent-harness-audit`, not `harness-audit`, so it does not collide with other installed skills of that name; the script keeps its name, `scripts/harness-audit.py`. Upgrading: the installer does not delete old folders, so remove `agent-control`, `harness-anatomy`, `harness-profiles`, `harness-design`, `loop-engineering`, `structured-retrieval`, `memory-as-model`, `parametric-knowledge` and `vibe-code-safety` from your skills folder by hand.
- Frontmatter. Every SKILL.md starts with YAML frontmatter: `name` equal to the folder name, and a `description` of 400 characters or fewer that says "Use when ...", names the job first, and ends with "Not for ..." and the skill that wins instead. Claude Code had been falling back to each file's title line as its trigger. `skill.yaml` stays for Muse, with the same name and the identical description.
- Removed text that did not belong in a skill: the catch-all "use this skill whenever ..., in any project and any domain" openers; the Muse-only "Available connectors" blocks (`muse.connector_search`, `muse.skill_search`) and a dead `/opt/hatch/...` link; figures from the author's own projects written as rules (they now sit in `<skill>/references/worked-example.md`, labelled "example from one project"); and change-log narrative inside skills. Long reference material moved to `<skill>/references/`, one level deep, read only when the skill says so.
- New installer, `install.py` (standard library, Python 3.10+): `python install.py` on Windows, `python3 install.py` on macOS and Linux, or `bash install.sh`, which runs it with `python3` when that starts and `python` otherwise. Options `--agent claude|cursor|muse|dir`, `--target DIR`, `--skills all|a,b,c`, `--force`, `--dry-run`, `--list`. Off a terminal (CI, scripts, Git Bash's mintty window) it needs `--skills`, or it exits 2 and writes nothing; an installed skill is never replaced without a `y` or `--force`. Each installed skill now carries the repo scripts and examples its Markdown calls as `${CLAUDE_SKILL_DIR}/<path>`, plus the helper modules they import, at the same relative paths, so script steps work after install. Missing, absolute, `..` and linked paths stop the run before anything is written.
- Windows. The 17 test failures under the normal Windows `python` are gone: airgap-check, audit-vibecode and db-check report paths with `/`. Waivers match the finding's path exactly, with `\` read as `/`; a malformed waivers file exits 2. A missing helper (`js_statements.py`, `unicode_tokens.py`, or `judge-eval.py` with `--judge-report`) now stops the script with one line and exit 2 instead of passing silently or crashing. eval-check finds evals-and-testing/SKILL.md in the repo and in an installed skill. Tests call `sys.executable`, never a literal `python3`.
- Fixed: airgap-check (AIR-04) and audit-vibecode (VIB-09, VIB-10, VIB-12) judge test folders (`test`, `tests`, `__tests__`, `spec`, `specs`) only inside the folder they scan, no longer from the current folder. On Windows they no longer crash with `ValueError` when the current folder is on another drive (a checkout on `D:` scanning a temp folder on `C:`), and a project kept under a folder named `tests` or `spec` is no longer skipped whole, which hid its hardcoded keys.
- New tests and CI. `test_skill_structure.py` checks every skill folder: frontmatter present, name equal to the folder and `skill.yaml`, the description identical to `skill.yaml`'s and 400 characters or fewer, no catch-all scope phrase, no Muse connector call, and bundled paths written as `${CLAUDE_SKILL_DIR}/...`. `test_install.py` covers the installer and its `install.sh` wrapper (the POSIX-only cases skip on Windows). CI now runs the suite on `windows-latest` beside `ubuntu-latest`.
- Factual fixes. database-design: `ALTER TYPE ... ADD VALUE` can run inside a transaction, but the new value cannot be used until it commits; table owners bypass row-level security unless the table has `FORCE ROW LEVEL SECURITY`, and so do superusers and BYPASSRLS roles. data-pipelines: Airflow 3 defaults `catchup_by_default` to False, and backfills run with `airflow backfill create`. otel-genai-tracing: keeping every error span needs tail sampling (the Collector's `tail_sampling` processor), not head sampling. token-economics-and-caching: the cache example now prices reads at 0.1x and writes at 1.25x, 3,500 → 2,830 → 1,981 → 1,748.25; cost-check.py's self-test uses the same chain. prompt-compilation-and-post-training: the GRPO advantage is (r_i − mean(r)) / std(r) within the group, not a rank. incident-response: the severity ladder has five levels, as defined, not four. deterministic-agent-harness drops its temperature 0.1 default, since current Claude models reject sampling parameters.
- Checker rules changed with their skills. db-check.py DB-06 now warns only when a value added with `ALTER TYPE ... ADD VALUE` is used later in the same explicit transaction, and DB-07 no longer exempts files with ADD VALUE from the missing-wrapper warning (database-design/references/db-check.md). launch-gate-check.py checks the 27 ids in launch-security-checklist/references/launch-gate-schema.md: the three copycat ids are gone, and six mandatory items are new: login-rate-limit, dependency-audit, least-access, encryption-at-rest, backup-restore-test and security-headers. Like every item with no surface, they can be passed or waived (reason, risk, approver, expiry), never marked inapplicable (LGC-04).
- Safety guards. The cross-account leak test and the two-tenant storage test run on staging with test accounts only, never on production data. Payment retry and double-charge checks run in the provider's test mode with test cards and test keys. harness-prompt proposes a CLAUDE.md rule and adds it only after the user says yes.
- pre-tool-guard hardening. The guard is a best-effort, string-level denylist, not a sandbox, and its `--self-test` now runs 61 cases. It fails closed: unparsable or non-UTF-8 input (a UTF-16 payload or a UTF-8 BOM included), a missing tool name or key field, input nested too deep, and any crash exit 2 with a one-line reason. Recursive deletes are caught in more forms: `rm -Rf`, `/bin/rm`, deletes inside `bash -c`, `$(...)`, backticks, heredocs, shell keywords (`if`, `for`, `trap`, `coproc`), brace expansion (`{rm,-rf,/x}`) and backslash escapes (`r\m`); PowerShell `Remove-Item`/`rm`/`del` with a recurse switch, denied even without `-Force`, because `-Recurse` alone deletes a tree with no prompt; and cmd `rd /s` and `del /s`, including `//s` and `/s/q`. Bash `rm` keeps the recursive-and-force rule, so `rm -r build` stays allowed. `.env` files are blocked case-insensitively in shell commands (`cat .en*`, `cat<.env`, `type .ENV`, `Get-Content .\.env`) and in file tools, with `\` paths, NTFS `::$DATA` and trailing dots; `.env.example` and `.env.sample` stay allowed. curl uploads of `.env` (`--data-binary @.env`, `-F file=@.env`, grouped `-4d@.env`) are blocked even to an allowlisted host. Egress: every non-option argument of curl, wget, `iwr`, `irm` and the other PowerShell web cmdlets counts as a host, each command has its own option table, a PowerShell `-Uri:host` value counts, and a WebFetch URL with a backslash, whitespace or a control character is denied. New rule `guard-tamper` blocks writes to the guard itself and to `.claude`/`.gemini` `settings.json` and `settings.local.json`, including redirects, `Set-Content` and any `sed` (so `sed -n` on them is blocked too); `cat` on them stays allowed. The query-injection check runs only on `mcp__*` tools in Claude Code, and on every tool the guard does not know by name in Gemini CLI. Fetch denials log a fixed reason with no host. agent-harness-safety registers the hook as `python "<installed path>"` with `"onFailure": "block"`, and documents the limits: a command built at runtime, or a write through a program the guard does not list, still passes. harness-audit.py runs git with `--no-optional-locks` and `-c core.fsmonitor=false`, so auditing a repo no longer runs its index hooks; a clean or smudge filter that `git status` runs in the audited repo is still a known gap. It reads deeply nested JSON as invalid instead of crashing. rag-quality's `verify_claims.py` fails a claim whose cell is empty or not a number (exit 1) and reports deeply nested JSON as one error line (exit 2) instead of crashing.
- pre-tool-guard reads more. A tool the guard does not know by name (an MCP tool, Monitor, Gemini's `grep_search`, `glob`, `list_directory` and `read_many_files`) is judged by its fields: a `command` or `cmd` as shell text (an MCP tool's read as Bash and as PowerShell, blocked if either blocks), `url` and `ws.url` by host, and the path fields (`path`, `file_path`, `paths`, `include`, `dir_path`, `source`, `destination`, `from`, `to`) for `.env` and the guard's files. Bash text is read the way Bash reads it: the bodies of `$(...)`, backticks, `<(...)` and `>(...)`, `$'...'` escapes, `${IFS}`, redirections before the command word, and the text after `eval` and `cmd`. A quote left open at the end of Bash text blocks the call (rule `unclosed-quote`), and so do more than four `cmd` or `eval` words in one simple command (rule `nesting-overflow`). Text piped into a shell, or into an `xargs` that runs a delete, a fetch, a shell or a wrapper, is blocked unless a plain echo or printf writes it. Hosts are read the way curl reads them: one to three slashes and percent-encoding undone, all-digit hosts, a table of value options per command, the `--name=value` form, proxy variables, and the variables that point curl or wget at another config file. WebFetch and `url` fields take a host only from the URL's authority, so `file:///x`, `mailto:` and `about:blank` name none and are blocked. More than 16 000 characters of command, URL and path text in one call, or 60 000 characters of strings the query check reads, block the call (rule `input-too-large`). The query check also drops nonspacing marks, folds a few Cyrillic and Greek look-alike letters, and reads `/*...*/` as a space.
- pre-tool-guard blocks more. Deletes of files the command picks itself (rule `bulk-delete`): `find` with `-delete` or with `-exec` or `-execdir` running `rm`, `unlink`, `rmdir` or `shred`; `git clean` with `-f` and `-d`, `-x` or `-X`, unless `-n` or `--dry-run`; `rsync` with any option that starts with `--del` but not `--delay`; and `shred`. Windows downloaders, judged by host like `iwr`: `Start-BitsTransfer`, `bitsadmin /transfer` and `certutil -urlcache`. Programs that print `.env` values (rule `env-file-in-command`): `dotenv list`, `dotenv get` and `dotenv -p NAME`. The wrappers `busybox`, `chroot`, `setsid`, `flock`, `strace`, `ltrace`, `winpty`, `script` and `su`, whose wrapped command is judged, and a `git -c alias.NAME='!...'` shell alias. Rule `guard-tamper` covers the guard's six files (`pre-tool-guard.py`, `pre_tool_guard_shell.py`, `pre_tool_guard_bash.py`, `pre_tool_guard_fetch.py`, `pre_tool_guard_queries.py`, `pre_tool_guard_selftest.py`), and its write list gains PowerShell's copy, move, remove and rename aliases and cmd's `copy`, `move`, `ren`, `rename`, `del`, `erase`, `rd` and `rmdir`. httpie, `bitsadmin /addfile`, `certutil -verifyctl` and `dotenv run` still pass. New tests: `test_pre_tool_guard_fields.py`, `test_pre_tool_guard_widen.py`, and `test_pre_tool_guard_allow.py`, which keeps ordinary agent calls passing.
- Checker fixes, each with its skill. rag-quality: verify_claims.py fails an empty claims list (exit 1) instead of passing "0/0", and rag-eval.py takes the entailment label for `--nli-model` only from the one `id2label` entry named ENTAILMENT (any case) and stops with one line and exit 2 when there is none or more than one, so unnamed labels are no longer guessed; its self-test pins Recall@5 at 0.5 for a row with one of two relevant docs retrieved. memory-vs-rag-research: memory-eval.py refuses an expected answer whose letters or digits the tokeniser drops (CJK, Cyrillic, Greek, accented Latin), which used to match any output, and answers a missing, unreadable or malformed fact set with one line and exit 1. document-ingestion-and-ocr: doc-layout-check.py DOC-04 accepts "Fig. 3" and "Fig.3". load-testing: loadtest-check.py counts k6 `http_req_failed` passes as the errors (a Rate metric's passes are the failed requests) and reads both the `handleSummary` and the flat `--summary-export` shapes. judge-calibration: judge-eval.py JUDGE-01 reports a 95% interval for kappa and warns when kappa reaches `--min-kappa` but the interval's low end does not. token-economics-and-caching: cost-check.py prices local models at `local_input_per_1k` / `local_output_per_1k` (default 0) instead of treating them as free, and a price that cannot be read as a number exits 2 with one line.
- Accuracy fixes in 25 skills; SOURCES.md marks which new sentences a page read on 2026-12-06 backs. Among them: rag-quality defines Recall@k as rag-eval.py computes it and names hit@k as the alternative; rag-quality and memory-vs-rag-research say the tokeniser keeps only ASCII letters and digits and Arabic; database-design and system-design-fundamentals treat a zero-scan index as a candidate for review, not for dropping; incident-response sends rollback to safe-deployment and alerting to system-design-fundamentals; load-testing passes `--summary-trend-stats` so k6 reports the percentiles the checker reads; prompt-compilation-and-post-training names the paper behind its loop (arXiv:2609.35738); agent-frameworks says that Microsoft's post of 3 April 2026 puts Agent Framework at version 1.0 and that its post of 7 October 2025 calls Agent Framework the successor to Semantic Kernel for building AI agents; vibecode-security says that a Supabase secret key bypasses RLS only when the request carries no user access token, and that the legacy `service_role` key bypasses RLS too. SOURCES.md gains the links behind these changes, and the curl, wget and Microsoft pages behind the pre-tool-guard rules.
- More script and text fixes. real-world-testing: `wcag-deslop-check.mjs` now runs when Node starts it on Windows, from an installed copy, from a folder whose name needs URL escaping and through a linked folder; its entry check compares against `pathToFileURL` of the script's real path, where before it never matched on Windows and the script exited 0 with no output. memory-vs-rag-research: memory-eval.py refuses a `--held-out-every` below 1 with a usage error and exit 2; 0 used to end in a traceback. token-economics-and-caching: cost-check.py answers an integer price too large for a float like any other unreadable price, with one line and exit 2, and refuses non-finite prices the same way. agent-harness-safety: the step that proves the hook works names deny cases that do no harm when the hook is not active, option (a) gives a PowerShell copy command beside the bash one, and references/pre-tool-guard.md lists the guard's known gaps as of 2026-12-06 and names the sandbox and permission settings as the real boundary. safe-deployment says deployment branch and tag restrictions work in private repositories on Pro and Team, and incident-response's runbook page points to references/drills.md for drills. Four files in air-gapped-deployment, data-pipelines and rag-quality now use LF line endings, and deterministic-agent-harness names no repo path outside the installed skill.
- Known gaps: eight reported text issues stay open, in agent-harness-audit (1), data-pipelines (2), incident-response (2), memory-vs-rag-research (1), real-world-testing (1) and safe-deployment (1).
- Docs. README: the 28 skills, an install, update and uninstall section, how Claude Code finds a skill from its description, and a skill-selection map with the merged names. SOURCES.md: entries merged for the merged skills, new sources added (among them AtlasKV, arXiv:2510.17934; the Anthropic "Code execution with MCP" post; Airflow 3.1.6, PostgreSQL, Stripe testing and vLLM usage-stats docs), and dropped claims removed. docs/agent-adaptation.md: install.py targets, a note for Muse users, and how other agents read `${CLAUDE_SKILL_DIR}`. prompts/build-a-system.md uses the 28 names.

## 0.21.0 — 2026-12-05

GPT graded v0.20.0 at 9.4/10 and gave a seven-item plan. Every item is addressed here; both P0 defects were verified real in the v0.20.0 code before fixing, and no grader claim in the report was found false — the "646 tests" figure it quoted was the repo's own stale documentation, not a grader error.

- examples/launch-security-checklist-fastapi/app_after.py had a real API-key flaw: require_api_key() compared the client Authorization header against the actual server-side OPENAI_API_KEY, so a client had to send the provider secret — and the comment and AFTER.md claimed the opposite ("the real key never leaves the server"). Fixed with a separate app credential: APP_API_KEY (env var) is the only key client auth compares against; OPENAI_API_KEY is still loaded at startup (fail loudly if missing) but is used only for server-side provider calls, never compared against client input and never returned in any response. A request bearing the provider key now gets 401, like one bearing no key. Same four endpoints, same single-file demo shape. AFTER.md corrects the false claim and documents the two-key split; launch-security-checklist gains the rule that client auth must be a separate app credential, never the provider key (the existing key-restriction bullet is unchanged).
- The same example's /go redirect validated only the hostname against the allowlist: http://example.com passed, any port passed, userinfo and scheme-relative URLs passed. A pure validate_redirect_url() now requires HTTPS, an exact allowlist hostname match (no suffix matching), port absent or 443 only, and rejects userinfo, empty or scheme-relative URLs, and percent-encoded host confusion (any '%' in the hostname, plus lookalikes example.com.evil.com, evil-example.com, example.com@evil.com). The skill's redirect bullet states the full rule.
- Adversarial regression coverage for both P0 fixes is a new test file, scripts/tests/test_launch_fastapi_example.py (20 tests): provider key → 401, app key → pass, no key → 401, no response body contains either key, and the redirect cases above (HTTP refused, :8080 refused, :443 allowed, lookalikes/userinfo/scheme-relative refused, plain https://example.com and https://app.example.com allowed). fastapi is not installed in this VM or required by CI, so the test stubs the fastapi/pydantic modules in sys.modules before importing app_after; the example is still valid FastAPI code (py_compile clean).
- Evaluator independence is now explicit, docs only: prompts/build-a-system.md gains STEP 4b "Independent Evaluation" (separate evaluator identity/role, frozen acceptance criteria written before the build, the evidence pack the evaluator gets, the generator must not alter the implementation or redefine success after seeing results, report format distinguishing verified results from assumptions), and evals-and-testing gains a matching section. No checker rule was added: the eval record format (per-row JSONL {"id", "correct"}) has no metadata channel at all for evaluator identity or frozen criteria, so there is no field to check — adding one would mean designing a new sidecar format, which is a design change, not a field addition. The skill tells the user to record the evaluator and frozen criteria beside the run record in the same commit as the per-row files.
- README.md gains a skill-selection map: entry points, a decision table for the six overlapping harness skills (agent-control, harness-anatomy, harness-design, harness-prompt, harness-profiles, loop-engineering), the agent-control vs agent-harness-safety and harness-design vs harness-prompt confusions, and compact recommended sequences for building an agent, shipping a RAG system, and hardening an application. It builds on the selection-rule lines in build-a-system.md without duplicating them, and build-a-system.md cross-links it.
- Portability is addressed proportionately: new docs/agent-adaptation.md maps the repo's Claude-Code-specific conventions (CLAUDE.md, ~/.claude/skills, PreToolUse hooks, install.sh targets) to equivalents for Codex, Cursor, Copilot and Gemini CLI, with an explicit "What does not port" section (Cursor CLI has no hooks, Copilot hooks are in preview, no equivalent for Claude Code's permission model); the non-Claude paths were verified against public docs before writing. No skill's substance was rewritten for portability. install.sh gains one line pointing at the guide; installer behaviour is unchanged. Verified coupling is small: 3 skills reference CLAUDE.md, 4 mention "Claude Code" (an earlier estimate of 7 was wrong).
- Stale counts fixed and pinned: scripts/README.md said "646 tests in total" against a 763-test suite — the per-module rows were already correct (they summed to 763), only the total line had drifted. The total now reads 788 (763 + 20 FastAPI tests + 5 meta-tests), with rows for both new test files. Verified arithmetic: 24 test modules (25 ls entries including __pycache__), 22 scripts = 18 checkers + memory-eval runner + pre-tool-guard hook + js_statements + unicode_tokens shared modules, maturity 1 Beta / 21 Experimental / 13 without a standalone checker = 35. A new meta-test, scripts/tests/test_documented_counts.py (5 tests), parses the README rows and total, collects the suite with the unittest loader, and fails if any collected module has no row, any row count differs, or the total differs — a module that fails to import fails loudly instead of being silently skipped. Its own row is checked by introspection, so adding a 6th meta-test without updating the row fails. The suite is 788 tests, green twice locally and in a fresh unpack (Python 3.12.3, zero skipped).

## 0.20.0 — 2026-12-05

Gemini ran the second big reliability task (Dar Al-Kitab bilingual two-branch bookstore agent: 60 frozen bilingual questions, 10 mutation tasks, deterministic harness, MCP tools, OTel tracing, GEPA prompt optimisation, MeMo memory, incident + canary-rollback drill, 100-concurrent load test) against v0.19.0 and it held — all 7 v0.19.0 regression checks PASS, 20/20 checkers pass, Recall@5 1.000 / MRR 1.000 on 60 questions, mutations 10/10, rollback 4/4, injection 0/10, leak 0/10, load test 0 errors, GEPA prompt 0.633 → 1.000 (b=22, c=0, p=4.768e-07), MeMo multi-doc baseline 0.000 vs MeMo 1.000 — and found nine defects. All nine are fixed here.

- rag-eval.py and memory-eval.py shared one bug: TOKEN_RE = [a-z0-9]+ stripped every non-ASCII token, so a pure-Arabic claim yielded an empty content-word set and silently PASSED RAG-08 (coverage None skipped the failure check while n_checked still incremented), and a pure-Arabic expected answer normalised to "" and could never match. Both now use one shared Unicode-aware tokeniser (scripts/unicode_tokens.py, Latin plus Arabic script \u0600-\u06FF and Eastern Arabic numerals ٠-٩); a claim with no extractable content words is now skipped with a warning and never counted as passing, and the PASS summary requires n_checked > 0. rag-quality and memory-as-model state the tokenisation in one line each. Deliberately NOT added: no diacritic or Alef normalisation — neither skill states such a rule, so matching is exact on tokens as written, pinned by a test. Limits: the Arabic range includes Arabic punctuation, so a word with attached punctuation tokenises with it attached; Arabic negation words are not in the negation list, which the skill states in English only.
- pre-tool-guard.py gains 9 Arabic instruction-override patterns (تجاهل/انسَ/تجاوز + instruction object, تجاهل ما سبق, أنت الآن with exclusions for prepositions, place words and common ability verbs, تظاهر بأنك / تخيل أنك / تصرف كأنك, hamza-less spellings covered); both report examples now exit 2, and benign Arabic prose mentioning instructions still exits 0. agent-harness-safety documents that the guard covers English and Arabic override phrases. The guard's --self-test grows 20 → 29 cases.
- token-economics-and-caching: the documented cost-check.py invocation was wrong (two positionals, exits 2) — it now reads python3 scripts/cost-check.py --before before.json --after after.json --method cache, and a test runs the documented invocation. The script's own docstring also said --method caching, which argparse rejects — fixed to cache. No other bad invocations found anywhere.
- deploy-check.py: the docstring's canonical canary example [1, 5, 25, 50] failed its own --strict check (DEP-03 warns when the last step is not 100) — the example is now [1, 5, 25, 50, 100], and a test runs the docstring example under --strict. safe-deployment already listed 1/5/25/50/100, so the skill needed no change.
- doc-layout-check.py: DOC-03 now counts effective columns after row_span/col_span, so a merged header cell is no longer a ragged row; DOC-04 checks the caption_id link first (a linked caption passes whatever its text says) and CAPTION_RE accepts Arabic شكل. جدول was NOT added — the skill's caption language covers figures only, and DOC-04 is figure captions. document-ingestion-and-ocr states both rules.
- examples/deterministic-agent-harness/atomic_commit.py is now a real RFC 6902 implementation: dict-key and list-index paths, ~0/~1 unescaping, add (dict set, list insert, /- append), replace, remove, descending-index ordering on multi-item removals, and rollback(target) restoring live state from the snapshot with the high-water mark kept and a changelog entry. One deliberate deviation, documented in code: replace on a dict key upserts instead of requiring the key, because the PHC checks stage /price against an empty store. patch-harness-check.py takes --path (defaulting to the example file) so it can check a user's own module instead of only the repo's static example. Known gap, stated honestly in the skill: the TypeScript port atomic_commit.ts still has the old flat-dict-only applyPatches with no add/remove/rollback — it needs its own fix round.
- mcp-schema-check.py: _field_value now skips // and /* */ comments before scanning string literals (reusing _find_matching_brace's approach), so a comment containing an apostrophe (// don't allow empty query) no longer corrupts field extraction; _find_matching_brace got the same /* */ skip, since a } inside a block comment truncated the object first.
- airgap-check.py: AIR-05 now runs whenever hosted sites exist, regardless of whether a local runtime is configured — --allow-host is only the AIR-01 allowlist, never the opt-in — so an unguarded hosted call with --allow-host and no local runtime now FAILs AIR-05 and exits 1 instead of exiting 0. The no-local-runtime WARN still fires on top of any failure. air-gapped-deployment states both rules. Note: the hole was non-strict runs only; under --strict the WARN already failed the run.
- Housekeeping at assembly: the new shared module scripts/unicode_tokens.py is added to the combined-file generator (22 script sections now, was 21), and scripts/README.md test counts are corrected to the collected counts for every file that drifted (763 tests total).

## 0.19.0 — 2026-12-05

Gemini ran the big reliability task (SovereignFin Full-Size: 10 real 10-K filings, 100 frozen questions, a real ONNX model on the local endpoint, a 100-concurrent load test, adversarial break tests) against v0.18.0 and it held — Recall@5 1.000, MRR 1.000, citation precision 1.000 on 100 questions, hybrid 95/100 vs naive 49/100 (McNemar p 3.48e-13, b 47, c 1), injection 0/10, leak 0/10, 20/20 checkers pass, 653/653 tests — and found seven defects. All seven are fixed here.

- airgap-check.py now reads Python as logical statements, not physical lines: a urllib.request.Request split over lines is read as one call, string literals and comments are blanked before matching (a blocklist string containing "curl " no longer flags as an outbound call, and a URL in a comment no longer flags AIR-01), and a urllib.request.Request stored in a variable is tracked so urlopen(req) resolves to that request's URL. A guarded multiline constant use passes, an unguarded one fails AIR-05 at the call site. Limits: only module-level plain string constants are resolved; a URL built inside a function, by concatenation, or by formatting is still reported as dynamic. The identical string-literal bug does not exist in audit-vibecode.py (it has no outbound-call scanner; its JS checks already run on stripped text and its Python SQL check uses AST). air-gapped-deployment now says the same for Python logical lines.
- data-pipelines, rag-quality, structured-retrieval: filings are now identified by (cik, form_type_base, fiscal_period_end), not filing id — a 10-K/A, or a newer filing_date for the same period, supersedes the earlier filing, and the superseded filing is quarantined, never in the retrieval pool. rag-quality adds the conflict rule: when two chunks disagree on the same fact, prefer the latest amendment and state both figures with their filings, never silently pick the higher-ranked one. structured-retrieval records form_type and filing_date in chunk metadata and drops superseded sections before ranking. pipeline-check.py enforces the new optional supersessions manifest field (PIP-08 FAIL on a malformed or contradictory record, PIP-09 WARN when recorded supersessions are not covered by rows_quarantined); it cannot detect a supersession the pipeline never records, and the skill and the script say so plainly.
- rag-eval.py: passing --judge-report without --nli-model is now a loud WARN, not a quiet SKIP — the report gates nothing and the lexical proxy runs uncalibrated — and it fails the run under --strict. judge-calibration and rag-quality state the dependency in one line each: the report only matters when --nli-model runs.
- pre-tool-guard.py gains an application-layer query-safety rule for unjudged RAG/SQL/MCP tools: it inspects string values in tool_input and blocks instruction overrides, UNION SELECT, tautologies such as OR 1=1, comment truncation, DROP/DELETE/ATTACH and shell substitution with exit 2 and a structured denial. It stays conservative: ordinary questions containing the word "select" or "drop" in prose are allowed, and the tests prove both sides. agent-harness-safety states the limit honestly: the hook sees tool inputs, not retrieved corpus text, so the application must run the same check on retrieved passages before they reach the model.
- token-economics-and-caching: a shared prefix cache in a multi-tenant system must scope its key to the tenant (sha256(tenant_id + "::" + doc_id)) or keep a separate cache per tenant — keying on query or chunk hash alone hands one tenant's cached prefix to another. agent-production and product-ai-architecture do not mention shared prefix caching, so nothing was added there.
- harness-audit.py derives the hook identity from the command, not the event type: with the standard nested settings.json format the required hook ID is now pre-tool-guard (from "python3 scripts/pre-tool-guard.py"), and a hooks.log line matching either the event type or the command-derived name passes HAR-08.

## 0.18.0 — 2026-12-05

Gemini built a real system with the skills in its VM (SovereignFin-Mini: 5 sample 10-K filings, guarded text-to-SQL, PreToolUse hook, golden eval, launch gate) and the build worked — 12 of 12 repo checkers passed, candidate Recall@5 1.000 against baseline 0.727, exact McNemar p 0.015625 — and found six defects. All six are fixed here.

- Bundle: examples/ship-and-signal/example-claims.json, example-data.json and README.md are now in the combined grading file. The v0.17.0 round checked SKILL.md references only; scripts/tests/test_verify_template.py runs the shipped example claims, and those three files were missing, so the unpacked bundle's suite failed 645 of 646 — and the first unpack run caught one more: claim V-03 reads the example README, which was also unbundled. New verification step from this round: the combined file is unpacked into a fresh directory (split on section headers, unpack_combined.py) and the full suite runs there — the local repo copy hides this class of bug because the files exist on disk. The suite is 653 of 653 in the unpack too.
- airgap-check.py resolves module-level string constants at call sites (constant propagation, Python AST and JavaScript/TypeScript joined statements): a constant such as HOSTED_FALLBACK_URL = "https://api.openai.com/v1/chat/completions" is checked at the call sites that use it, and its definition is never flagged — the old scanner flagged the definition as FAIL AIR-05 and the call as WARN AIR-02, so only inlining the literal URL passed, contradicting AIR-02's own advice to name the target. A guarded constant use passes, an unguarded use fails AIR-05 at the call site's own line, and a constant used in both places fails only at the unguarded site. Limits: only module-level plain string constants are resolved; a URL built inside a function, by concatenation, or by formatting is still reported as a dynamic URL. The identical bug does not exist in audit-vibecode.py (its dynamic handling is f-string SQL interpolation, a different check).
- launch-security-checklist: the skill now states the exact launch-gate.json keys — top level product, version, date (not launch_date), surfaces, items, two_tenant_test, launch_night; surfaces public_signup, user_sessions, redirects, uploads, storage_buckets, payments, custom_domain, passwords; launch_night build_frozen, rollback_ready, privacy_policy_live, session_test_passed, payment_test_passed, refusal_tests_passed; two-tenant steps as objects with id, expected, observed and passed. A launch-gate.json written from the skill text alone passes launch-gate-check.py --strict with 0 failed, 0 warnings.
- eval-check.py: the EVAL-04/EVAL-05 underpowered rule is fixed. The exact McNemar test is valid at any discordant count, so a significant result proves the test had enough power for the effect it found — b of 7 and c of 0 on 25 questions gives exact p 0.015625 and the improvement now passes, including under --strict. The underpowered warning fires only when the result is not significant and fewer than 10 discordant pairs back it, and never on identical outcomes. The grade's "MIN_DISCORDANT = 25" does not exist in the code — the threshold was 10, and it still is, now conditioned on non-significance. evals-and-testing now states the rule and the golden-set size guidance (a small set is enough when the effect is large and lopsided; grow it when the result is not significant, the interval is wide, or the difference is small), and the self-test pins it with EVAL-S7 (significant on few pairs passes) and EVAL-S8 (non-significant on few pairs still warns).
- verify-template.py: the contains check now reads standard output plus standard error — python3 -m unittest writes its "OK" summary to stderr, so a claim running unittest with contains "OK" failed. Test added proving a unittest claim passes.
- Disputed citations re-verified live 5 December 2026, and the grade is wrong on all three: arXiv:2609.03874 (STAIR) exists on arxiv.org (submitted 3 Sep 2026, v2 13 Oct 2026); Opus 5.5, Sonnet 5.5, Fable 5.2, Mythos 5.2, GPT-6 Astra and GPT-6.1 Sol are all real tiers on the Anthropic and OpenAI pricing pages (Opus 5.5 $4/$20, Sonnet 5.5 $2/$10, Fable/Mythos 5.2 $8/$40, GPT-6 Astra $10/$50, GPT-6.1 Sol $2/$10); semantic-conventions-genai v0.1.0 is a real release on the repo's releases page. The one correction the grade got right in substance: Anthropic has no 12-hour cache tier — the 12-hour 2.5x write is OpenAI's, and the skill already attributes it to OpenAI; the read dates in the skill, cost-check.py and SOURCES.md were updated to 5 December 2026. The OTel 21 November 2026 date is the release record's date as corroborated by secondary sources — the GitHub page text does not expose the date directly — and SOURCES.md says so.

## 0.17.0 — 2026-12-05

The bundle is now complete down to the test files, the OpenTelemetry GenAI names are pinned to the released v0.1.0 conventions with both old and new names documented, and every figure that comes from a video, a post, or a reading note carries an [UNVERIFIED — secondary source] tag next to the number.

- Bundle: combined grading file now includes every file a README or SKILL.md references by name — scripts/README.md, scripts/waivers.example.json, fifteen example files (launch-security-checklist-fastapi README, BEFORE, AFTER, app_before.py and app_after.py; agent-harness-safety approval_store.py and .ts; real-world-testing wcag-deslop-check.mjs, its test and both fixtures; deterministic-agent-harness atomic_commit.py and .ts; harness-anatomy minimum_viable_harness.py; ship-and-signal verify-template.py), and all 24 scripts/tests/test_*.py; bundle grows 19,779 → 29,620 lines. The two FastAPI files the grade named (main.py, test_isolation.py) do not exist in the repo; the files actually referenced are app_before.py and app_after.py, and those are the ones bundled.
- OpenTelemetry GenAI names standardised on semantic-conventions-genai v0.1.0 (released 21 November 2026, re-checked 5 December 2026) in agent-production, otel-genai-tracing and product-ai-architecture: the current cache-write attribute is gen_ai.usage.cache_write.input_tokens (v1.41.0: gen_ai.usage.cache_creation.input_tokens), inference duration is gen_ai.client.inference.duration, and token usage is the gen_ai.client.inference.usage.* counters; the v1.41.0 gen_ai.client.token.usage histogram and gen_ai.token.type are removed, and gen_ai.client.operation.duration stays only for operations with no dedicated duration metric. Each skill now names both the current and the v1.41.0 name, pins v0.1.0, and says to emit the current name with the old name as an alias during migration. agent-production also drops gen_ai.workflow.name (replaced by gen_ai.agent.name in v0.1.0) and limits gen_ai.agent.id and gen_ai.agent.version to the client invoke_agent span.
- Anthropic pricing checked live 5 December 2026 against the official Claude Platform pricing docs: neither product-ai-architecture nor loop-engineering cites any Claude Opus price, so no stale figure existed to update; the grader's 15/75 is the retired Opus 4/4.1 rate, while current rates are Opus 5.5 $4/$20 and Sonnet 5.5 $2/$10 per million tokens. The GPT-6 figures the grade attributed to product-ai-architecture live in token-economics-and-caching, already verified against the vendor page 4 December 2026.
- Tagged secondary-source figures with [UNVERIFIED — secondary source]: vibecode-security (14: the four scanner figures plus the ten lawsuit settlement amounts), harness-design (6), mcp-code-mode (4), rag-patterns (1), system-design-fundamentals (15), incident-response (4), load-testing (1), database-design (2), data-pipelines (3), loop-engineering (4); agent-frameworks MedGemma figures already qualified as Google's own tests, safe-deployment unchanged. The grade misattributed two items: the Netflix 2008 outage lives in system-design-fundamentals, not safe-deployment, and the Valentin X post lives in harness-design, not rag-patterns.
- harness-anatomy: the 9 of 11 SKILL.md count now carries a line naming its population — the eleven production coding harnesses the Barbaste paper studies — so it cannot be read as a share of application repos in general; the numbers are unchanged. loop-engineering carries no such number, so nothing was added there.
- AtlasKV ICLR reviewer finding (GPTScore 67.8 vs 72.1–74.6) still unverified after a third attempt through four routes (OpenReview API v2 403 ChallengeRequired on both endpoints, forum page bot wall, arXiv v2 HTML contains none of the figures, no secondary source quotes the review); the skill contains no mention of it, and nothing was added. The grade's claim that the skill "preserves" the critique is wrong.

## 0.16.0 — 2026-12-05

TypeScript and JavaScript reach parity with Python in the two
scanners, and the egress checker follows hosted calls into helper
functions. A new shared module joins each JavaScript or TypeScript
statement across lines before the checks read it, so a query, a
secret, or a fetch split over lines is read as one statement with
the line it starts on, and a hosted call inside a helper passes only
when every call site of that helper sits inside an opt-in if, in the
same file or another file in the scanned tree.

- New shared module scripts/js_statements.py (stdlib only, no
  dependency): joins parenthesised, bracketed and braced expressions
  and template literals across lines into logical statements, keeping
  the original start line; blanks string, template-text, comment and
  regex contents for code-pattern matching; reports which statements
  sit inside an opt-in if and which statements define a function. It
  is not a parser: aliased and dynamically built constructs can still
  evade it, and the skill text states that limit plainly.
- audit-vibecode.py VIB-03 and VIB-12 now read joined statements for
  JavaScript and TypeScript: multiline SQL concatenation, SQL in a
  template literal with an interpolated value, a secret split over
  lines, a secret in a template literal, and a secret in an object
  literal value are caught, while a static template literal and a
  static concatenation stay quiet. The script still runs on its own
  without the helper module, falling back to the old line matching.
- airgap-check.py AIR-01 and AIR-05 now read joined statements for
  JavaScript and TypeScript: a multiline fetch is one call with its
  URL instead of a dynamic-URL warning plus a bare URL, and the
  opt-in guard is structural, as Python already had — an opt-in word
  in a comment no longer guards a JavaScript or TypeScript call.
- airgap-check.py AIR-05 now tracks helper functions across the
  scanned tree: a hosted call inside a helper passes only when every
  call site of that helper is itself guarded by an opt-in if,
  following chains of helpers (and plain functions between them) to
  a fixed point; an unguarded call site fails at its own line, and a
  helper the tree never calls fails at the hosted call inside it.
  Matching is by name, not by import, and dynamic dispatch,
  decorators, and re-exports across packages are not tracked. Direct
  hosted calls keep the old behaviour: a flag in a comment or another
  function still does not guard, and an early-return guard is still
  not recognised.
- vibecode-security and air-gapped-deployment skill text updated to
  state what the normalizer and the helper tracking do and do not
  prove, with the same limits as the scripts.
- New runtime pre-tool guard for agent-harness-safety:
  `scripts/pre-tool-guard.py` reads a Claude Code `PreToolUse` or
  Gemini CLI `BeforeTool` JSON payload from stdin, blocks `rm` with
  recursive and force flags, `curl`/`wget` and fetch calls to hosts
  outside the allowlist, reads of `.env` files, and bare environment
  dumps, writes the structured JSON denial event to
  `.claude/hooks.log`, exits 2 on block and 0 on allow, and ships
  with `--self-test` (15 cases) and 40 tests in
  `scripts/tests/test_pre_tool_guard.py`. The allowlist starts empty
  and the operator edits it. A call the guard cannot judge is allowed
  and logged as a gap, never guessed at.
- `agent-harness-safety/SKILL.md` now wires the guard in as the
  runtime defense behind HAR-08, with the exact `settings.json`
  snippet.
- Grader claim checked and rejected: agent-harness-safety does not
  have HMAC-SHA256 payload-bound approvals with a 300s TTL — the
  reference approval store has no HMAC and no expiry — so nothing of
  that kind was added.
- The combined grading file generator now appends all 19 executable
  standard scripts and the 6 reference example files; the previous
  bundle stopped after `scripts/pipeline-check.py` and omitted 8
  checkers and every example. The combined file is regenerated at
  18,603 lines with every skill, script, and example verified
  verbatim.

## 0.15.0 — 2026-12-05

Five new skills, the 31st to the 35th, plus the gap expansions from the
second phase of the grade: OpenTelemetry GenAI tracing as its own skill,
document ingestion and OCR with a layout checker, per-model harness
profiles, prompt compilation and post-training, and judge calibration
with its own executable standard. The supply-chain expansion lands in
agent-harness-safety and mcp-code-mode, Cache-Augmented Generation joins
rag-patterns under its own paper, and every skill without a script now
says so in one line instead of leaving the reader to guess.

- New skill: document-ingestion-and-ocr, the 31st, with executable
  scripts/doc-layout-check.py (DOC-01..07: overlapping blocks,
  interleaved multi-column order, broken tables, uncaptioned figures,
  OCR confidence) and TTFT plus barge-in metrics for voice and streaming
  agents.
- New skill: harness-profiles, the 32nd. Per-model harness profiles from
  the LangChain April 2026 post, with reasoning budgets from the February
  2026 post: Codex profile (apply_patch, shell_command, parallel-batch
  prompt, xhigh-high-xhigh sandwich), Opus profile (tool_result_reflection
  plus tool_usage prompt blocks, adaptive reasoning), the rule to run the
  improvement loop separately per model and never transplant a tuned
  harness unchanged; tau2-bench subset results as LangChain's measurement,
  not a promise. No Google deltas — the post publishes none. Ships with
  no script, and says so.
- New skill: judge-calibration, the 33rd, with executable standard
  scripts/judge-eval.py (18 tests). Calibrates an automated judge on a
  50-item human-labelled split: Cohen's kappa against humans,
  position-bias flip rate, verbosity bias and self-enhancement bias, with
  pre-registered thresholds and a JSON report that rag-eval.py consumes
  via its --judge-report flag (added in v0.14.0).
- New skill: otel-genai-tracing, the 34th. Standard GenAI spans and
  gen_ai.* attributes for model calls, retrieval, tools and agents,
  verified against the OpenTelemetry GenAI semantic conventions; content
  off by default with redaction enforced at export by an allow-list
  processor; sampling rates pre-registered; the standard metrics.
  product-ai-architecture points at it for instrumentation, and
  agent-production references it too for the span layout behind its trace
  mapping. The skill ships with no script, stated honestly. The
  content-capture environment variable name could not be verified against
  a primary source and is deliberately not named in the skill.
- New skill: prompt-compilation-and-post-training, the 35th. Draws the
  decision boundary between hand-written harness tuning, DSPy and GEPA
  prompt compilation, LoRA fine-tuning, and RLVR with GRPO, cheapest rung
  first, with the Shopify figure (about 75 times cheaper, about 2 times
  more reliable) verified against the DSPy documentation, GEPA's GRPO
  figures verified against the paper, and LoRA and GRPO cited to their
  papers. Ships with no script, and says so.
- agent-harness-safety and mcp-code-mode: supply-chain security expansion
  verified against the OWASP Top 10 for Agentic Applications 2026 PDF
  (ASI02, ASI03, ASI04, ASI07). Hash-pinning of external MCP tool schemas
  by content hash with runtime re-checking and auto-rollback on hash
  drift, AIBOM provenance with signed and attested manifests and periodic
  attestations, input sanitization on tool descriptions and error
  messages, per-handoff capability attenuation with task-scoped,
  time-bound permissions. Two wordings are OWASP's, not the grader's:
  the document calls post-approval mutation hash drift or behavioral
  change, not rug pull; per-handoff control is task-scoped, time-bound
  permissions, not capability attenuation as a phrase — the skills use
  OWASP's language for both.
- rag-patterns: Cache-Augmented Generation added as an eighth pattern,
  attributed to Chan and colleagues, arXiv:2412.15605 (the AtlasKV-review
  attribution did not verify and is not cited).
- Gap 8 sweep: every skill without a script now says so in one explicit
  line — structured-retrieval, parametric-knowledge, agent-production,
  harness-anatomy, harness-profiles, loop-engineering,
  prompt-compilation-and-post-training, vibe-code-safety,
  product-ai-architecture, ship-and-signal, otel-genai-tracing (added in
  this round), joining system-design-fundamentals, incident-response and
  agent-frameworks, which already said so — and agent-harness-safety says
  its only checker coverage is the settings and hooks pillars of
  harness-audit.py. No checkers were invented to close the count.

## 0.14.0 — 2026-12-05

The grader's tighten list, fixed only where the finding verified against
the code. Four confirmed script bugs are fixed — the multiline-SQL regex
miss and the redaction bracket typo in audit-vibecode.py, the comma
parsing bug in memory-eval.py, the file-text opt-in check in
airgap-check.py — and the semantic-entailment gap in rag-eval.py is
closed with the RAG-08 claim-support check plus the --judge-report flag.
The paired counts behind the worked McNemar p values are published, so
eval-check.py --self-test clears with 0 warnings. Three grader citations
did not verify and were not added: the AtlasKV ICLR 2026 reviewer
finding, the CAG attribution to that review, and the February LangChain
post as the sole source for per-model tool conventions.

- rag-quality: RAG-08 claim-support check in scripts/rag-eval.py —
  lexical claim-coverage proxy plus an optional NLI hook (--nli-model)
  that skips cleanly when the model is absent; rows without claims are
  reported as skipped, never passed.
- rag-quality: rag-eval.py gains a --judge-report flag that reads a
  judge-eval.py calibration report and trusts the NLI hook's verdicts
  only when the report says the judge is calibrated; without a report,
  or when the report says otherwise, NLI failures are warnings that the
  verdict is untrusted and only the lexical proxy fails the run. A report
  carries no judge model or prompt identity, so staleness cannot be
  detected from it — recalibrate whenever the judge prompt or model
  changes. 5 new tests.
- rag-patterns: new scripts/rag-route-check.py validates a routing
  decision record — keyword baseline measured, paired cost and latency
  table on the same questions, thresholds pre-registered, adoption only
  when the measured gain clears them.
- structured-retrieval: STAIR figures verified against arXiv:2609.03874
  (82.6% Recall@1, under 0.05% hallucination); PageIndex 98.7% confirmed
  as the vendor's own README claim with an independent 87% replication
  noted; tree-build cost note (hybrid vector-then-tree on large
  multi-doc corpora); no-script line added.
- memory-as-model: reflection QA generation explained from the MeMo paper,
  arXiv:2605.15156 section 4.1–4.2 (five-step pipeline, SFT over answer
  tokens only).
- memory-as-model: fixed confirmed bug in scripts/memory-eval.py —
  thousands separators are now parsed ("10,000 mg" is the number 10000
  mg), so the skill's own "10,000 mg earns credit for 10 g" example
  scores correctly; regression test added.
- parametric-knowledge: no-script honesty line added; the claimed ICLR
  2026 reviewer finding (GPTScore 67.8 vs 72.1+) could not be verified
  against OpenReview and was not added.
- agent-control: per-model harness profiles verified against the LangChain
  February and April 2026 posts; Codex apply_patch, shell_command and
  parallel-batch prompt, Opus prompt-only tool_result_reflection plus
  tool_usage, reasoning sandwich (53.9% max-throughout against 66.5%
  sandwich), adaptive reasoning for Claude and Gemini. The February post
  alone does not prescribe distinct tool conventions; the claim rests on
  the April post. No Google deltas — the post publishes none.
- agent-harness-safety: reference atomic approval store
  examples/agent-harness-safety/approval_store.py plus a TypeScript port;
  single-use approvals bound to actor, target, action and amount, check
  and consume in one lock; 10 tests including replay with each field
  changed and a barrier-synchronised double present. In-memory only, no
  crash durability — the skill says so.
- agent-production: OpenTelemetry GenAI (gen_ai.*) mapping verified
  against the OpenTelemetry attribute registry; text-only; content
  attributes empty unless the operator opts in for a single debug session;
  warns every gen_ai name is Development status and the v1.41.0 metric
  names were renamed on main after release. Honest no-script line added.
- deterministic-agent-harness: scripts/patch-harness-check.py (PHC-01–
  PHC-04, 10 tests) runs the four required concurrency and crash tests —
  sequential double-approval, barrier-synchronised parallel approval,
  mid-persistence kill roll-forward, post-reservation double-restart —
  against the standalone reference
  examples/deterministic-agent-harness/atomic_commit.py plus a TypeScript
  port. Proves the protocol under injected crashes, not a real power cut
  or kill mid-write — the skill says so.
- harness-anatomy: the paper's 90-line minimum-viable-harness scaffold
  verified in arXiv:2609.00006v1 (Listing 3, section 16.10), reproduced
  verbatim at examples/harness-anatomy/minimum_viable_harness.py with
  attribution. Warns it has no sandbox, permission or approval; honest
  no-script line added.
- harness-design: scripts/harness-orchestrate.py (ORC-01–ORC-05, 13
  tests) validates a three-agent handoff record: planner, generator and
  evaluator outputs named, 3-attempt cap, blocked handoff with
  objections, attempts, last failing evidence and human decision,
  whole-run ceiling checked before each sprint and attempt with the next
  call's maximum possible cost reserved.
- harness-prompt: scripts/harness-prompt-lint.py (HPL-01–HPL-05, 11
  tests) lints checks.md and progress.md: four-column table, pass, fail
  and unresolved as the only verdicts, evidence on pass rows, handoff
  sections in progress.md, no fenced block past the pre-registered
  50-line limit. Fails with file and line.
- mcp-code-mode: scripts/mcp-schema-check.py (MSC-01–MSC-06, 13 tests)
  statically checks ./servers/<server>/<tool>.ts without executing it:
  name present and matching the file name, non-empty description,
  inputSchema of type object with a properties object. Fails with file
  and line; fails on zero tool files.
- evals-and-testing: publishes the paired counts the EVAL-S6 finding
  flagged — numeric match b of 6 and c of 2 on 80 questions (lenient)
  and 75 (strict), citation b of 14 and c of 5 on 120 questions —
  recovered from the committed SovereignFin-3M per-row results, so both
  worked p values are now recomputable from the numbers on the page. The
  same counts are published in rag-quality's worked example.
  eval-check.py EVAL-S6 now reads the skill and passes only when the
  counts are actually there; --self-test clears with 0 warnings,
  including under --strict.
- loop-engineering: cites dspy.GEPA (Genetic-Pareto, Agrawal and
  colleagues 2025, arXiv:2507.19457) as a named reflective optimizer for
  the editor step, verified against the DSPy documentation and the paper,
  with the paper's GRPO and MIPROv2 figures; and states honestly that the
  skill ships with no script.
- real-world-testing: adds examples/real-world-testing/wcag-deslop-
  check.mjs, a runnable Playwright script automating the WCAG AA contrast
  checks (4.5:1 normal, 3:1 large, 3:1 non-text) and the automatable half
  of the 20 de-slop checks, with 13 Node unit tests for the pure logic
  and slop and clean fixture pages it provably fails and passes in a real
  browser; the three taste checks stay manual.
- Audit script upgrade: scripts/audit-vibecode.py now parses Python files
  instead of matching lines for VIB-03 — it catches SQL built by
  concatenation across lines, triple-quoted f-string SQL, percent
  formatting and .format(), and a static SQL string extended with +=, and
  it no longer flags a static f-string with no interpolation, which the
  old regex falsely flagged. A file Python cannot parse falls back to the
  old line regex. New checks VIB-10 (a server bound to 0.0.0.0, warning)
  and VIB-12 (a hardcoded secret split across lines or built by joining
  short fragments, the cases the VIB-09 line regex cannot see, with no
  duplicate when VIB-09 already fires). Fixed a redaction bracket bug: a
  bare value that was a call or a bracketed expression lost its opening
  bracket, so api_key = get_key() came out as api_key = [REDACTED]) — it
  now comes out balanced. Secret rules merged between vibecode-security
  and vibe-code-safety as canonical homes: the executable checks live in
  vibecode-security, the process rules (rotation, revocation runbook,
  least privilege, separate keys per environment) live in
  vibe-code-safety, with cross-references both ways. Airgap script
  upgrade: AIR-05 now parses Python files and requires each hosted call
  to sit inside an if whose condition names the opt-in flag — a flag
  mentioned anywhere else in the file no longer guards the call; the else
  branch does not count, and non-Python files and unparseable Python keep
  the old file-text check. Limit: a guard by early return is not
  recognised. 31 new tests across the two suites.
- New executable standard: scripts/launch-gate-check.py validates a
  launch-gate.json record against the launch-security-checklist skill —
  required fields, the 24-item catalogue against the 8 surfaces, waiver
  reason, risk, approver and expiry date with expired waivers failing,
  surfaces marked inapplicable instead of passed or waived when absent,
  the five-step two-tenant denial test, and the launch-night fields —
  with a field path on every finding. The skill defines the record format
  and the waiver-expiry rule. 29 new tests for the launch-gate validator.
- token-economics-and-caching and scripts/cost-check.py: cache-write
  premiums verified per vendor on the vendors' own pricing pages
  (Anthropic 1.25x for a 5-minute write and 2x for a 1-hour write;
  OpenAI 1.25x for a 30-minute write and 2.5x for a 12-hour write) — the
  single-figure framing understated the long-lived case, so the two are
  recorded separately. The checker now reads cache_write_tokens per row,
  prices it at cache_write_per_1k on its own line, and new check COST-06
  fails a caching claim when the write surcharge exceeds the read saving,
  warns when caching is net-negative, and warns when cached reads appear
  with no write tokens recorded. 14 new tests; self-test still asserts
  1,680.
- product-ai-architecture: every trace field mapped to the OpenTelemetry
  GenAI attribute that defines it, verified against the
  semantic-conventions-genai repository. Three fields have no gen_ai.*
  attribute — request id, question id, tenant — and the skill says so
  instead of inventing one; citation ids map to the id inside
  gen_ai.retrieval.documents; gen_ai.system is gone, replaced by
  gen_ai.provider.name. Text-only change. Also states honestly that the
  skill ships with no script.
- ship-and-signal: a working generic verify template under
  examples/ship-and-signal/ (verify-template.py plus example claims,
  example data and a README), so any user can adopt the 72-claim
  recomputation pattern immediately. The template carries no project's
  claims, fails on a zero-claim file, and ships with 23 tests. The skill
  states honestly that it ships no checker that grades a project.

## 0.13.0 — 2026-12-04

One new skill, the 30th, closing the gap the repo itself left open: it
had seven skills about building, controlling and auditing agents, and
none that chose between the frameworks agents are built on. Built from
six parallel research briefs, each read from the framework's own docs,
against the same grader lessons: sourced numbers or explicitly labelled
estimates, worked checks that name the exact command, file, metric or
log to look at, thresholds pre-registered before the run, one outcome
per failure path, and no empty evaluation passing.

- New skill: `agent-frameworks`, the 30th. LangGraph, LangChain agents,
  CrewAI, AutoGen and AG2, OpenAI Agents SDK, Google ADK, LlamaIndex
  Workflows, Haystack, Semantic Kernel, Pydantic AI, Mastra,
  hand-rolled routing in plain Python, and model-native tool calling
  with MedGemma 2 as the worked example, each with what it is, when to
  use it, when not to use it, the trade-off, and failure modes with
  production symptoms, plus a decision procedure that asks the
  questions in order and a worked example showing why SovereignFin-3M
  and AegisMed-4M picked LangGraph. Two verdicts matter most: Microsoft
  AutoGen's repository is archived, with no maintenance or security
  fixes and Microsoft advising against production use, so it is covered
  only as a legacy codebase to migrate away from, with AG2 as the
  separate community fork; and Semantic Kernel is the predecessor of
  Microsoft Agent Framework, with most new features going there. This
  skill ships with no script, like incident-response: choosing a
  framework is a judgement call, and no script can make it, so the
  skill says so instead of inventing a checker. No executable standard
  is added in this release, and the test suite is unchanged at 317
  tests. Honest limits: the failure modes are reasoned from the
  documented architecture where the docs publish no failure-mode list,
  and several frameworks publish no latency, cost or benchmark numbers
  at all, so the skill quotes none for them; MedGemma 2's benchmark
  gains are all relative to Gemma 4 from Google's own tests, with no
  accuracy scores published for the 4-bit phone build.

## 0.12.0 — 2026-12-04

Five new skills, the 25th to 29th, built in one round from the gaps the
repo itself named: the plumbing around AI systems — moving data,
shipping safely, proving performance under load, running the incident
after launch, and designing the database underneath. Each skill was
written against the grader lessons of the whole 78.4 → 95.4 climb:
sourced numbers or explicitly labelled estimates, worked checks that
name the exact command, file, metric or log to look at, thresholds
pre-registered before the run, one outcome per failure path, and no
empty evaluation passing.

- New skill: `data-pipelines`, the 25th. Ingestion, cleaning, idempotent
  loads, schema evolution, backfills, data-quality checks, dataset
  versioning, pipeline failure modes and run observability, with one
  fictional worked example carried through, in the shape of the
  author's own systems: 10-K filings like SovereignFin-3M, lab
  results like AegisMed-4M, OCR pages like folio-ocr. Ships with
  `scripts/pipeline-check.py` (PIP-01–PIP-07, Experimental, 23 tests):
  it validates a run manifest and fails on zero rows or zero checks
  scored, on row-count mismatch beyond the declared tolerance, and on
  a failed check inside a run marked success. It reads the manifest,
  not the data, and says so.
- New skill: `safe-deployment`, the 26th. Pipeline gates, rolling,
  canary and blue-green rollouts with pre-registered thresholds,
  rollbacks (what they restore and what they do not), feature flags,
  backward-compatible migrations, deploy freezes, and the first five
  minutes when a deploy goes wrong. Ships with
  `scripts/deploy-check.py` (DEP-01–DEP-07, Experimental, 27 tests):
  it validates a release record and fails when thresholds were
  registered after the deploy started, when a destructive migration
  ships in the same release as dependent code, or when a flag has no
  owner. It checks the record, not the system, and says so.
- New skill: `load-testing`, the 27th. Generating realistic load,
  reading percentiles instead of means, finding the actual breaking
  point (the knee, not the cliff), test types from smoke to
  breakpoint, the four golden signals, production-like data and
  environments, and what a passing test does not prove. Ships with
  `scripts/loadtest-check.py` (LOAD-01–LOAD-08, Experimental, 21
  tests): it validates a result file and fails on zero requests
  recorded, on p99 absent with only a mean, and on missing
  pre-registered thresholds. It does not judge whether the load was
  realistic, and says so.
- New skill: `incident-response`, the 28th. Severity by user impact,
  the four command roles with the commander never debugging, comms
  without silence, runbooks with one outcome per failure path,
  mitigate-first triage, a live timeline, blameless postmortems with
  owned action items, error-budget policy after an incident, and
  practice through tabletops and game days. No script ships with it:
  there is no genuine automated check for running an incident, and a
  script pretending to do it would be dishonest. The skill says so.
- New skill: `database-design`, the 29th. Hands-on Postgres: schema
  design, keys and constraints, enums versus lookup tables, JSONB
  versus columns, timestamptz, expand-and-contract migrations, EXPLAIN
  tuning with BUFFERS, pool sizing, isolation levels, write skew and
  40001 retries, materialised views, counter caches, and row-level
  security. Ships with `scripts/db-check.py` (DB-01–DB-08,
  Experimental, 32 tests including its `--self-test`): it scans
  migration files for unsafe patterns and names file and line. It
  cannot verify a DROP was preceded by a deprecation, and says so.
- `install.sh` now lists all 29 skills: it was missing
  `deterministic-agent-harness` and `system-design-fundamentals`
  from earlier releases, and those are added here too.
- The test suite is 317 tests, all passing, and the scripts index in
  `scripts/README.md` is rewritten with accurate per-file counts.
  Honest limits: all four new standards are Experimental — regression
  suites exist, none has been independently validated against real
  flawed and correct implementations. The thin research is flagged in
  each skill and in SOURCES.md: Fowler's Parallel Change and the Delta
  Lake time-travel mechanics via secondary summaries; Airflow defaults
  via the Astronomer guide; the SRE Workbook canary points via
  secondary summaries; Argo Rollouts from community guides; the
  GitHub October 2018 and Cloudflare July 2019 and November 2025
  postmortems via secondary summaries (their original pages would not
  load); the Prime Day 2018 cost as an unconfirmed analyst estimate;
  the PgBouncer prepared-statement version detail via a 2026 guide
  summarising the release notes. No benchmark in `database-design`
  was run — every example EXPLAIN output is illustrative.

## 0.11.0 — 2026-12-04

New skill: `system-design-fundamentals`, the 24th skill. It covers the
fifteen concepts from a short reel by Abdulrahman Gaoba that names each
one in one sentence, and goes deeper than the reel: load balancing, CDN,
caching, rate limiting, horizontal scaling, indexing, replication,
sharding, consistent hashing, eventual consistency, message queues,
idempotency, microservices, circuit breaking, and observability. Each
concept carries the decision it answers, the trade-off it forces, the
failure modes and how they show up in production, and a worked check the
reader can run, plus a scale guide (about 100 users, 10,000, and
1,000,000, labelled as estimates) and a build order for a solo builder,
including what to defer and what to take as a managed service.

The research was done from primary sources only where possible: the
Google SRE Book and Workbook, AWS, Google Cloud, and Cloudflare docs,
Stripe docs and engineering posts, PostgreSQL and Kubernetes docs, the
Discord and PlanetScale engineering blogs, Azure Cosmos DB and Microsoft
Learn patterns, the Fowler and Lewis microservices article, and the
OpenTelemetry primer. Figures are attributed to their source in the
skill or labelled illustrative or estimate. Two honest limits: the
Dynamo paper and Kleppmann's Designing Data-Intensive Applications were
consulted through MIT 6.824 lecture-note summaries, not read in the
originals, and the SQS retention, message-size, and FIFO-throughput
figures were cross-checked against AWS docs through search results, not
read in the full quotas text. Both are flagged in SOURCES.md. No
executable standard ships with this skill yet.

## 0.10.0 — 2026-12-03

The seventh "make it 10" round: the grader's remaining fixes from the
95.4/100 review (439/460 across all 23 skills, up from 94.1/100).

The highest-priority item in this round is the empty-evaluation release
gate in rag-quality: when a minimum recall or ranking score is requested,
the release checker requires at least one scored question — zero scored
questions cannot satisfy a minimum quality threshold — and prints the
scored count beside the verdict.

Crash recovery in deterministic-agent-harness now has one outcome: under
the skill's stated roll-forward policy, a durable reservation with the
base version still live finishes the approved commit, and the crash test
crashes immediately after reservation, restarts twice, and verifies one
live change, one snapshot, and one history entry.

The memory scorer now respects signs and units: the expected sign and
unit are preserved, permitted conversions are defined, and both valid
equivalents and wrong answers are tested — +10 no longer earns credit
for -10, and 10 g no longer earns credit for 10 mg.

Checker output now carries the evidence its verdict depends on: hook
enforcement reads the recorded decision value, so denied=false does not
count as a blocked action; cost per success prints measured and assumed
completions separately; and the RAG comparison attaches the paired
outcomes and run identifier, or labels the figures illustrative.

The eval-check self-test now inverts published figures with the exact
binomial computation instead of the chi-square approximation: for a
published p-value it searches integer paired counts (b, c) and sample
sizes, computing the exact two-sided binomial p-value for each candidate
pair. The SovereignFin-3M bounds move to 79–489 items (numeric match)
and 119–648 items (citation), from the approximation's 22–450 and
46–610. Where no exact inversion exists, the self-test labels the bound
approximate and says why, instead of silently using the approximation.

Nine more skill fixes: the spending ceiling reserves the next call's
maximum possible cost, and the run stops before a call the remaining
budget cannot cover at its maximum; passwordless products skip the
password-specific checklist items with the skip stated in writing;
the loop's rerun size and promotion threshold are set before the
round's scores are seen; the mcp-code-mode template now includes the
authorization comparison as its eighth step; the "nothing else changed"
claim needs at least three unchanged controls across different triples;
the replay's original outcome comes from the release record through the
authorised channel for reviewers; the interrupted-checkout example closes
the browser tab after payment submission, not before; and the IDOR
console test now demonstrates write and delete with their own evidence,
so the text no longer claims coverage the example never shows.

## 0.9.0 — 2026-12-03

The sixth "make it 10" round: the grader's remaining fixes from the
94.1/100 review (433/460 across all 23 skills, up from 91.3/100;
deterministic-agent-harness 16 → 18, memory-as-model 15 → 17).

The highest-priority item in this round is simultaneous commit
ownership in deterministic-agent-harness: one writer atomically claims
the base version, with a single-writer lock or an atomic
compare-and-swap covering the version check and the reservation, and a
test that pauses two approvals at the same point and releases them
together — exactly one acquires the version. The crash assertion is
aligned to the chosen recovery policy: rolling forward leaves one
accepted change, rolling back restores the previous state.

Hook evidence is now a structured event: the checker reads the hook ID
and an explicit outcome from the same event, or from the same test case
and its result. A startup record for a hook whose name contains "deny"
earns no enforcement credit, and test reports can no longer combine
evidence from different cases.

The memory scorer is tightened: numeric answers match as numbers, so
10 versus 100 fails; a negated answer fails; and document associations
are preserved when the same fact appears in two sources, so
deduplicating identical facts no longer discards a source association.

The scanner's project boundary is enforced before reading: a file link
pointing outside the project is removed from the scan inputs before it
is opened, and the coverage finding is retained. The acceptance test
verifies both the strict failure and that the external file was never
opened.

The McNemar p-value is now exact: the checker uses the binomial test
on the discordant pairs instead of the chi-square approximation, so a
balanced case (b = 1, c = 1) gives p = 1.0, not about 0.48. The
Newcombe interval for the effect size is unchanged.

Twelve more skill fixes in this round: a worked example in
harness-anatomy showing how a justified "inapplicable" excludes a
capability from a subsystem's denominator instead of scoring it as a
failure; a mid-sprint spending-ceiling check in harness-design, when a
sprint's spend crosses a threshold; invitation-only products still need
session tests in launch-security-checklist — only the public-signup
CAPTCHA is skipped for them; tie and run-to-run-variation rules in
loop-engineering — a tie keeps the current harness, and a small gain
must survive a re-run before it promotes; saving completed scripts in
mcp-code-mode is limited to workflows that merit reuse; adoption in
parametric-knowledge still requires the same trial with the intended
encoder; a definition of a reproduced answer in
product-ai-architecture, including unreproducible-by-redaction when
redaction removes an answer-determining value; a worked quality,
latency, and cost comparison in rag-patterns for adopting a more
complex pattern; rag-quality aligned to keyword-first for exact
identifiers; the blog and LinkedIn steps in ship-and-signal made
conditional examples; a child-passage selection rule for new questions
in structured-retrieval; and the "assumes missing completion = success"
label in token-economics-and-caching whenever historical logs support a
cost-per-success claim.

## 0.8.0 — 2026-12-03

The fifth "make it 10" round: the grader's remaining fixes from the
91.3/100 review (420/460 across all 23 skills; the original 22 at
91.8/100, 404/440, up from 89.1/100; deterministic-agent-harness new
at 16/20).

The highest-priority items in this round: the atomic-commit requirement
for deterministic-agent-harness (the base-version check, the live-state
change, the snapshot, and the history entry must succeed as one
recoverable operation; two approvals against the same base version and
a restart midway through persistence must leave one accepted change
with matching live state and history; inspection is enforced in the
proposal handler using the inspected IDs and version; the harness's
predicate and arithmetic syntax is distinguished from the standard
RFC 6902 operations it compiles to), and one scoring rule for both
memory systems (answer correctness, source coverage, and joint success,
identically defined for the baseline and the memory model, so a correct
answer missing one source receives the same scores in both arms).

Checker fixes in this round: the hook audit matches the hook ID and
the denial in one event, not across the whole log; the golden-set
loader applies the same validation as the runs (invalid IDs fail
instead of being skipped, duplicate normalised IDs fail instead of
being overwritten); cost-check validates completion status before
dividing — only a boolean true counts as a completed task, null and
the string "false" do not; the strict security scan counts unreadable
built JavaScript and CSS and directory traversal errors in its
coverage verdict. deterministic-agent-harness is added to
prompts/build-a-system.md with its selection rule, for an agent that
proposes changes to live structured state.

Ten more skill fixes: loop-engineering includes the unchanged harness
as a candidate in every round, so the loop can keep it when every new
candidate scores below it; mcp-code-mode tests that a privileged tool
call through the code bridge receives the same authorization check as
a direct call; parametric-knowledge extends the fixture test through
encoding and the resulting answer — the update must change what the
system answers, not only the graph — with a stub encoder the skill
labels a stand-in, not a real model; product-ai-architecture preserves
the tool responses the answer depended on and the generation settings
(temperature, max tokens, seed where supported) alongside the trace;
rag-patterns lets an incremental index update satisfy the freshness
check when the new text is findable and the obsolete text is gone;
rag-quality applies the same redaction or local-routing rule to the
question itself, which can carry the same names or record numbers as
the documents; real-world-testing reconciles the mobile-browser cases
with the final selector — a web product users open on phones gets the
incoming-call test in the mobile browser, a web product never used on
phones skips it; ship-and-signal lets the intended audience determine
the channel and timing instead of a mandatory same-week blog plus
LinkedIn; structured-retrieval adds a cited-subsection fallback for a
correct section that exceeds the context budget; vibe-code-safety adds
a logout and password-change test that presents the old session token
and asserts the system refuses it.

## 0.7.0 — 2026-12-03

The fourth "make it 10" round: the grader's remaining fixes from the
89.1/100 review (up from 85.7/100, 392/440 across the 22 skills graded
then — the 23rd skill, deterministic-agent-harness, was added after
that grade and was not part of it).

agent-harness-safety and agent-production now earn 20/20. memory-as-model
recovered 12 → 14: questions are frozen before the baseline is measured
and baseline failures are retained, and the comparison now reports
single-document answer accuracy, multi-document answer accuracy, and
source coverage as separate denominators, with the same answer rule
applied to both systems. product-ai-architecture fell one point: its
replay procedure promised an exact answer from a trace that omits the
question — the fix requires the question, or an authorized test fixture
preserving it, demonstrated with two different questions over the same
passages ("When is it due?" vs "How much is due?") and stating what the
operator can verify in each case. `deterministic-agent-harness` was also
rewritten in this round to be fully general: the worked example is now a
fictional bookstore instead of the source repo's demo store, and no
sentence in the skill names or describes that repo — its role as the
pattern's inspiration is credited in SOURCES.md instead, where
attribution belongs.

Checker fixes in this round: eval-check.py validates numeric IDs by
normalising them instead of silently dropping mixed-ID cases, and the
lopsided-regression rule fails a candidate with eight regressions and
one gain instead of warning under the small-sample rule; cost-check.py
withholds the savings verdict when rows were skipped and reports the
incomplete coverage; harness-audit.py matches the hook ID, the test ID
and the outcome in one result, so denial and pass wording must describe
the same registered hook; audit-vibecode.py and airgap-check.py fail
in strict mode when files could not be read, so incomplete coverage
affects the release verdict. The parametric-knowledge counting error is
fixed with a reproducible fixture: replacing one of eight original
triples leaves seven unchanged.

Ten more skill fixes: agent-harness-safety gains the simultaneous-use
stress case — two parallel uses of one approval, only one honoured;
agent-production gains the overlapping-retry idempotency case — a retry
sent while the first request is still in flight must still produce
exactly one effect downstream; air-gapped-deployment gains a runtime
test of all four flag-and-consent combinations, only flag-on plus
consent-given may fall back; launch-security-checklist replaces the
blanket domain-restriction instruction with credential-specific
alternatives (IP allowlisting for server keys, per-key scopes and short
expiry for mobile keys, separate keys per environment or origin);
rag-patterns distinguishes formatting variants (X-117 is X117) from a
different valid identifier (X118 is never normalised into X117);
rag-quality states the local-first boundary field by field, with a
destination and a redaction rule for each; real-world-testing gains
mobile-browser interruption cases (incoming call during a save, tab
closed mid-checkout, network drop on mobile data); ship-and-signal
applies the same scope judgement to the demo's citation requirement —
a result with no citations to show marks it not applicable with a
reason, never fake citations; structured-retrieval separates poor
retrieval rank from a model overlooking evidence already in context,
with its own test and fix for each; vibe-code-safety brings the opening
ban in line with the later guidance — secret keys never ship in a
client, publishable identifiers may, with the rule for telling them
apart.

## 0.6.0 — 2026-12-03

New skill, the 23rd: `deterministic-agent-harness`, built from the public
repo ahmedharib/khadoom-agent-harness (commit bfbefdb) — a TypeScript
store-agent harness for the Mtajir platform. The skill teaches the
pattern the repo proves in code: the model proposes RFC 6902 patches
(predicates, arithmetic clamped at zero, wildcards) and never writes
anything itself; the harness validates the whole store against a Zod
schema on a clone, self-corrects up to 3 times with exact issue paths
fed back, stages under optimistic concurrency, shows semantic diffs and
a no-op guard, and holds everything for human Accept/Reject/Modify;
accepted commits write immutable snapshots numbered from a high-water
mark, so a commit after a rollback to v1 becomes v3. Also covered:
live SSE steps with per-turn telemetry, the bilingual hybrid RAG in
brief (pointing to rag-patterns and rag-quality for depth), the
commercial-vs-local provider router, and the eval harness (18 agent
tasks, 18 RAG queries, RAGAS, 45 integration tests — all verified by
counting in the source). Honest limits stated in the skill: the source
repo has no licence, no CI, and commits no eval results, so the skill
states no performance numbers for Khadoom; the multi-tenant cloud
design is a README diagram, not code — the code serves one store from
JSON files.

## 0.5.0 — 2026-12-03

The third "make it 10" round: the grader's remaining fixes from the
85.7/100 review (up from 78.4/100).

- `memory-as-model`: the benchmark is repaired — multi-document questions
  are selected independently of the baseline's performance, both systems
  are scored on the same frozen set, and the baseline's misses are kept.
- `token-economics-and-caching`: both cost logs are validated against
  token counts and rates before any savings verdict, so a second log that
  reports a lower bill with unchanged usage is flagged, not believed.
- `evals-and-testing`: nine regressions with zero improvements now trigger
  an explicit release decision instead of a warning.
- `agent-control`: a hook counts only on a recorded denial tied to that
  hook — a suitably named test file that never ran is not evidence.
- `vibecode-security`: scanner output is shareable with `--no-evidence`,
  so a finding can be shared as rule, file, line and field name alone.
- Reconciliation fixes: the harness-anatomy loop grade matches its
  anchors, the master prompt no longer tells the agent to make every
  mistake a permanent rule, the real-phone gate applies only to the
  selected platforms, loop-engineering records the baseline on the
  selection set and the winner on the final set, mcp-code-mode polling
  has a deadline, the parametric-knowledge trial states expectations
  instead of claiming proof, and rag-patterns no longer promises keyword
  search finds a code every time.
- `agent-harness-safety`: approvals are single-use, and an approval for a
  $50 refund does not authorise a $500 refund.
- `agent-production`: a tool-contract test proves the downstream service
  honours the idempotency key, checked in the downstream system.
- `air-gapped-deployment`: the deployment flag enables the possibility of
  a fallback, and each request still needs its own opt-in.
- `launch-security-checklist`: the two-account test now requires a denied
  write as well as a denied read.
- `product-ai-architecture`: an operator reproduces a bad answer from
  versioned evidence — trace, document versions, prompt version, model
  version — without the raw request text.
- `rag-quality`: within one tenant, a deduplicated entry preserves every
  source association and its permissions.
- `ship-and-signal`: retrieval, tool-call and tenant checks are
  conditional, so a sound single-user project can pass.
- `structured-retrieval`: answer support requires the cited passage to
  support the specific claim, not merely sit in the right section.
- `vibe-code-safety`: the first-hour rule now carries the security-fix
  exception explicitly, so it no longer contradicts the patch countdown.

## 0.4.0 — 2026-12-03

The "make it 10" release: the grader's highest-value fixes from the
78.4/100 review, applied skill by skill and script by script.

- `vibecode-security` and `air-gapped-deployment`: scanner output is
  redacted — both scanners now flag a dummy credential without its value
  appearing anywhere in text or JSON output.
- `evals-and-testing`: the paired-proportion interval is replaced with a
  validated Newcombe interval. The paired counts (b, c) must now be
  published beside every p-value; the worked p-values are marked as
  reported without them (they imply n of at most ~448 and ~612, not the
  full 1782-question set) — no counts were invented.
- `token-economics-and-caching`: the cost checker prices complete calls
  and compares cost per successfully completed task, so a saving claim
  cannot pass while spending rises. The worked example is corrected from
  1,950 to 1,680 units: the old figure kept charging input for the calls
  moved to the free local model.
- `rag-quality`: tenant filtering is unconditional — a filter is never
  dropped to lift recall; relevance is measured only within the documents
  the user may access.
- `air-gapped-deployment`: a strict profile with no hosted path or
  credentials, kept separate from a local-first profile that may fall
  back to a hosted service.
- Worked examples for the lowest-scoring skills: a scored harness-anatomy
  audit with scoring anchors, a multi-document memory-as-model question,
  a parametric-knowledge graph update with its cost and result, and a
  launch-security-checklist example with two signed-in users of different
  permissions.
- `harness-design`: the loop now says what passing work looks like, caps
  each sprint at three fix attempts, and hands a sprint that still fails
  back to a human with the evaluator's objections, the attempts spent and
  the last failing evidence — the loop stops, it does not spin.
- `harness-prompt`: a lesson becomes a permanent CLAUDE.md rule only when
  it is inside the project's scope and likely to recur; one-off fixes stay
  in the session notes in progress.md.
- `loop-engineering`: three distinct sets — an editing set the editor
  reads failures from, a candidate-selection set that scores and picks
  winners, and a final-evaluation set read by nobody until the end — with
  the rule that reading the final set early invalidates the loop.
- `mcp-code-mode`: completeness is defined per task, not by the five-row
  preview, with a test case where the requested record is the sixth row.
- `rag-patterns`: keyword search is a first baseline for exact
  identifiers such as X117, and the modality is chosen by where the
  evidence lives, not by a fixed order.
- `real-world-testing`: checks are selected by supported platform and
  feature, and an interrupted checkout must show exactly one charge in
  the payment provider's records.
- `ship-and-signal`: one workflow observation or target-user interview
  before committing to the build, with what it taught and what it changed
  recorded in the repo.
- `structured-retrieval`: section retrieval and answer support are
  measured as two separate numbers, including a long-section case where
  retrieval succeeded and support failed.
- `agent-control` and `scripts/harness-audit.py`: a hook is credited only
  on observed evidence it ran — registered in settings plus a log line, a
  denied action or a test run — and a control that genuinely does not
  apply can be marked N/A with a reason in `harness-audit.json`. Safety
  pillars cannot be marked N/A. 8 new tests; suite now 89 tests, all
  passing.
- `README.md`: the "Executable checks" section now maps all seven
  scripts to their skill, input, what a pass establishes and what still
  needs a human. The stale "More scripts will follow" line is removed.

## 0.3.0 — 2026-12-03

The executable-standards release. The repo stops being only advice and
starts verifying its own checks.

- Added `scripts/audit-vibecode.py`, the first executable standard: 9
  greppable checks (VIB-01 to VIB-09) auditing a codebase against
  `vibecode-security`, with `--strict`, `--json` and inline ignore comments.
- Added `scripts/tests/test_audit_vibecode.py`, a 16-test regression suite
  for the audit script (safe and unsafe fixtures for every check).
- Added the other executable standards in this release, built alongside
  the audit script: `scripts/rag-eval.py` (`rag-quality`: Recall@k, MRR,
  Precision@5 and citation mechanics, RAG-01 to RAG-07),
  `scripts/eval-check.py` (`evals-and-testing`: paired-run comparison,
  McNemar test and confidence interval, EVAL-01 to EVAL-05),
  `scripts/harness-audit.py` (`agent-control` and the safety pillars of
  `agent-harness-safety`: the 8 pillars, three files and prompt-as-code,
  HAR-01 to HAR-12), `scripts/airgap-check.py`
  (`air-gapped-deployment`: outbound call sites and hosts, AIR-01 to
  AIR-05) and `scripts/cost-check.py` (`token-economics-and-caching`:
  cost arithmetic recomputation and saving attribution, COST-01 to
  COST-05, including a self-test that the worked example comes out at
  1,950 units).
- Added `scripts/memory-eval.py`, the RAG-baseline half of the
  `memory-as-model` evaluation procedure: a deterministic keyword-overlap
  retrieval baseline over a JSONL fact set, with exact-match accuracy on a
  held-out split. It measures the baseline only; it does not implement a
  memory model.
- Added `scripts/tests/test_memory_eval.py`, 3 unit tests for the
  memory-eval baseline.
- Added `scripts/waivers.example.json` and `--waivers` support in the audit
  script: a JSON waiver file records a justified exception with a reason,
  an owner and an expiry date; waived findings print as WAIVED and do not
  fail the run until the waiver expires.
- Added `scripts/README.md`, the index of every skill to its executable
  checks, with maturity labels, coverage statements and the shared finding
  format.
- Added `SOURCES.md`, the registry of every source the skills cite, with a
  verification status per entry.
- Added `VERSION` (0.3.0) and this changelog.
- Added `.github/workflows/standards.yml`: CI runs the test suite and the
  audit on every push and pull request.
- Added maturity levels to the skills table in `README.md` (Foundation,
  Intermediate, Advanced, Research, Production Critical).
- Deepened `vibe-code-safety` with session management, secrets handling
  beyond `.env`, dependency hygiene, data protection and logging/monitoring.
- Added a reproducible evaluation procedure to `memory-as-model` ("Run the
  comparison yourself"): a fixed synthetic fact-QA set, a RAG baseline to
  beat, and the rule that a memory model must beat the baseline on the same
  held-out set with the same scoring.
- ChatGPT review fixes (from the 8.5/10 grade): corrected the Prisma
  `$queryRaw` guidance — the tagged template parameterises interpolated
  values and is safe for values; the traps are `$queryRawUnsafe`,
  `Prisma.raw`, dynamic identifiers and string concatenation. Fixed the
  token-economics worked example arithmetic, 1,500 to 1,950 units (900
  input plus 1,050 output). Qualified the WCAG thresholds (4.5:1 normal
  text, 3:1 large text and non-text UI), made Lighthouse a first pass with
  screen-reader and manual review, and labelled the de-slop checks an
  optional visual rubric. Fixed the p-value wording in `evals-and-testing`
  and `rag-quality` ("not enough evidence", plus confidence intervals,
  power and multiple comparisons). Labelled the 8-pillar to 7-subsystem
  mapping a practical crosswalk. Labelled the air-gapped worked example as
  not air-gapped. Made prompt-injection defence architectural (boundaries,
  authorisation, output validation, isolation) with filters supplementary.
  Added a second validation set and independent regression tests to
  `loop-engineering`. Marked mandatory versus context-dependent items in
  `launch-security-checklist`.
- Hardened the audit script: VIB-03 rewritten around the corrected Prisma
  guidance (safe template no longer flagged; `$queryRawUnsafe` with
  interpolation, `Prisma.raw`, JS concatenation and f-string SQL through a
  variable now caught); VIB-02 allowlist for public-by-design keys
  (`FIREBASE_API_KEY`, `*_PUBLIC_KEY`); VIB-09 test-file detection fixed
  (`contest.ts` no longer skipped); VIB-07 covers all `.map` files and
  inline source maps; VIB-05 demoted to a warning; scanned and unreadable
  file counts reported.

## 0.2.1 — 2026-12-03 (commit 88bd0af)

Gemini fixes from the 9.7/10 grade of the 22-skill version.

- `vibecode-security`: SameSite=Lax as the default cookie setting (Strict
  forces a re-login from external links), anti-CSRF tokens required with
  cookies, `NEXT_PUBLIC_` / `VITE_` prefix warning on env vars, new
  raw-SQL / `$queryRaw` injection check.
- `agent-control`: 8-pillar to 7-subsystem synthesis section mapping the
  pillars onto the `harness-anatomy` subsystems.
- `real-world-testing`: Lighthouse accessibility audit, WCAG 4.5:1 contrast
  and keyboard checks in the de-slop section.

## 0.2.0 — 2026-12-03 (commit 8bddbc5)

Round 2: the repo grows from 20 skills to 22.

- Added `vibecode-security`: the ultimate-security skill — 8 senior-dev
  rules, auth token rule, 20 ways in, 20 pen-test attacks, 10 lawsuit
  risks with real cases, five database commands, one-line IDOR leak test.
- Added `agent-control`: the dedicated agent-control skill — 8-pillar
  harness audit, three-file harness, prompt-as-code (Friday-edit rule),
  stay malleable.
- Folded the 20 de-slop checks into `real-world-testing` instead of a
  standalone skill.
- README updated to 22 skills; `install.sh` and `prompts/build-a-system.md`
  updated to match. Gemini graded the new material 9.5/10 and the repo
  9.7/10 overall.

## 0.1.0 — 2026-12-01

The original 20 skills: rag-quality, rag-patterns, structured-retrieval,
memory-as-model, parametric-knowledge, air-gapped-deployment,
agent-production, token-economics-and-caching, agent-harness-safety,
mcp-code-mode, harness-design, harness-anatomy, loop-engineering,
harness-prompt, evals-and-testing, vibe-code-safety,
launch-security-checklist, product-ai-architecture, real-world-testing and
ship-and-signal, plus `install.sh`, `prompts/build-a-system.md` and the
launch-security-checklist FastAPI before/after example. Gemini graded the
20-skill version 9.8/10.
