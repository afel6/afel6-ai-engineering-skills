# Changelog

Versioning rule: the repo has one version. A skill and its executable
standard share that version and must change together — a skill edit that
changes what is checked must land in the same release as the script edit
that checks it, and the CHANGELOG entry names both.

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
