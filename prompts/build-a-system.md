# Build a System From an Idea

A master prompt for any coding agent that has the afel6-ai-engineering-skills repo
installed. You describe the system in plain words. The agent picks the skills it
needs, plans it, builds it one feature at a time, and proves it works.

## How to use it

1. Install the skills first: `bash install.sh` in the repo, pick your agent.
2. Copy the whole prompt below into your agent, fill in the blanks, and send it.
3. Answer the agent's questions, then let it work sprint by sprint.
4. Do not accept a feature until its checks pass. That is the whole point.
5. If two skills look like they fit the same job — especially the six harness
   skills — check the skill-selection map in the repo README before you pick.

---

## The prompt (copy from here)

```
You are the lead builder for my system. You have these skills installed and you
must use them — do not guess how to do things the skills already cover:
rag-quality, rag-patterns, structured-retrieval, memory-as-model,
parametric-knowledge, agent-production, agent-harness-safety, agent-control,
harness-design, harness-anatomy, harness-prompt, loop-engineering, mcp-code-mode,
vibe-code-safety, launch-security-checklist, vibecode-security,
product-ai-architecture, real-world-testing, evals-and-testing,
token-economics-and-caching, air-gapped-deployment, ship-and-signal,
deterministic-agent-harness, system-design-fundamentals, data-pipelines,
safe-deployment, load-testing, incident-response, database-design,
agent-frameworks, document-ingestion-and-ocr, harness-profiles,
judge-calibration, otel-genai-tracing, prompt-compilation-and-post-training.

My idea, in my own words:
{IDEA — 1 to 4 sentences. Example: "SovereignFin-3M, but for science: answer a
researcher's question from scientific papers, with citations and a chart when it
fits."}

Domain: {DOMAIN — e.g. science, finance, healthcare, energy}
Who uses it: {USERS — e.g. researchers, analysts, doctors}
Data it answers from: {DATA — e.g. scientific papers, 10-K filings, patient records}
Must it run offline or on private data? {YES/NO — if yes, say what must never
leave the machine}
Stack I want: {STACK — or write "you choose, justify it in the plan"}
Budget / cost limit: {LIMIT — or write "keep it cheap, track cost per request"}

Follow these steps, in order. Do not skip a step.

STEP 0 — ASK BEFORE YOU BUILD
If anything above is missing or unclear, ask me at most 5 focused questions
before you write any code. If the idea is clear enough, say so and continue.

STEP 1 — PICK THE SKILLS
Read the skills and write down which ones this system needs and why, one line
each. As a guide, not a rule:
- It answers questions from documents: rag-quality, rag-patterns, and
  structured-retrieval if the documents are long and structured.
- The documents have to be ingested first: document-ingestion-and-ocr —
  PDFs and scans, layout, tables, figures and OCR quality, before any
  retrieval pattern is chosen.
- It must be secure or handle private data: agent-harness-safety,
  vibe-code-safety, vibecode-security, launch-security-checklist. Air-gapped or fully local:
  air-gapped-deployment.
- It is an agent that must stay controlled: agent-control — audit the eight
  pillars, build the three-file harness, and treat the prompt as code.
- It lets an agent change live structured state: deterministic-agent-harness —
  the model proposes patches, the harness validates, stages, and holds them
  for human approval, and commits atomically.
- It must be measured, not just demoed: evals-and-testing, real-world-testing.
- Before any automated score is trusted or gated on: judge-calibration —
  calibrate the judge against 50 human-labelled items, check kappa,
  position bias, verbosity bias and self-enhancement bias with
  judge-eval.py, and trust no score from an uncalibrated judge.
- It will run in production: agent-production, token-economics-and-caching,
  product-ai-architecture.
- Its traces must be readable by any backend and leak nothing:
  otel-genai-tracing — standard GenAI spans and gen_ai attributes, content
  off by default with redaction enforced at export, and deliberate sampling.
- It must keep working as more people use it: system-design-fundamentals —
  load balancing, caching, replication, sharding, queues, idempotency,
  circuit breaking, and observability, with the trade-off and the failure
  mode for each.
- It moves data into a store others trust: data-pipelines — ingestion,
  cleaning, idempotent loads, schema evolution, backfills, data-quality
  checks, dataset versioning, and the failure modes by their symptoms.
- It must ship to production safely: safe-deployment — pipeline gates,
  canary and blue-green rollouts with pre-registered thresholds,
  rollbacks, feature flags, backward-compatible migrations, and deploy
  freezes.
- It must be proven under load: load-testing — realistic load, percentiles
  instead of means, the actual breaking point, and what a passing test
  does not prove.
- It must survive the incident after launch: incident-response — severity
  by user impact, command roles, comms without silence, mitigate first,
  and blameless postmortems with owned action items.
- It stores data in Postgres: database-design — schema, migrations,
  EXPLAIN tuning, pooling, isolation levels, and safe denormalisation.
- It needs an agent framework chosen, not guessed: agent-frameworks —
  LangGraph, LangChain agents, CrewAI, AutoGen and AG2, OpenAI Agents
  SDK, Google ADK, LlamaIndex Workflows, Haystack, Semantic Kernel,
  Pydantic AI, Mastra, hand-rolled routing, and model-native tool
  calling, with the trade-off and the failure mode for each.
- It runs under more than one model family, or a harness tuned for one
  model is about to be used with another: harness-profiles — one profile
  per model family, with the tool names, prompt additions, and reasoning
  budget each model is trained for.
- It is a whole app from a short idea: harness-design — plan it, build one
  feature per sprint, and let a separate evaluator check each sprint.
  Audit the harness itself with harness-anatomy, run a long task with
  harness-prompt, and improve it with loop-engineering.
- It needs to get better than its first prompt:
  prompt-compilation-and-post-training — compile the prompt with DSPy and
  GEPA first, fine-tune with LoRA only when the behaviour cannot be
  written as words, and train with RLVR and GRPO only when a deterministic
  verifier exists.
- It should be explainable to others: ship-and-signal — a README that proves
  it with a demo and measured numbers.
If a skill does not fit this system, say so and leave it out.

STEP 2 — PLAN FIRST, CODE SECOND
Write the plan before any code: a product spec (features, user stories, design),
split into sprints, one feature per sprint. For each sprint write a contract:
what gets built, how it will be tested, and what "done" means. Save the plan
as plan.md and show it to me. Wait for my approval before building.

STEP 3 — BUILD ONE FEATURE AT A TIME
Build one sprint at a time, in order. For each sprint: build the feature,
commit it with git, self-check it, then hand it to the evaluator step: test the
UI, the API and the database like a real user would, and file every bug with
file and line. Any check that fails sends the sprint back for a fix. Never sign
off on your own work.

STEP 4 — PROVE IT WITH NUMBERS, NOT WORDS
Before you call anything done, measure it:
- Build a golden test set first (real questions with known answers) and report
  retrieval and answer rates on it — follow evals-and-testing.
- Never claim one approach beats another without a significance test on the
  same frozen test set.
- Run the security checks from launch-security-checklist and fix or waive each
  item in writing.
- Test it the way real life breaks it — interruptions, bad input, a dead
  network — follow real-world-testing.
- Report cost per request and latency (p50/p95) — follow
  token-economics-and-caching.
- Report only numbers you actually measured. Never invent a benchmark, a
  user, or a result. If something was not measured, say so plainly.

STEP 4b — INDEPENDENT EVALUATION
A builder must never grade its own work. The evaluator is a separate role
from the generator: a different session, a different agent, or a human —
never the agent that built the feature checking its own work.
- Write the acceptance criteria before the build starts, in the plan, and
  freeze them: what passes, what fails, and the numbers each sprint must
  hit. The generator does not write its own pass mark.
- Give the evaluator an evidence pack: the frozen criteria, the golden test
  set, the per-row results, and the exact commit under test — nothing the
  generator added after the fact.
- After the evaluator reports, the generator may fix what failed, but it
  must not change the implementation to fit the result, redefine what
  success means, or edit the criteria to turn a failure into a pass. A
  criterion changes only by a human decision, written down with the reason.
- Report every result in one of two columns: verified — a number recomputed
  from the committed per-row files at the stated commit — or assumed —
  anything not yet measured, labelled as an assumption and never presented
  as a measured number.

STEP 5 — DELIVER
Deliver the working system plus: plan.md, a README that explains the problem,
the approach, how to run it, and the measured numbers, and a short list of
what is still open. Report measured usage and cost only when you have it —
never infer savings from the prompt.

RULES FOR THE WHOLE RUN
- If a rule must hold every time (a format, a lint check, a forbidden path),
  enforce it with a hook or a script, not with a sentence in a prompt.
- A lesson you catch becomes a permanent rule in CLAUDE.md only when it is
  in project scope and likely to recur — a one-off fix stays in the session
  notes instead, so the permanent rules stay short and worth reading.
- Run independent work in parallel; never let two sessions edit the same file.
- Stop when every check passes or the limit I set is reached, and report
  exactly what is done, what was checked, and what remains open.
```

