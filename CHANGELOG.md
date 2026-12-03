# Changelog

Versioning rule: the repo has one version. A skill and its executable
standard share that version and must change together — a skill edit that
changes what is checked must land in the same release as the script edit
that checks it, and the CHANGELOG entry names both.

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
