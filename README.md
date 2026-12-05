# afel6-ai-engineering-skills

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Markdown](https://img.shields.io/badge/Markdown-skills-blue.svg)](README.md)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-compatible-orange.svg)](install.sh)
[![Cursor](https://img.shields.io/badge/Cursor-compatible-blue.svg)](install.sh)
[![Muse](https://img.shields.io/badge/Muse-compatible-green.svg)](install.sh)

35 general, reusable skills for building AI systems that are measured, safe, and shippable. Each skill is a plain Markdown playbook: a coding agent reads it and follows it. No code to install, no vendor lock-in, no guarantees — just checklists and methods that have been used on real projects.

Made by **Raouf** ([afel6](https://github.com/afel6)), a computer and petroleum engineer who builds AI agents, RAG systems, full-stack apps, and engineering software.

## The skills

| Skill | What it does | Level |
| --- | --- | --- |
| `rag-quality` | Keep a retrieval-augmented generation system good over time: ingestion, retrieval, grounded generation, honest evaluation, regression gates, tenant safety and failure diagnosis. | Production Critical |
| `rag-patterns` | Choose the simplest RAG pattern that fixes a measured failure, from Semantic up to Agentic and Multimodal. | Intermediate |
| `structured-retrieval` | Retrieve whole sections from a document's own structure instead of flat vector chunks, and measure whether the change actually helps. | Advanced |
| `memory-as-model` | Encode new knowledge into a dedicated memory model while keeping the language model frozen, for cross-document questions, noisy retrieval and closed models. | Research |
| `parametric-knowledge` | Integrate a large knowledge graph into a language model with tight memory and latency budgets, and know when retrieval is still the right call. | Research |
| `air-gapped-deployment` | Run an AI system fully offline: trust boundary, hardware sizing by measurement, quantized models, local stack, verified transfers, privacy hygiene and maintenance. | Advanced |
| `agent-production` | Turn a demo agent into a production agent: scoped tools, explicit state, human approval gates, failure tracing, budgets and graceful handoff. | Production Critical |
| `token-economics-and-caching` | The math of production AI: cost per invocation, prompt caching, context window budgets, fallback routing, and tracking that proves a saving is real. | Intermediate |
| `agent-harness-safety` | Enforce agent safety in code with deny hooks, per-agent identities, human approval and an audit log, so a prompt rule is never the only defence. | Production Critical |
| `agent-control` | Control what an agent may and may not do: the 8-pillar harness audit, the three-file harness, prompt-as-code, and staying malleable as the frontier moves. | Advanced |
| `deterministic-agent-harness` | Let a model change live structured state safely: RFC 6902 patches with predicates and arithmetic, Zod validation with self-correction, reversible staging, human approval, immutable version history, live steps and telemetry, and the evals that prove it. | Production Critical |
| `mcp-code-mode` | Run MCP tools as code: turn tools into files, load them on demand, filter outputs in code, and keep private data out of the prompt. | Intermediate |
| `harness-design` | Build a whole app with three agents around one prompt: a planner, a generator, and an evaluator that fails anything under the bar. | Intermediate |
| `harness-anatomy` | Audit any coding agent harness against its seven subsystems, learn from a study of eleven production harnesses, and start from a small scaffold. | Advanced |
| `loop-engineering` | Improve a harness with a self-grading loop: write the scoring set first, let a small editor propose edits, score each one, and keep only the winner. | Research |
| `harness-prompt` | Run a multi-step task inside a harness of plan, context, tools, checks and rules, ending with a verified result and an updated CLAUDE.md. | Intermediate |
| `evals-and-testing` | Replace testing by feel with repeatable evaluation: golden test sets, retrieval and answer rates, same-test comparisons, significance testing and failure diagnosis. | Production Critical |
| `vibe-code-safety` | Keep secrets, network exposure, dependencies and access safe while vibe coding, in any project. | Foundation |
| `launch-security-checklist` | Run the pre-launch security gate before any launch, and block the launch until every item is ticked or waived in writing. | Production Critical |
| `vibecode-security` | Audit an AI-built app before shipping: the 20 ways in, the 20 pen-test attacks, the 10 lawsuit risks, the 8 senior-dev rules, auth, database checks and a one-line leak test. | Production Critical |
| `product-ai-architecture` | Build a company AI assistant as a layered product: identity, retrieval, tools, access control, injection defence, caching, routing and observability. | Advanced |
| `real-world-testing` | Test an app the way real life breaks it: interruptions, real phones, cheap generated interface and copy detection, with a pre-release run that must pass. | Intermediate |
| `ship-and-signal` | Ship one project that proves the work and gets you hired: target one industry, map the system first, deploy with isolation and monitoring, and signal it with proof. | Foundation |
| `system-design-fundamentals` | Build systems that survive thousands of users: load balancing, CDN, caching, rate limiting, horizontal scaling, indexing, replication, sharding, consistent hashing, eventual consistency, message queues, idempotency, microservices, circuit breaking, and observability, with the trade-off, the failure mode, and a worked check for each. | Intermediate |
| `data-pipelines` | Move data from a source into a store other people can trust: ingestion, cleaning, idempotent loads, schema evolution, backfills, data-quality checks, dataset versioning, pipeline failure modes and run observability. | Intermediate |
| `safe-deployment` | Ship a change to production without taking it down: pipeline gates, rolling, canary and blue-green rollouts with pre-registered thresholds, rollbacks, feature flags, backward-compatible migrations, deploy freezes, and the first five minutes when a deploy goes wrong. | Production Critical |
| `load-testing` | Generate realistic load, read percentiles instead of means, find the actual breaking point, and say what a passing test does not prove: pre-registered thresholds, open versus closed workload models, test types from smoke to breakpoint, the four golden signals, and production-like data and environments. | Intermediate |
| `incident-response` | Run a production incident calmly: declare severity by user impact, assign command roles, communicate without silence, mitigate first, keep a live timeline, and turn it into a blameless postmortem with owned action items. | Intermediate |
| `database-design` | Design Postgres schemas, migrations, queries, pools and transactions that survive production: normalisation, constraints, enums and JSONB, timestamptz, expand-and-contract migrations, EXPLAIN tuning, pool sizing, isolation levels and safe denormalisation, with a worked check for each. | Intermediate |
| `agent-frameworks` | Choose the agent framework that fits the job: LangGraph, LangChain agents, CrewAI, AutoGen and AG2, OpenAI Agents SDK, Google ADK, LlamaIndex Workflows, Haystack, Semantic Kernel, Pydantic AI, Mastra, hand-rolled routing, and model-native tool calling, with the trade-off, the failure mode, and a worked check for each. | Intermediate |
| `document-ingestion-and-ocr` | Ingest PDFs and scanned documents honestly: layout parsing failures, multi-column OCR corruption, bounding-box table extraction, figure-to-caption linking, and time to first token and barge-in metrics for voice and streaming agents. | Intermediate |
| `harness-profiles` | Per-model harness profiles: the tool names, prompting conventions, and reasoning-effort budgets each model family is trained for, with the Codex and Opus profiles from LangChain. | Advanced |
| `judge-calibration` | Build, calibrate and de-bias an automated judge — position bias, verbosity bias, self-enhancement bias, and Cohen's kappa agreement against human labels on a 50-item calibration split — before trusting any automated score. | Advanced |
| `otel-genai-tracing` | Instrument a GenAI system with the OpenTelemetry GenAI semantic conventions: standard span names and gen_ai attributes for model calls, retrieval, tools and agents, content off by default with redaction enforced at export, deliberate sampling, and the standard metrics. | Intermediate |
| `prompt-compilation-and-post-training` | Choose between hand-written harness tuning, DSPy and GEPA prompt compilation, LoRA fine-tuning, and RLVR with GRPO when deterministic verifiers exist — cheapest rung first, climbing only when the rung below has hit its ceiling. | Advanced |

Level is a maturity judgement: Foundation means start here, Intermediate and Advanced mean working knowledge you can apply today, Research means paper-based and experimental, and Production Critical means the skill gates a launch or a release.

## Start from an idea

Have an idea for a system and want the agent to build it? Use the master prompt
in [prompts/build-a-system.md](prompts/build-a-system.md): describe the idea in
1–4 sentences, and the agent picks the skills it needs, plans it, builds it one
feature at a time, and proves it with measured numbers. Example: "SovereignFin-3M,
but for science" — the agent picks rag-quality, structured-retrieval, rag-patterns,
agent-harness-safety, evals-and-testing, launch-security-checklist,
token-economics-and-caching and ship-and-signal, then builds it sprint by sprint.

## Which skill, when? (skill-selection map)

Start from the job, not the skill name. The master prompt in
[prompts/build-a-system.md](prompts/build-a-system.md) already picks skills
per system type — this map is the short version for when you are choosing by
hand.

**Entry points**

- Starting from an idea for a whole system: use the master prompt above.
- You already have a system and want to know if a change helped:
  `evals-and-testing`.
- You are about to launch: `launch-security-checklist`, then
  `vibecode-security` if the app was AI-built.
- You are about to build anything with an AI assistant:
  `vibe-code-safety` first.
- You want to know if a number can be trusted: `evals-and-testing` for the
  method, `judge-calibration` before you trust any automated judge.

**The six harness skills — which one, when**

| Your situation | Use |
| --- | --- |
| Building a whole app from a short idea, and the builder must not grade its own work | `harness-design` — planner, generator and evaluator around one prompt, sprint contracts, hard thresholds |
| One long task, too big for a single chat, that must end with a verified result and an updated CLAUDE.md | `harness-prompt` — plan, context, tools, checks and rules in seven layers |
| Auditing what a harness is made of | `harness-anatomy` — seven subsystems, minimal / adequate / maximal scoring, from a study of eleven production harnesses |
| Auditing what you control day to day in a harness | `agent-control` — eight pillars, the three-file harness, prompt-as-code; it crosswalks its eight pillars against the seven subsystems |
| The same harness runs under more than one model family | `harness-profiles` — one profile per model family; never transplant a tuned harness unchanged |
| Improving a harness that repeats the same task and can be graded | `loop-engineering` — write the three scoring sets first, let a small editor propose edits, keep only the winner |

Two common confusions: `agent-control` audits, `agent-harness-safety`
enforces — the audit finds the missing hook, the safety skill is the deny
hook, the per-agent identity and the audit log that fix it. And
`harness-design` builds a whole app while `harness-prompt` runs one long
task — if there is no app to build, you want the prompt, not the design.

**Recommended sequences**

- Building an agent: `agent-frameworks` → `agent-control` → `harness-design`
  (or `harness-prompt` for one long task) → `agent-harness-safety` →
  `agent-production` → `evals-and-testing` → `harness-profiles` if it runs
  under more than one model → `loop-engineering` to keep improving it.
- Shipping a RAG system: `document-ingestion-and-ocr` →
  `rag-patterns` → `rag-quality` → `structured-retrieval` for long,
  structured documents → `evals-and-testing` → `judge-calibration`
  before trusting an automated judge → `token-economics-and-caching` →
  `launch-security-checklist`.
- Hardening an application: `vibe-code-safety` → `vibecode-security` →
  `launch-security-checklist` → `agent-harness-safety` if agents act on
  live state → `real-world-testing` → `safe-deployment` →
  `incident-response`.

## How to use them with any coding agent

Skills are plain Markdown. Any coding agent can read them. Using Codex,
Cursor, Copilot, or Gemini CLI instead of Claude Code? See
[docs/agent-adaptation.md](docs/agent-adaptation.md) for the equivalent of
CLAUDE.md, the skills folder, and hooks in each agent.

**Quick install**

```bash
git clone https://github.com/afel6/afel6-ai-engineering-skills.git
cd afel6-ai-engineering-skills
bash install.sh
```

The script asks which agent you use (Claude Code, Muse, Cursor, or
Copilot / other) and which skills you want, then copies the chosen
skill folders to the right place. It never overwrites an existing
skill without asking first.

**Claude Code**

```bash
git clone https://github.com/afel6/afel6-ai-engineering-skills.git
cp -r afel6-ai-engineering-skills/rag-quality ~/.claude/skills/
```

Copy one skill or all of them. To use a skill in a single project only, copy it into that project's `.claude/skills/` folder instead.

**Muse**

Muse is Meta's personal AI agent. Copy a skill folder into `~/workspace/custom-skills/`. It appears in the skill list and can be loaded with `muse.skill_search`.

**Cursor, Copilot, or any other agent**

Copy the skill folder into the project, and point the agent at its `SKILL.md`. The instructions are written in plain second person and name no vendor, so they work wherever an agent can read a file.

**Use only what you need**

Each skill stands alone. Start with `vibe-code-safety` before you build anything with an AI assistant, add `rag-quality` or `rag-patterns` when you build retrieval, and run `vibecode-security` and `launch-security-checklist` before every launch.

## Example: before and after

See [examples/launch-security-checklist-fastapi/](examples/launch-security-checklist-fastapi/) for a worked demonstration: a small mock FastAPI app with deliberate flaws, the eight things the `launch-security-checklist` skill flagged before launch, and the fixed version with each change mapped to the checklist item it satisfies. It is a demonstration, not a measured result — it shows what following a skill looks like, end to end.

## Executable checks

A skill that only tells you what good looks like cannot catch an agent that did not do it. The scripts in [scripts/](scripts/) turn the most important checks into programs that fail the build. The eighteen checkers run on the standard library only, exit non-zero on any failure, support `--json`, and print the same finding format: id, severity, file, line, message, evidence and remediation. Fourteen of them also support `--strict` (the four that do not emit no warnings, so there is nothing to promote). `memory-eval.py` is a baseline runner, not a checker: it supports `--json` only and gives no pass/fail verdict. Two more executables live outside `scripts/`: the Playwright contrast and de-slop check in `examples/real-world-testing/` (needs Node and Playwright, not the standard library) and the generic verify template in `examples/ship-and-signal/`. A passing run means only that the implemented checks passed — never proof of security, correctness, or a good system. A regression suite for every script lives in [scripts/tests/](scripts/tests/).

- `scripts/audit-vibecode.py` — for `vibecode-security`. Input: a codebase directory. A pass establishes that 11 security checks found nothing: localStorage tokens, `NEXT_PUBLIC_` / `VITE_` secrets, raw SQL (parsed with Python's AST, so SQL built by concatenation across lines, f-strings, percent formatting and `.format()` is caught), `Math.random` tokens, JWT `alg: none`, views without `security_invoker`, shipped source maps, an exposed `.git`, hardcoded secrets (including secrets split across lines), and servers bound to `0.0.0.0` (warning). Still needs a human: the IDOR console test, prompt injection, price-from-browser, SSRF allowlists, rate limits, and any finding covered by an expiring waiver in `scripts/waivers.example.json` format.
- `scripts/rag-eval.py` — for `rag-quality`. Input: a JSONL evaluation file with query, retrieved, relevant, answer and cited per row. A pass establishes that Recall@5, Recall@10, MRR and Precision@5 were computed, every citation points at a document actually retrieved, and numeric claims in answers carry a citation. RAG-08 checks whether each citation supports its claim — a lexical claim-coverage proxy, plus an optional NLI hook whose verdicts stand only when a judge-eval.py calibration report vouches for the judge. Still needs a human: whether answers are true, whether a passage is truly relevant, and whether the golden set is a fair sample of real use.
- `scripts/eval-check.py` — for `evals-and-testing`. Input: a directory with `baseline.jsonl` and `candidate.jsonl` (plus an optional `golden.jsonl`). A pass establishes that both runs cover the same items, accuracy is computed per run, the McNemar test and confidence interval are reported, and a verdict of "improvement" is given only when the difference is significant — "not enough evidence" is never "no difference". EVAL-S6 checks the skill states the paired counts (b, c) and sample sizes behind its worked p values. Still needs a human: whether the golden set is fair and free of leakage, whether the per-row labels are right, and whether only one thing changed between the two runs.
- `scripts/harness-audit.py` — for `agent-control` and the safety pillars of `agent-harness-safety`. Input: a project directory, with an optional `harness-audit.json` marking a control not applicable with a reason. A pass establishes that the 8 pillars, the three harness files and the prompt-as-code rule are present, and that hooks are credited only when registered in settings with evidence they ran — a hook file that merely exists gets no credit. Still needs a human: whether CLAUDE.md, the rules and the skills are any good, whether a hook actually blocks, whether evals ran after a prompt change, and whether an N/A reason still holds.
- `scripts/airgap-check.py` — for `air-gapped-deployment`. Input: a codebase directory. A pass establishes that no outbound call to a hosted model or API host was found by its patterns on the default path, and no hardcoded key was found in code. AIR-05 parses Python files and requires each hosted call to sit inside an `if` whose condition names the opt-in flag. Still needs a human: the network-off test, egress logs, URLs built at runtime, dependencies phoning home, and traffic from subprocesses or sidecars.
- `scripts/cost-check.py` — for `token-economics-and-caching`. Input: a JSON cost log of invocations with token counts and stated costs, plus prices. A pass establishes that every stated cost recomputes correctly from its tokens and prices, and that a claimed saving is checked against the inputs that actually changed. COST-06 prices cache-write tokens at the write rate and fails a caching claim when the write surcharge exceeds the read saving. Still needs a human: the prices against the real bill, whether token counts were logged honestly, and whether a cheaper answer was also a worse one.
- `scripts/memory-eval.py` — for `memory-as-model`. Input: a JSONL fact set. A pass establishes nothing about a memory model — it runs a deterministic keyword-overlap retrieval baseline and reports three results — answer correctness, source coverage, and joint success — for single- and multi-document questions separately on a held-out split, each with its own denominator. A memory model has the same three results to beat on the same set with the same scoring, joint success being the bar, plus a source-coverage field to fill in the same shape. Still needs a human: the memory model itself, a real 100-question fact set, and whether the baseline is a fair bar.
- `scripts/pipeline-check.py` — for `data-pipelines`. Input: a JSON run manifest recording rows read and written, deduped and quarantined rows, schema version, and quality-check results. A pass establishes that the run scored at least one row and at least one quality check, that rows written match rows read minus deduped and quarantined rows within the declared tolerance, and that no failed check sits inside a run marked success. Still needs a human: whether the transform is right, whether a check's threshold was chosen before the run, and whether the data itself is correct — the checker reads the manifest, not the data.
- `scripts/deploy-check.py` — for `safe-deployment`. Input: a JSON release record for a deploy. A pass establishes that the record names a rollback plan with a mechanism and a target revision, pre-registered canary thresholds with the time they were registered before the deploy started, a migration-safety attestation, a flag inventory with owners and expiries, and a freeze exception with an approver when the deploy falls inside a freeze. Still needs a human: whether the thresholds are the right numbers, whether the rollback will actually work, and whether the migration is truly safe.
- `scripts/loadtest-check.py` — for `load-testing`. Input: a JSON load-test result file, flat or in k6 summary format, with the thresholds declared before the run. A pass establishes that at least one request was recorded, that p99 is present rather than only a mean, that the pre-registered thresholds are in the file, and that the error rate and p99 stayed within them. Still needs a human: whether the load was realistic, whether the environment was production-like, and whether the thresholds were the right ones.
- `scripts/db-check.py` — for `database-design`. Input: a directory of SQL migration files, or a single `.sql` file. A pass establishes that no destructive DROP COLUMN or DROP TABLE, no ALTER COLUMN TYPE change, and no ADD COLUMN NOT NULL without a default appears, and that indexes are built concurrently and foreign keys are added NOT VALID. Still needs a human: whether a DROP was genuinely preceded by a deprecation, whether the migration was tested against production-sized data, whether the rollback was tested, and whether the deploy order matches expand and contract.
- `scripts/rag-route-check.py` — for `rag-patterns`. Input: a JSON routing decision record. A pass establishes that the keyword baseline was measured, the candidate was compared on the same questions with cost and latency per query, the thresholds were pre-registered, and the measured gain clears them before the upgrade is adopted. Still needs a human: whether the question set is a fair sample of real use, and whether the latency and cost were measured on production-like hardware.
- `scripts/patch-harness-check.py` — for `deterministic-agent-harness`. Input: none by default — it runs the four required tests itself against the reference in `examples/deterministic-agent-harness/`, or a module of your own with `--path`. A pass establishes that sequential double-approval, barrier-synchronised parallel approval, mid-persistence kill roll-forward, and post-reservation double-restart all hold. Still needs a human: whether the real harness exposes the same crash hooks, since the crashes here are injected, not a real power cut.
- `scripts/harness-orchestrate.py` — for `harness-design`. Input: a JSON run record. A pass establishes that the planner, generator and evaluator outputs are named for every sprint, no sprint exceeded the 3-attempt cap, every blocked handoff carries objections, attempts, last failing evidence and a human decision, and the whole-run ceiling was checked before each sprint and attempt with the next call's maximum possible cost reserved. Still needs a human: whether the evaluator actually clicked through the running app, since this script checks the record, not the run.
- `scripts/harness-prompt-lint.py` — for `harness-prompt`. Input: a directory holding checks.md and progress.md. A pass establishes that checks.md is a four-column table with pass, fail and unresolved as the only verdicts, every pass row carries evidence, and progress.md holds the handoff sections with the next action present and no fenced block past the pre-registered 50-line limit. Still needs a human: whether the checks themselves are the right ones, since this linter checks format only.
- `scripts/mcp-schema-check.py` — for `mcp-code-mode`. Input: a project directory. A pass establishes that every file under `./servers/<server>/<tool>.ts` exports a tool definition whose name matches the file, with a non-empty description and an inputSchema of type object with a properties object. Still needs a human: whether the tool does what its description claims, and whether its schema is hash-pinned — this checker reads shape only, never executes the file.
- `scripts/launch-gate-check.py` — for `launch-security-checklist`. Input: a launch-gate.json record. A pass establishes that every required field is present, every item in the 24-item catalogue is ticked or waived with reason, risk, approver and an unexpired date, absent surfaces are marked inapplicable rather than passed or waived, the five-step two-tenant denial test is recorded, and the launch-night fields are filled. Still needs a human: whether the record is true — the script checks the record, not the product.
- `scripts/doc-layout-check.py` — for `document-ingestion-and-ocr`. Input: a JSON representation of a parsed document's layout. A pass establishes that no text blocks overlap, multi-column reading order holds, tables have no overlapping cells or ragged rows and no cell outside the table box, and every figure links to a caption. Still needs a human: whether the extractor itself is right — test it on a document you built yourself.
- `scripts/judge-eval.py` — for `judge-calibration`. Input: a JSONL file of human-labelled calibration items. A pass establishes that the judge agrees with humans at a Cohen's kappa above the pre-registered floor, with the position-bias flip rate, verbosity win rate and self-enhancement gap all inside their ceilings, on at least 50 items. Still needs a human: whether the human labels are right, and whether the judge prompt or model has changed since calibration — if either changed, recalibrate.
- `examples/real-world-testing/wcag-deslop-check.mjs` — for `real-world-testing`. Input: a page URL or file path. It loads the page in Playwright and checks every visible text element against the WCAG AA contrast thresholds (4.5:1 normal, 3:1 large, 3:1 non-text) and runs the automatable half of the 20 de-slop checks against the live DOM. Still needs a human: the three taste checks, which the script reports as manual and never passes by itself, and a screen-reader pass before claiming accessibility.
- `examples/ship-and-signal/verify-template.py` — for `ship-and-signal`. Input: a claims file and the data it checks against. It recomputes every claim from the data and fails on any mismatch or on a zero-claim file, so any user can adopt the 72-claim recomputation pattern. Still needs a human: whether the claims are the right ones — the template proves only what you wrote.

Skills with no script yet are listed in [scripts/README.md](scripts/README.md), with a maturity label per standard (Beta or Experimental) and a coverage statement for each.

## Honest claims

These skills are checklists and playbooks, not guarantees. The numbers inside them are measured results from real projects (for example the SovereignFin-3M retrieval evaluation), used as worked examples — copy the method, not the numbers. Figures taken from papers, blog posts and online notes are the source's claims, not results measured here — each skill attributes them to that source, so check the source before quoting them. Public advice from other creators is credited inside each skill where it is used. Following a skill makes a system safer and better measured; it does not make it unbreakable.

## Credits

Ideas in these skills are grounded in the author's own projects (SovereignFin-3M, AegisMed-4M, folio-ocr, section-team) and in public advice from Bashiri Smith, Ryan Naghib, Matt Murphy, Mohamed Nabil, Shirin Jam, Jake Van Clief, NextWork, Hayden Smith, Aidan Murphy, and Walaa. Each skill names its sources where they apply.

## Contributing

Found a mistake, a missing check, or a better method? Open an issue or a pull request. Every claim in a skill should be checkable: say where the number or the rule came from, and what would prove it wrong.

## Licence

MIT. See [LICENSE](LICENSE).