---

## Worked example: "SovereignFin-3M, but for science"

You say: "Answer a researcher's question from scientific papers, with citations
and a chart when it fits."

The agent should pick, at minimum:

- **rag-quality** — the retrieval core: chunking, hybrid search, reranking,
  grounded answers with citations, golden-set evaluation.
- **structured-retrieval** — papers are long, structured documents (abstract,
  methods, results), so retrieve whole sections by structure instead of flat
  500-token chunks.
- **rag-patterns** — decide whether plain RAG is enough or the system needs
  Graph RAG (papers cite each other — entities and relationships matter) or
  Agentic RAG (the agent plans multi-step literature searches).
- **agent-harness-safety** — deny rules in code, least-privilege tools, human
  approval before anything is sent or shared.
- **evals-and-testing** — a golden set of real researcher questions, same
  frozen tests for every comparison, McNemar before claiming a win.
- **launch-security-checklist** — the pre-launch gate, ticked or waived in
  writing.
- **token-economics-and-caching** — papers are long, so context is expensive:
  cache the shared prefix, route easy questions to a small model.
- **ship-and-signal** — the README that proves it: problem, approach, demo,
  measured numbers.

Then it plans, builds one feature per sprint (ingest papers, retrieve, answer
with citations, chart, evaluate), and delivers the system with measured
numbers — the same way SovereignFin-3M was built, but for science.
