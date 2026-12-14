# afel6-ai-engineering-skills

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Markdown](https://img.shields.io/badge/Markdown-skills-blue.svg)](README.md)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-compatible-orange.svg)](install.py)
[![Cursor](https://img.shields.io/badge/Cursor-compatible-blue.svg)](install.py)
[![Muse](https://img.shields.io/badge/Muse-compatible-green.svg)](install.py)

40 skills for building AI systems that are measured, safe and shippable. Each skill is a folder with a `SKILL.md`: YAML frontmatter (`name` and `description`) and a Markdown playbook a coding agent reads and follows. Some skills bundle a checker script, and the installer copies it in with the skill. No vendor lock-in and no guarantees: checklists and methods you can check.

Made by **Raouf** ([afel6](https://github.com/afel6)), a computer and petroleum engineer who builds AI agents, RAG systems, full-stack apps, and engineering software.

## The skills

| Skill | Use it when you need to | Level |
| --- | --- | --- |
| `rag-quality` | Measure, gate and debug a running RAG system: golden sets, Recall@k, citation checks, McNemar, CI gates, tenant-isolation tests. | Production Critical |
| `rag-patterns` | Choose the simplest retrieval design that fixes a measured failure, from BM25 up to agentic, multimodal and section-tree retrieval for long structured documents. | Intermediate |
| `graphrag-knowledge-graph` | Build, update and evaluate a GraphRAG knowledge graph once `rag-patterns` has chosen one: schema-led entity and relation extraction with gleaning, entity resolution, Leiden communities with cited summaries, local, global and DRIFT search, incremental updates with chunk-level provenance, indexing cost, and evals against plain vector RAG. | Advanced |
| `permission-aware-retrieval` | Show each user only what they may read in RAG and search: ACLs and tenant on every chunk, group sync and staleness windows, pre- vs post-filter trimming, per-tenant namespaces, no leak through citations, caches, embeddings or logs, an audit log and adversarial permission tests. | Production Critical |
| `document-ingestion-and-ocr` | Ingest PDFs and scans you can trust: layout parsing, multi-column reading order, table cells, figure captions, OCR confidence floors. | Intermediate |
| `structured-extraction` | Pull typed fields from text, email, transcripts or OCR output with an LLM: schema first, null vs absent, structured outputs and their limits, bounded repair, a source quote per value, review routing, chunk merge, field-level F1 gated in CI. | Intermediate |
| `memory-vs-rag-research` | Weigh research-scale alternatives to RAG (a MeMo memory model, AtlasKV) and trial them fairly against a RAG baseline. Opt-in, not for everyday retrieval fixes. | Research |
| `agent-frameworks` | Choose how to build an agent: LangGraph, CrewAI, AutoGen/AG2, OpenAI Agents SDK, Google ADK, Claude Agent SDK and others, or plain code with tool calling. | Intermediate |
| `agent-production` | Harden a tool-using agent: state machine and step caps, least-privilege tools, approval gates, budgets, idempotent retries, human handoff. | Production Critical |
| `agent-workflow-orchestration` | Run LLM calls, tools, human approvals and agents as a durable workflow: workflow or agent, the five composable patterns, checkpoints and replay, idempotency keys, bounded retries with jitter, timeouts, sagas, human-wait timeouts, fan-out and loop caps, dead letters, and an engine chosen by need. | Advanced |
| `agent-harness-safety` | Enforce an agent's rules in code: PreToolUse deny hooks, host allowlists, per-agent credentials, single-use approvals, MCP pinning, an audit log. | Production Critical |
| `workload-authorization-grants` | Let an autonomous agent sign in to an MCP server or API as itself: WAG grants exchanged for scoped tokens with no refresh token, the ten Managed Agents checks, Claude Tag gateway and token-endpoint rules. | Advanced |
| `agent-harness-audit` | Audit how a coding agent is set up (8 pillars) or how your own harness is built (7 subsystems), plus per-model harness profiles. | Advanced |
| `unhobbling-agent-harnesses` | Cut the scaffolding a newer model no longer needs (nine anti-patterns, two audits), keep approvals and hard limits, and prove each cut on paired before-and-after runs. | Intermediate |
| `harness-prompt` | Run a long, multi-session task under a harness when you ask for one: plan, checks with evidence, a handoff file, a three-attempt cap, or a planner/generator/evaluator app build. | Intermediate |
| `recursive-improvement-loop` | Run a recursive self-grading harness improvement loop (grounded in Harness²): freeze disjoint scoring splits first, propose deterministic patches in reversible staging, score every candidate, and keep only a strict winner. | Research |
| `deterministic-agent-harness` | Let a model change live structured state safely: propose-only tools, JSON Patch, validation on a clone, human approval, atomic commit, immutable history. | Production Critical |
| `executable-decision-graphs` | Skip the model call after routine tool steps: graphs with literal arguments and receipt guards, guarded reuse, certified callback substitution, judged on whole-task tokens (HarnessMM paper). | Research |
| `mcp-code-mode` | Run MCP tools as code when schemas or outputs flood the context: typed tool files loaded on demand, filtering in a sandbox, pinned server schemas. | Intermediate |
| `terse-agent-chat` | Keep agent chat minimal during work (decisions, blockers, paths, exact numbers); end ordinary tasks with result and blocker only, and write one text-and-diagram explainer only when the user asks for a deliverable. | Intermediate |
| `how-to-build-a-skill` | Build or review a skill against one executable standard: provenance for every claim, a source type beside every token figure, no forbidden figure, a checker that can fail and survives non-ASCII input, regression tests, docs that match the code, Windows-safe scripts, stated licences and an install proof. | Intermediate |
| `evals-and-testing` | Judge whether a change made an LLM, RAG or agent product better: frozen golden set, paired comparison, exact McNemar, CI regression gate. | Production Critical |
| `judge-calibration` | Calibrate an LLM judge on 50+ human-labelled items (Cohen's kappa, position, length and self-preference bias) before trusting its scores. | Advanced |
| `voice-interfaces` | Build and test voice interfaces, English first: cascaded STT-LLM-TTS or speech-to-speech, VAD, endpointing and barge-in, a per-stage latency budget at p50 and p95, ASR chosen by WER measured on your own accent, noise, channel (8 kHz telephony vs wideband) and domain slices under a declared normaliser, SSML and pronunciation lexicons, read-back of critical entities, telephony, captions, consent and recording disclosure, and a regression gate; Arabic (dialects, Arabic normalisation, CER, right-to-left transcripts) and other languages as locales. | Advanced |
| `otel-genai-tracing` | Trace LLM calls, retrieval, tools and agents with the OpenTelemetry GenAI conventions: content off, allow-list redaction, sampling that keeps errors. | Intermediate |
| `prompt-compilation-and-post-training` | Pick the next lever for a plateaued LLM system, cheapest first: harness tuning, a self-grading edit loop, DSPy/GEPA, LoRA, RLVR with GRPO. | Advanced |
| `token-economics-and-caching` | Estimate and cut what an LLM feature costs: cost per completed task, prompt-cache break-even, token budgets, fallback routing, savings proven from logs. | Intermediate |
| `product-ai-architecture` | Design the layers of a company AI assistant: identity, grounding, scoped tools with approval, RBAC in retrieval, injection boundaries, routing, traces. | Advanced |
| `system-design-fundamentals` | Choose the scaling mechanism that fixes a measured bottleneck: load balancer, CDN, cache, rate limit, replicas, sharding, queues, circuit breakers, SLO alerts. | Intermediate |
| `database-design` | Design and review PostgreSQL schemas, migrations, queries, pools and transactions: lock-safe DDL, EXPLAIN, PgBouncer modes, isolation and retries, RLS. | Intermediate |
| `data-pipelines` | Build batch or webhook ingests others can trust: source contracts, idempotent loads, schema evolution, safe backfills, quality checks, a run manifest. | Intermediate |
| `data-dashboards` | Design and review dashboards people act on: decision and audience first, a metrics catalogue with owners, rates with numerator and denominator, latency percentiles, time zones and partial periods, freshness on the page, SLO thresholds, accessible charts, tenant filters, LLM cost and quality panels. | Intermediate |
| `air-gapped-deployment` | Run an AI system offline or local-first: VRAM sizing, a quantization chosen by eval, verified offline transfers, egress blocking, a network-off proof. | Advanced |
| `vibecode-security` | Set up and audit a web app an AI assistant built: secrets, network exposure and dependencies before you build; auth, RLS/IDOR, raw SQL, injection and leak tests before it ships. | Foundation, Production Critical |
| `launch-security-checklist` | Make the go/no-go call for a public launch: every item ticked or waived with an approver and an expiry, plus the two-tenant storage test. | Production Critical |
| `real-world-testing` | Write a pre-release manual QA pass for a mobile app or mobile-web checkout: calls, app kill, dropped network, payments that charge once, real devices. | Intermediate |
| `safe-deployment` | Plan how a change reaches production: CI and environment gates, rolling, canary or blue-green, pre-registered rollback thresholds, flags, freezes. | Production Critical |
| `load-testing` | Plan, run and read load, stress, spike, soak and breakpoint tests with k6, Locust or JMeter: thresholds set first, percentiles, finding the knee. | Intermediate |
| `incident-response` | Set up how a team runs incidents: severity by user impact, roles and handoff, update cadence, runbooks, blameless postmortems, drills. | Intermediate |
| `ship-and-signal` | Build one portfolio project that gets you hired in AI engineering: one industry, one end-to-end system, every README number backed by a recompute script. | Foundation |

Level is a maturity judgement: Foundation means start here, Intermediate and Advanced mean working knowledge you can apply today, Research means paper-based and experimental, and Production Critical means the skill gates a launch or a release.

## Install

You need git and Python 3.10 or newer. The installer uses the standard library only.

```bash
git clone https://github.com/afel6/afel6-ai-engineering-skills.git
cd afel6-ai-engineering-skills
# then pick one:
python install.py      # Windows
python3 install.py     # macOS and Linux
bash install.sh        # any bash: runs install.py with python3, or python when python3 is missing
```

On a terminal, the installer asks which agent you use and which skills you want, then copies each chosen skill into that agent's skills folder. It never replaces an installed skill unless you answer `y` or pass `--force`.

| Option | What it does |
| --- | --- |
| `--agent claude` | `~/.claude/skills` (the default when no terminal can ask) |
| `--agent cursor` | `.cursor/skills` in the folder you run it from |
| `--agent muse` | `~/workspace/custom-skills` |
| `--agent dir --target DIR` | any folder; `--target DIR` wins over `--agent` |
| `--skills all` or `--skills a,b,c` | which skills; `python install.py --list` prints the names |
| `--force` | replace skills that are already installed |
| `--dry-run` | show what would be copied, write nothing |
| `--list` | print the skill names and exit |

The agent folders are created with their parents. A `--target` folder is created only when its parent exists, so a typo cannot make a new tree. A target inside one of this repo's own source folders (a skill folder, `scripts/`, `examples/` or `servers/`) is refused with exit 2, because the next install would copy it along with the skill. `--dry-run` checks the target the way a real run does and exits 1 for a folder it could not use. Off a terminal it also names a skill that is already installed and would be left as it is, and exits 1 for it, as the real run does; with `--force` it says the skill would be replaced.

**Scripts, CI and Git Bash.** When stdin is not a terminal (a script, CI, an agent running the command), the installer cannot ask, so pass `--skills`; without it, it exits 2 and writes nothing. Git Bash's default window (mintty) is not a terminal to Python either, so pass `--skills` there too, or run the installer from PowerShell or cmd. Off a terminal, a skill that is already installed is left as it is unless you pass `--force`; the run names it and exits 1.

```bash
python install.py --agent claude --skills rag-quality,evals-and-testing
python install.py --agent claude --skills all --dry-run
```

Exit codes: 0 done, 1 install error (a missing file, a link, an OS error, or a skill left in place), 2 usage error.

**What an installed skill holds.** Every file of the skill folder, plus each repo file its Markdown calls as `${CLAUDE_SKILL_DIR}/<path>` (a checker in `scripts/`, an example in `examples/`) and the helper modules that file imports, at the same relative paths. So the repo's `scripts/rag-eval.py` is installed as `rag-quality/scripts/rag-eval.py`, and the skill's `python "${CLAUDE_SKILL_DIR}/scripts/rag-eval.py"` finds it there.

**Update.** Pull, then reinstall over the old copies:

```bash
cd afel6-ai-engineering-skills
git pull
python install.py --agent claude --skills all --force
```

`--force` replaces each installed copy, including any edits you made to it. Skills that were merged into others leave their old folders behind; the [CHANGELOG](CHANGELOG.md) entry for each release lists removed skill names, and you delete those folders by hand.

**Uninstall.** The installer has no uninstall command: delete the skill's folder from the agent's skills folder.

```bash
rm -rf ~/.claude/skills/rag-quality                                       # bash
Remove-Item -Recurse -Force "$HOME\.claude\skills\rag-quality"            # PowerShell
```

## How Claude Code finds a skill

Claude Code reads the frontmatter of every installed skill. The `description` decides when a skill is used: Claude matches your request against it and loads the skill body only then. The `references/` files a skill names load only when the skill says to read them.

Every description here starts with "Use when ...", names the job first, and ends with "Not for ..." plus the skill that wins instead, so a skill loads for its own job and hands near-misses on. Descriptions are 400 characters or fewer, and `name` equals the folder name. You can also ask for a skill by name.

Personal skills live in `~/.claude/skills/<name>/`. For one project only, install into its `.claude/skills/` folder: `python install.py --target <project>/.claude/skills --skills ...` (the `.claude` folder must exist).

## Other agents

Skills are plain Markdown, so any agent that reads a file can use them. `--agent cursor` and `--agent muse` install for Cursor and Muse; Muse reads each skill's `skill.yaml`, which carries the same name and description as the frontmatter. For Codex, Copilot or Gemini CLI, install with `--target` into the folder that agent reads; [docs/agent-adaptation.md](docs/agent-adaptation.md) lists the folders and the equivalents of CLAUDE.md and hooks.

## Start from an idea

Have an idea for a system and want the agent to build it? Use the master prompt
in [prompts/build-a-system.md](prompts/build-a-system.md): describe the idea in
1–4 sentences, and the agent picks the skills it needs, plans it, builds it one
feature at a time, and proves it with measured numbers. Example: "SovereignFin-3M,
but for science" — the agent picks rag-quality, rag-patterns (with section-tree
retrieval for long papers), agent-harness-safety, evals-and-testing,
launch-security-checklist, token-economics-and-caching and ship-and-signal, then
builds it sprint by sprint.

## Which skill, when? (skill-selection map)

Start from the job, not the skill name. The master prompt in
[prompts/build-a-system.md](prompts/build-a-system.md) already picks skills
per system type; this map is the short version for when you are choosing by
hand.

**Entry points**

- Starting from an idea for a whole system: use the master prompt above.
- You already have a system and want to know if a change helped:
  `evals-and-testing`.
- You are about to launch: `launch-security-checklist`, then
  `vibecode-security` if the app was AI-built.
- You are about to build anything with an AI assistant: the "Before you
  build" section of `vibecode-security` first.
- You want to know if a number can be trusted: `evals-and-testing` for the
  method, `judge-calibration` before you trust any automated judge.
- You chose Graph RAG and must build, update or evaluate the graph:
  `graphrag-knowledge-graph` (choosing it is `rag-patterns`).
- Users or tenants of a RAG or search system may read different documents:
  `permission-aware-retrieval`, then `rag-quality` to measure recall inside
  the permitted set.
- You need typed records out of documents, emails or transcripts (invoices,
  contracts, forms): `structured-extraction`, after
  `document-ingestion-and-ocr` for PDFs and scans, with `evals-and-testing`
  to compare two runs.
- You are building or reviewing a dashboard people act on (product, ops or
  LLM metrics): `data-dashboards`, with `otel-genai-tracing` to emit the
  metrics and `token-economics-and-caching` for cost per task.
- Your product listens or speaks: `voice-interfaces` to choose the architecture,
  budget latency per stage, pick ASR on normalised per-slice WER and confirm
  critical values by read-back, then `evals-and-testing` to decide whether a
  change helped.

**Agent and harness skills: which one, when**

| Your situation | Use |
| --- | --- |
| Building a whole app from a short idea, and the builder must not grade its own work | `harness-prompt`, whole-app variant: planner, generator and evaluator, sprint contracts, a spend ceiling |
| One long task, too big for a single chat, that must end with a verified result | `harness-prompt`: plan, checks with evidence, a handoff file, a three-attempt cap; CLAUDE.md rules are proposed for your approval |
| Auditing a Claude Code (or similar) setup | `agent-harness-audit`, lens A: eight pillars, the three-file harness, prompt-as-code, hooks credited only on a recorded denial |
| Auditing a harness you build yourself | `agent-harness-audit`, lens B: seven subsystems scored minimal, adequate or maximal |
| The same harness runs under more than one model family | `agent-harness-audit`, "When the model changes": one profile per model family; never transplant a tuned harness unchanged |
| Improving a harness that repeats the same task and can be graded | `prompt-compilation-and-post-training`, rungs 0 and 1: write the scoring set first, let a small editor propose edits, keep only the winner; or `recursive-improvement-loop` when running a deterministic-patch, reversible-staging Propose–Probe–Compose loop with a per-domain experience library (grounded in Harness²) |
| Enforcing what an agent may do, in code | `agent-harness-safety` |
| A model changes live structured state | `deterministic-agent-harness` |
| Model calls, tools, human approvals or whole agents run as steps that must survive a crash, a retry or a long wait without doing anything twice | `agent-workflow-orchestration`: pick the pattern, make each step durable (keys, bounded retries with jitter, timeouts, sagas, human-wait timeouts, caps, a dead letter), choose an engine by need, check the spec with `workflow-check.py` |
| A harness built for an older model is slow or costly on a newer one | `unhobbling-agent-harnesses`: run the prompt and harness audits, cut one anti-pattern at a time, keep approvals and hard limits, prove each cut on paired runs |
| The model is called after every tool step only to pick an obvious next action | `executable-decision-graphs`: receipt-guarded graphs and certified callback substitution, judged on whole-task tokens |
| An agent signs in to an MCP server or API as itself, for no single user | `workload-authorization-grants`: WAG grants, the ten Managed Agents checks, Claude Tag tokens |

Two common confusions: `agent-harness-audit` audits and `agent-harness-safety`
enforces — the audit finds the missing hook; the safety skill is the deny
hook, the per-agent identity and the audit log that fix it. And
`harness-prompt` is for when you ask for a harness run; ordinary multi-step
coding needs no harness.

**Recommended sequences**

- Building an agent: `agent-frameworks` → `agent-workflow-orchestration`
  when the agent runs as steps of a longer workflow → `agent-harness-audit` →
  `harness-prompt` (one long task or a whole app) → `agent-harness-safety` →
  `agent-production` → `evals-and-testing` → `otel-genai-tracing` →
  `prompt-compilation-and-post-training` to keep improving it, and
  `unhobbling-agent-harnesses` each time the model changes.
- Shipping a RAG system: `document-ingestion-and-ocr` → `rag-patterns`
  (section-tree retrieval for long, structured documents) →
  `graphrag-knowledge-graph` when `rag-patterns` picks Graph RAG →
  `rag-quality` → `permission-aware-retrieval` when users may read different
  documents → `evals-and-testing` → `judge-calibration` before trusting an
  automated judge → `token-economics-and-caching` →
  `launch-security-checklist`.
  `memory-vs-rag-research` only when you are ready to fine-tune or train an
  encoder and a RAG baseline is already measured.
- Hardening an application: `vibecode-security` → `launch-security-checklist`
  → `agent-harness-safety` if agents act on live state → `real-world-testing`
  → `safe-deployment` → `incident-response`.

## Example: before and after

See [examples/launch-security-checklist-fastapi/](examples/launch-security-checklist-fastapi/) for a worked demonstration: a small mock FastAPI app with deliberate flaws, the eight things the `launch-security-checklist` skill flagged before launch, and the fixed version with each change mapped to the checklist item it satisfies. It is a demonstration, not a measured result — it shows what following a skill looks like, end to end.

## Executable checks

A skill that only tells you what good looks like cannot catch an agent that did not do it. These skills bundle scripts that turn their most important checks into programs. The checkers run on the standard library only, exit non-zero on a failure, and print one finding format: id, severity, file, line, message, evidence and remediation. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing). A passing run means only that the implemented checks passed — never proof of security, correctness, or a good system.

| Skill | Script |
| --- | --- |
| `vibecode-security` | `scripts/audit-vibecode.py` |
| `rag-quality` | `scripts/rag-eval.py`, `rag-quality/scripts/verify_claims.py` |
| `rag-patterns` | `scripts/rag-route-check.py` |
| `graphrag-knowledge-graph` | `scripts/graph-rag-check.py` |
| `permission-aware-retrieval` | `scripts/acl-retrieval-check.py` |
| `document-ingestion-and-ocr` | `scripts/doc-layout-check.py` |
| `structured-extraction` | `scripts/extraction-eval.py` |
| `memory-vs-rag-research` | `scripts/memory-eval.py` (a baseline runner with no pass/fail verdict) |
| `evals-and-testing` | `scripts/eval-check.py` |
| `judge-calibration` | `scripts/judge-eval.py` |
| `voice-interfaces` | `scripts/voice-eval.py` |
| `agent-harness-audit` | `scripts/harness-audit.py` |
| `agent-harness-safety` | `scripts/pre-tool-guard.py` (a PreToolUse hook; see below) |
| `agent-workflow-orchestration` | `scripts/workflow-check.py` |
| `harness-prompt` | `scripts/harness-prompt-lint.py`, `scripts/harness-orchestrate.py` |
| `recursive-improvement-loop` | `scripts/recursive-improvement-check.py` |
| `deterministic-agent-harness` | `scripts/patch-harness-check.py` |
| `mcp-code-mode` | `scripts/mcp-schema-check.py`, `scripts/codemode.mjs` |
| `terse-agent-chat` | `scripts/terse-chat-check.py` |
| `how-to-build-a-skill` | `scripts/skill-build-check.py` |
| `token-economics-and-caching` | `scripts/cost-check.py` |
| `air-gapped-deployment` | `scripts/airgap-check.py` |
| `data-pipelines` | `scripts/pipeline-check.py` |
| `data-dashboards` | `scripts/dashboard-check.py` |
| `database-design` | `scripts/db-check.py` |
| `safe-deployment` | `scripts/deploy-check.py` |
| `load-testing` | `scripts/loadtest-check.py` |
| `launch-security-checklist` | `scripts/launch-gate-check.py` |
| `real-world-testing` | `examples/real-world-testing/wcag-deslop-check.mjs` (needs Node and Playwright) |
| `ship-and-signal` | `examples/ship-and-signal/verify-template.py` (a template, not a checker) |

`pre-tool-guard.py` is a best-effort guard, not a sandbox. It checks each tool call's text against a denylist and blocks with exit 2. It covers Bash and PowerShell forms (`Remove-Item`/`rm`/`del` with a recurse switch, `Get-Content` on `.env`, `iwr`/`irm`), fails closed on bad input and on its own crashes, and blocks writes to itself and to the `.claude`/`.gemini` settings files (rule `guard-tamper`). Its query-injection check runs only on `mcp__*` tools in Claude Code, and on every tool it does not know by name in Gemini CLI. A command built at runtime, or a write through a program it does not list, still passes.

[scripts/README.md](scripts/README.md) maps every skill to its checks, with a maturity label (Beta or Experimental), what each check covers and what still needs a human. Skills with no script are listed there too.

**Tests.** The regression suite in [scripts/tests/](scripts/tests/) held 3387 tests when 0.28.1 was cut. It covers every script, the installer, and the structure of every skill folder: frontmatter present, `name` equal to the folder and to `skill.yaml`, the description equal to `skill.yaml`'s, and bundled paths written as `${CLAUDE_SKILL_DIR}/...`. Run it from the repo root:

```bash
python -m unittest discover -s scripts/tests     # python3 on macOS and Linux
```

CI runs the same suite on Linux and on Windows on every push and pull request. scripts/README.md gives the count per test file.

## Honest claims

These skills are checklists and playbooks, not guarantees. Figures taken from papers, blog posts and online notes are the source's claims, not results measured here — each skill attributes them, and [SOURCES.md](SOURCES.md) lists every source with its verification status, so check the source before quoting a figure. Measured results from the author's own projects appear only as worked examples in a skill's `references/worked-example.md`, labelled "example from one project": copy the method, not the numbers. Following a skill makes a system safer and better measured; it does not make it unbreakable.

## Credits

Ideas in these skills are grounded in the author's own projects (SovereignFin-3M, AegisMed-4M, folio-ocr, section-team) and in public advice from Bashiri Smith, Ryan Naghib, Matt Murphy, Mohamed Nabil, Shirin Jam, Jake Van Clief, NextWork, Hayden Smith, Aidan Murphy, and Walaa. [SOURCES.md](SOURCES.md) lists each source and the skills that draw on it.

## Contributing

Found a mistake, a missing check, or a better method? Open an issue or a pull request. Every claim in a skill should be checkable: say where the number or the rule came from, and what would prove it wrong. A skill folder needs a `SKILL.md` with `name` and `description` frontmatter and a `skill.yaml` with the same name and description; run the test suite before you send the change.

## Licence

MIT. See [LICENSE](LICENSE). The destructive-command list in `scripts/pre-tool-guard.py` is adapted from garrytan/gstack (MIT); its notice is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
