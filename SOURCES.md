# Sources

Every source the skills cite, in one place. If you quote a figure from a
skill, check here first: the entry says whether the skill gives a link or an
identifier, and whether that identifier was verified.

Verification statuses mean:

- **verified** — the identifier is given in the skill exactly as written
  here, and it is well-formed (for example a well-formed arXiv ID or CVE ID).
  That confirms the reference exists in that form, not that every number
  taken from it was checked.
- **as cited in the skill — not independently verified** — the skill names
  the source but gives no link or identifier to check, or the claim comes
  from a video caption or on-screen card that was not independently checked.
- **no link given in the skill** — the skill names the source but gives no
  URL or identifier at all.

No URL in this file was invented. Where a skill gives no link, none is shown.

## Papers

- **MEMo: Memory as a Model** — Ryan Wei Heng Quek and colleagues, NUS,
  University of Tokyo, Liquid AI, MIT CSAIL, AI Singapore, A*STAR, SMART,
  arXiv:2605.15156. The source for the memory-model method, its claims,
  and the five-step reflection QA generation pipeline (fact extraction,
  consolidation, verification and rewriting, entity surfacing,
  cross-document synthesis; supervised fine-tuning with loss over answer
  tokens only). Cited in: `memory-as-model`. Status: **verified** —
  arXiv ID quoted in the skill, pipeline checked against the paper
  §4.1–4.2.
- **AtlasKV: Augmenting LLMs with Billion-Scale Knowledge Graphs in 20GB
  VRAM** — Haoyu Huang and colleagues, HKUST and Huawei Theory Lab. The
  source for the parametric-knowledge method and its scale and performance
  claims (1B triples in 20GB VRAM, as attributed in the skill).
  Cited in: `parametric-knowledge`. Status: **no link given in the skill**.
- **Harness Engineering: Anatomy, Architecture, and Evolution of Coding
  Agents** — Paul Barbaste, Tristan Darrigol, Germain Vu, Tom Wiltberger,
  Inclusive Brains and Wavestone AI Lab, July 2026, arXiv:2609.00006v1.
  The source for the seven subsystems and the study of eleven production
  coding harnesses. The 90-line minimum-viable-harness scaffold is
  Listing 3 in §16.10, reproduced verbatim in
  examples/harness-anatomy/minimum_viable_harness.py. Cited in:
  `harness-anatomy`. Status: **verified** — arXiv ID quoted in the skill;
  scaffold extracted from the PDF and verified to compile. Note: the PDF
  text layer splits some identifiers; they were rejoined to the required
  names, no logic changed.
- **Harness Engineering for Agentic AI Coding Tools** — Galster et al.,
  arXiv:2602.14690. The 2,853-repo study cited for the eight-pillar audit
  (context files the top mechanism at 90.6 percent, others under 20
  percent). Cited in: `agent-control`, as cited in the video.
  Status: **verified** — arXiv ID quoted in the skill.
- **STAIR** — Kumar, Pulivarthi, Kumar, Sen, Bhat and Joshi, IBM Research,
  arXiv:2609.03874. The source for the structured-retrieval figures
  (82.6 percent Recall@1 on SearchTome, 18 books across 6 domains;
  hallucination under 0.05 percent). Cited in: `structured-retrieval`.
  Status: **verified** — figures checked against the paper abstract; the
  paper's code and benchmark links point at an anonymous review-time
  address that no longer answers (410 Gone), so the numbers cannot be
  reproduced from released artifacts. Re-checked live 5 December 2026:
  the arXiv page exists (submitted 3 Sep 2026, v2 13 Oct 2026).
- **PageIndex** — a vectorless reasoning-based retrieval engine, described
  on its site, in its GitHub repo and in a Medium article by Vishal Mysore.
  The source for the structured-retrieval figures (98.7 percent on
  FinanceBench, as attributed in the skill). Cited in:
  `structured-retrieval`. Status: **verified as the vendor's own claim** —
  the 98.7 percent figure appears on the vendor's GitHub README, not as an
  independent measurement; an independent replication by
  agent-engineering.ch measured 87 percent on FinanceBench.
- **Loop-engineering paper** — a paper by a team of Chinese researchers,
  known to the repo only through reading notes from 2026. The source for
  the self-grading harness loop (small editor model, held-out scoring set,
  only the best edit survives). Cited in: `loop-engineering`.
  Status: **no link given in the skill** — no title or identifier is quoted.
- **Dynamo: Amazon's Highly Available Key-Value Store (DeCandia and
  colleagues, SOSP 2007) and Martin Kleppmann, Designing Data-Intensive
  Applications, chapters 5 and 11** — the source for the replication
  taxonomy (single-leader, multi-leader, leaderless), the consistent-hash
  ring with N equal to 3, R equal to 2, W equal to 2, and the
  effectively-once argument. Cited in: `system-design-fundamentals`.
  Status: **as cited in the skill — not independently verified** — both
  were consulted through MIT 6.824 lecture-note summaries, not read in the
  originals; read the paper and the book before quoting them.
- **Don't Do RAG: When Cache-Augmented Generation is All You Need for
  Knowledge Tasks** — Brian J. Chan, Chao-Ting Chen, Jui-Hung Cheng and
  Hen-Hsen Huang, arXiv:2412.15605. The source for Cache-Augmented
  Generation (preload the corpus, precompute the KV cache, answer with no
  retrieval step). Cited in: `rag-patterns`. Status: **verified** —
  arXiv ID quoted in the skill. Note: the grade's attribution of CAG to
  the ICLR 2026 AtlasKV review did not verify (OpenReview blocked) and is
  not cited.
- **GEPA: Reflective Prompt Evolution Can Outperform Reinforcement
  Learning** — Agrawal, Tan, Soylu, Ziems, Khare, Opsahl-Ong, Singhvi,
  Shandilya, Ryan, Jiang, Potts, Sen, Dimakis, Stoica, Klein, Zaharia,
  Khattab, arXiv:2507.19457. Source for dspy.GEPA as a reflective
  optimizer (Genetic-Pareto) evolving textual components from scalar
  scores and text feedback; beats GRPO by 6 percent on average and up to
  20 percent with up to 35 times fewer rollouts; beats MIPROv2 by over
  10 percent including 12 percent better accuracy on AIME-2025. Cited in:
  `loop-engineering`, `prompt-compilation-and-post-training`. Status:
  **verified** — arXiv ID as quoted in the skills.
- **LoRA: Low-Rank Adaptation of Large Language Models** — Hu, Shen,
  Wallis, Allen-Zhu, Li, Wang, Wang, Chen, arXiv:2106.09685. Source for
  LoRA freezing pretrained weights and training low-rank adapters,
  10,000 times fewer trainable parameters and 3 times less GPU memory
  than full fine-tuning of GPT-3 175B, no additional inference latency.
  Cited in: `prompt-compilation-and-post-training`. Status: **verified** —
  arXiv ID as quoted in the skill.
- **DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open
  Language Models** — Shao, Wang, Zhu, Xu, Song, Bi, Zhang, Zhang, Li,
  Wu, Guo, DeepSeek-AI, arXiv:2402.03300. Source for GRPO (Group Relative
  Policy Optimization): samples a group of outputs per prompt, uses the
  within-group reward rank as its advantage, drops the critic model.
  Cited in: `prompt-compilation-and-post-training`. Status: **verified** —
  arXiv ID as quoted in the skill.
- **Landis, J. R., and Koch, G. G., "The Measurement of Observer Agreement
  for Categorical Data", Biometrics 33(1), 1977, 159–174** — source for
  the kappa bands (below 0 poor, 0.00–0.20 slight, 0.21–0.40 fair,
  0.41–0.60 moderate, 0.61–0.80 substantial, 0.81–1.00 almost perfect),
  described by the authors as arbitrary. Cited in: `judge-calibration`.
  Status: **verified** — citation as quoted in the skill.

## Creator videos, posts and notes

- **Aidan Murphy (murphmaxxing)** — videos: the 20 ways into a vibecoded
  app; the 20 pen-test attacks that hit real companies; the 10 ways an app
  gets sued; vibecoder vs senior dev ep. 1 (security, the 8 senior-dev
  rules); the AI-slop video (20 de-slop checks, built on "unslop"); the
  harness videos (8 pillars, three-file harness). Cited in:
  `vibecode-security`, `agent-control`, `real-world-testing`.
  Status: **as cited in the skill — not independently verified** — the
  videos list the holes; their fixes are gated behind the creator's guides
  and were not obtained, so each fix in the skill is the standard
  mitigation, not the creator's fix. Lawsuit cases and amounts are as shown
  on the video's cards, not independently verified.
- **Walaa (code aether)** — videos: AI-built login systems (auth token in
  localStorage); five database commands; the one-line IDOR leak test.
  Cited in: `vibecode-security`. Status: **as cited in the skill — not
  independently verified**.
- **Mohamed Nabil (mnabilai66)** — videos and writing on AI products: the 8
  layers of a company AI assistant (parcelco / Nova example) and the
  Friday-edit lesson (a struck-through word in the system prompt undoes a
  rule while all checks stay green). Cited in: `product-ai-architecture`,
  `agent-control`. Status: **as cited in the skill — not independently
  verified**.
- **Ryan Naghib** — the 18 pre-launch security settings; the secrets rules;
  the vibe-coding video (Closetloop shopping app, vintage denim chore
  jacket, 64 dollars). Cited in: `launch-security-checklist`,
  `vibe-code-safety`, `real-world-testing`. Status: **as cited in the
  skill — not independently verified**.
- **Matt Murphy (mattmurphyai)** — network exposure and patch-gap rules;
  agent enforcement rules (deny hooks, identities, approval, audit log).
  Cited in: `vibe-code-safety`, `agent-harness-safety`. Status: **as
  cited in the skill — not independently verified**.
- **Shirin Jam** — "All the RAG in 45 seconds", the seven RAG patterns.
  Cited in: `rag-patterns`. Status: **as cited in the skill — not
  independently verified**.
- **Damir Sokolovsky (@heydamir on X)** — "unslop", the basis of the
  20 de-slop checks. Cited in: `real-world-testing`, via Aidan Murphy's
  video. Status: **as cited in the skill — not independently verified**.
- **Valentin, November 2026 notes on X** — the three-agent harness (planner,
  generator, evaluator), describing work by Anthropic's Labs team; solo one
  sentence prompt gave a broken game in 20 minutes for $9, the harness ran
  6 hours for $200 and the game was playable. Cited in: `harness-design`.
  Status: **as cited in the skill — not independently verified**.
- **Anthropic engineering post on MCP tools run as code** — the worked
  example where context shrank from 150,000 to 2,000 tokens (98.7 percent
  less, as reported in the note). Cited in: `mcp-code-mode`.
  Status: **no link given in the skill**.
- **Research Note — "Cherny-inspired harness prompt — Opus 5.5"** — a
  research note the author saved, adapted from Claude Code habits Boris
  Cherny has shared publicly. Not written or endorsed by Boris Cherny.
  Cited in: `harness-prompt`. Status: **no link given in the skill**.
- **Google Artemis** — open-source tool for driving a real Android phone,
  cited as the style to follow for real-device testing. Cited in:
  `real-world-testing`. Status: **as cited in the skill — not
  independently verified**.
- **Abdulrahman Gaoba, Facebook reel on 15 system-design concepts** — the
  list of fifteen concepts (load balancing, CDN, caching, rate limiting,
  horizontal scaling, indexing, replication, sharding, consistent
  hashing, eventual consistency, message queues, idempotency,
  microservices, circuit breaker, observability) that the skill is built
  around. The depth in the skill, the trade-offs, failure modes, and
  numbers, comes from the primary sources below, not from the reel, which
  names each concept in one sentence. Cited in:
  `system-design-fundamentals`. Status: **as cited in the skill — not
  independently verified**.

## Framework, standards and vendor documentation

- **OWASP Top 10 for LLM Applications (2025)** — prompt injection listed
  as LLM01; OWASP unvalidated redirects. Cited in: `vibecode-security`
  (fixes are the standard mitigations from OWASP and the framework docs).
  Status: **no link given in the skill**.
- **PortSwigger Web Security Academy** — request smuggling (CL.TE) and path
  traversal research, as cited on the video's cards. Cited in:
  `vibecode-security`. Status: **no link given in the skill**.
- **Apache CVE-2021-41773** — path traversal in Apache HTTP Server, cited
  as critical on the video's on-screen card. Cited in:
  `vibecode-security`. Status: **verified** — CVE ID quoted in the skill.
- **Veracode** — the claim, as stated in a video caption, that AI-written
  code had security flaws in 45 percent of Veracode's tests. Cited in:
  `vibecode-security`. Status: **as cited in the skill — not
  independently verified**.
- **Prisma documentation** — `$queryRaw` tagged-template parameterisation,
  `$queryRawUnsafe`, `Prisma.raw`, `Prisma.sql`. Cited in:
  `vibecode-security` (and checked by the audit script). Status: **no link
  given in the skill**.
- **Vite documentation** — keys in frontend code and frontend env vars are
  public. Cited in: `vibecode-security`. Status: **no link given in the
  skill**.
- **Supabase, Clerk, Sentry documentation** — Supabase Auth / Clerk as
  proven auth providers; Sentry for error and failed-login alerting; RLS
  policies. Cited in: `vibecode-security`. Status: **no link given in the
  skill**.
- **Claude Code documentation** — default permission prompts on, bypass
  mode only inside a container or virtual machine. Cited in:
  `vibecode-security`, as cited in the video. Status: **no link given in
  the skill**.
- **GitLab 2017 backup incident** — five backup methods, none of them
  worked. Cited in: `vibecode-security`, as cited in the video.
  Status: **as cited in the skill — not independently verified**.
- **Google Cloud, October 2023** — HTTP/2 Rapid Reset stopped at 398
  million requests per second. Cited in: `vibecode-security`, as shown in
  the video. Status: **as cited in the skill — not independently verified**.
- **arXiv 2026 study on hallucinated package names** — about 6 percent of
  AI-invented package names (6.1 percent as shown on screen). Cited in:
  `vibecode-security`, as cited in the video. Status: **as cited in the
  skill — not independently verified** — no arXiv ID is quoted.
- **Google SRE Book and Workbook (sre.google)** — chapters Handling
  Overload, Addressing Cascading Failures, Managing Critical State,
  Monitoring Distributed Systems, Managing Incidents, Postmortem
  Culture, and Service-Level Objectives, plus the Workbook chapters
  Alerting on SLOs and Implementing SLOs. The source for the
  load-balancing capacity and queue examples, the cascading-failure
  and retry-budget math, the CAP and critical-state warnings, the four
  golden signals, and the SLI, SLO, error-budget, and burn-rate numbers,
  and for the incident lifecycle, command roles and explicit handoff,
  the blameless postmortem triggers and review criteria, and the Wheel
  of Misfortune practice. Cited in: `system-design-fundamentals`,
  `incident-response`. Status: **no link given in the skill**.
- **AWS documentation** — Network Load Balancer health checks and
  Application Load Balancer limits; CloudFront expiration and managed
  cache policies; SQS visibility timeout and quotas; RDS Multi-AZ DB
  clusters and failover. The source for the health-check defaults,
  fail-open behaviour, TTL ranges, visibility-timeout and in-flight
  limits, and failover times. Cited in:
  `system-design-fundamentals`. Status: **no link given in the skill** —
  the SQS retention, message-size, and FIFO-throughput figures were
  cross-checked against AWS docs through search results, not read in the
  full quotas text.
- **Google Cloud CDN caching docs and Cloudflare edge and browser cache
  TTL docs** — the source for the CDN TTL defaults and limits. Cited in:
  `system-design-fundamentals`. Status: **no link given in the skill**.
- **Stripe documentation and engineering blog** — the rate-limiters post,
  the rate-limits docs, the idempotency post, and the idempotent-requests
  API reference. The source for the token-bucket and fail-open rules, the
  per-endpoint limits, and the idempotency-key retention and replay
  behaviour. Cited in: `system-design-fundamentals`. Status: **no link
  given in the skill**.
- **PostgreSQL documentation** — indexes introduction and types,
  building indexes concurrently, transaction isolation, using EXPLAIN,
  row-level security, data types and date and time types, runtime
  configuration defaults, and the ALTER TABLE lock table. The source
  for the B-tree, Hash, GIN, and BRIN operator coverage, the
  write-blocking build warning, the isolation anomaly table, the
  planner cost defaults, the timestamptz rules, the pool and timeout
  defaults, and the concurrent-build and enum restrictions. Cited in:
  `system-design-fundamentals`, `database-design`. Status: **no link
  given in the skill**.
- **Kubernetes HorizontalPodAutoscaler and Deployment docs** — the
  source for the control-loop interval, the replica formula, the
  tolerance, and the downscale stabilisation and readiness windows,
  and for the RollingUpdate defaults (maxSurge and maxUnavailable
  25%), revisionHistoryLimit 10, progressDeadlineSeconds 600 seconds,
  and rollback as a new revision. Cited in:
  `system-design-fundamentals`, `safe-deployment`. Status: **no link
  given in the skill**.
- **Discord engineering blog** — How Discord Stores Trillions of Messages
  and How Discord Scaled Elixir to 5,000,000 Concurrent Users. The source
  for the partition-key and hot-partition numbers, the node migrations,
  and the fan-out bottleneck. Cited in:
  `system-design-fundamentals`. Status: **no link given in the skill**.
- **PlanetScale blog, Hot Shards, Hotter Tenants** — the source for the
  Slack workspace-to-channel re-shard, the whale-tenant isolation order,
  and the vertical-scaling ladder. Cited in:
  `system-design-fundamentals`. Status: **no link given in the skill**.
- **Azure Cosmos DB consistency levels and Microsoft Learn circuit
  breaker and bulkhead patterns** — the source for the five consistency
  levels and their request-unit costs, the three breaker states, the
  half-open flood warning, and the per-shard breaker advice. Cited in:
  `system-design-fundamentals`. Status: **no link given in the skill**.
- **Martin Fowler and James Lewis, Microservices (2014)** — the source
  for the microservices characteristics and the remote-call costs. Cited
  in: `system-design-fundamentals`. Status: **no link given in the skill**.
- **Prime Video engineering post on scaling the audio-video monitoring
  service** — the source for the 5 percent scaling limit and the over
  90 percent cost cut after consolidating into a single process. Cited
  in: `system-design-fundamentals`. Status: **as cited in the skill —
  not independently verified** — the original post has since been removed
  from the Prime Video site and the text was verified through
  search-result copies.
- **OpenTelemetry observability primer** — the source for the three
  pillars, logs, metrics, and traces, and the observability definition.
  Cited in: `system-design-fundamentals`. Status: **no link given in the
  skill**.
- **dbt documentation (docs.getdbt.com)** — incremental models and the
  merge strategy with `unique_key`, `on_schema_change` values, the four
  generic data tests (`unique`, `not_null`, `accepted_values`,
  `relationships`), enforced model contracts, and model versions. The
  source for the idempotent-load and schema-evolution rules. Cited in:
  `data-pipelines`. Status: **no link given in the skill**.
- **Airflow defaults and backfill behaviour, as restated in the
  Astronomer rerunning guide** — task retries default 0, `retry_delay`
  300 seconds, `max_task_retry_delay` 86,400 seconds, catchup defaults
  true, the `airflow dags backfill` CLI, and a retry repeating the whole
  task instance. Cited in: `data-pipelines`. Status: **as cited in the
  skill — not independently verified** — via the Astronomer guide, not
  the Airflow configuration reference read in full.
- **Great Expectations documentation (docs.greatexpectations.io)** —
  Checkpoints as the primary means of validating data in production,
  with Actions after validation. Cited in: `data-pipelines`. Status:
  **no link given in the skill**.
- **Delta Lake time travel, as summarised in Delta Lake tutorials, and
  DVC** — `VERSION AS OF`, `TIMESTAMP AS OF`, `DESCRIBE HISTORY`,
  `RESTORE`, and retention under VACUUM; DVC versions files through Git
  content hashes. Cited in: `data-pipelines`. Status: **as cited in
  the skill — not independently verified** — via tutorials summarising
  the docs, not the Delta Lake docs read in full.
- **Martin Fowler, Blue Green Deployment, and Parallel Change** — the
  source for separating schema changes from application upgrades and
  for the expand-and-contract phases. Cited in: `safe-deployment`,
  `database-design`, `data-pipelines`. Status: **as cited in the
  skill — not independently verified** — the Parallel Change phases are
  cited via secondary summaries, not the original page.
- **GitHub Actions environments documentation** — deployment protection
  rules: at most 6 rules per environment, at most 6 required reviewers
  of whom one approval suffices, wait timer 1 to 43,200 minutes, and
  prevent self-review. Cited in: `safe-deployment`. Status: **no link
  given in the skill**.
- **Argo Rollouts guides** — canary steps (`setWeight`, `pause`,
  `analysis`), failed analysis aborting to the stable version, and the
  pod-ratio approximation without a traffic router. Cited in:
  `safe-deployment`. Status: **as cited in the skill — not
  independently verified** — community guides, not the official docs.
- **LaunchDarkly documentation** — temporary versus permanent flags,
  the stale definition, the 7-day launched rule, and the 30-day
  minimum before code-removal recommendation. Cited in:
  `safe-deployment`. Status: **no link given in the skill**.
- **Flyway (Redgate) blue-green guide** — versioned migrations applied
  exactly once with checksums in the schema history table, and the
  expand step for a shared database. Cited in: `safe-deployment`.
  Status: **as cited in the skill — not independently verified** — via
  a secondary source that checked the Flyway docs, not read in the
  Flyway docs themselves.
- **PagerDuty severity classification page and incident response
  practice** — the SEV-1 to SEV-5 definitions, the higher-level-when-
  unsure rule, severity versus priority, and the "up to 40%" resolution-
  time claim, which is PagerDuty's own claim. The first-notice (5
  minutes), 20-minute update cadence, and postmortem review timing (3
  calendar days SEV-1, 5 business days SEV-2) come from secondary
  summaries of PagerDuty's docs. Cited in: `incident-response`.
  Status: mixed — the severity page read directly; the cadence and
  review-timing figures are second-hand, flagged in the skill.
- **Atlassian incident handbook** — postmortems for severity 1 and 2
  incidents, optional otherwise, and the SEV-1/SEV-2 major-incident
  line. Cited in: `incident-response`. Status: **as cited in the
  skill — not independently verified** — returned in search results
  from Atlassian's own site, not read in full.
- **GitHub October 2018 post-incident report, Cloudflare July 2019
  outage report, and Cloudflare November 2025 outage report** — the
  43-second split and 24h 11m degradation, the backtracking regex and
  30+ minutes of 502s, and the duplicate-rows config file doubling to
  about 3 hours of disruption. Cited in: `incident-response`. Status:
  **as cited in the skill — not independently verified** — the original
  blog pages would not load during research; all details come from
  secondary summaries, flagged in the skill.
- **Grafana k6 documentation** — test types and durations, open versus
  closed workload models, the `dropped_iterations` metric, and the
  threshold example `http_req_failed: ['rate<0.01']` with
  `http_req_duration: ['p(99)<1000']`. Cited in: `load-testing`.
  Status: **no link given in the skill**.
- **Locust documentation** — `wait_time` with `between`,
  `constant_throughput`, `constant_pacing`, and the warnings that wait
  time applies after task execution and to tasks, not requests. Cited
  in: `load-testing`. Status: **no link given in the skill**.
- **Apache JMeter manual** — Thread Group controls, ramp-up arithmetic,
  and the starting rule of ramp-up equal to thread count. Cited in:
  `load-testing`. Status: **no link given in the skill** — the component
  reference was cross-checked through search results.
- **Artillery blog, load testing in production part II** — traffic
  replay, synthetic traffic, and dark traffic, and the idempotence and
  commutativity conditions for replay. Cited in: `load-testing`.
  Status: **as cited in the skill — not independently verified** —
  cross-checked via search results, not read in full.
- **Amazon Prime Day 2018, CNBC's report on internal Amazon
  documents** — the site failing within minutes of opening, the
  scaled-down backup homepage, international traffic cut off, and the
  Sable breakdown spreading to Prime, authentication and video. The
  72 to 99 million dollar cost is an outside analyst estimate Amazon
  never confirmed. Cited in: `load-testing`. Status: **as cited in
  the skill — not independently verified** — via secondary summaries,
  not Amazon's own account.
- **HikariCP wiki, About Pool Sizing** — the pool-size formula
  (connections = core count × 2 + effective spindle count), the
  4-core + 1 disk = 9 worked example, and its own caveat that there
  has been no analysis of how the formula holds on SSDs. Cited in:
  `database-design`. Status: **no link given in the skill**.
- **PgBouncer documentation** — the three pool modes (session,
  transaction, statement) and what transaction mode breaks. The
  prepared-statement version detail (support in 1.21, default in
  1.24, max_prepared_statements 200) comes from a 2026 guide
  summarising the release notes. Cited in: `database-design`. Status:
  mixed — the docs read; the version detail not read in the release
  notes in full, flagged in the skill.
- **pganalyze engineering blog** — the expand-and-contract pattern and
  zero-downtime migration practice. Cited in: `database-design`.
  Status: **no link given in the skill**.
- **PostgreSQL 11 release notes** — adding a column with a
  non-volatile default without a table rewrite. Cited in:
  `database-design`. Status: **no link given in the skill**.
- **PostgreSQL wiki, Don't Do This** — the advice against timestamp
  without time zone, alongside char(n) and money. Cited in:
  `database-design`. Status: **no link given in the skill**.
- **Use The Index, Luke** — the index and query-tuning background
  behind the EXPLAIN section. Cited in: `database-design`. Status:
  **no link given in the skill** — the planner costs and defaults
  cited in the skill come from the PostgreSQL docs, not the book.
- **LangChain documentation, LangGraph overview, LangChain overview,
  and the LangGraph repository README** — LangGraph as a low-level
  orchestration runtime for long-running, stateful agents, LangChain
  agents as a minimal harness built on LangGraph, and the docs' own
  guidance to use LangChain agents for a quick agent loop and LangGraph
  for explicit control over state and flow. Cited in:
  `agent-frameworks`. Status: **no link given in the skill** — the
  failure modes in the skill are reasoned from the documented
  architecture, not quoted from the docs, and the docs state no
  latency, cost or benchmark numbers for either framework.
- **CrewAI documentation, version 1.15.32** — Flows as the structured
  event-driven backbone and Crews as role-playing agent teams, when to
  choose each, and the complexity-precision guidance. Cited in:
  `agent-frameworks`. Status: **no link given in the skill** — the
  failure modes in the skill are reasoned from the documented design,
  and the docs state no latency, cost, accuracy or benchmark figures.
- **Microsoft AutoGen repository README, archived** — AutoGen is no
  longer actively maintained by Microsoft, with no bug fixes, security
  fixes, new features or support, and Microsoft advises against
  production use, directing new users to Microsoft Agent Framework 1.0.
  Cited in: `agent-frameworks`. Status: **no link given in the
  skill**.
- **AG2 repository README, version 1.0** — AG2 as a separate community
  fork from AutoGen, the Network and Hub design with a write-ahead log
  and audit trail, the Classic split, and the compaction warning to
  subscribe to both the completed and the failed compaction events.
  Cited in: `agent-frameworks`. Status: **no link given in the
  skill**.
- **OpenAI Agents SDK documentation** — the SDK as a lightweight
  Python-first toolkit, the guardrail parallel-run behaviour, the
  max-turns and unknown-tool-name errors, and the 60-minute websocket
  limit. Cited in: `agent-frameworks`. Status: **no link given in the
  skill** — the docs state no latency, cost or benchmark numbers.
- **Google ADK documentation** — the Agent Development Kit for
  building, debugging and deploying agents at enterprise scale, the
  in-memory session loss on restart, and the deprecation of the
  sequential, parallel and loop workflow agents in favour of graph
  workflows. Cited in: `agent-frameworks`. Status: **no link given in
  the skill** — the docs state no latency, cost or benchmark numbers.
- **LlamaIndex Workflows documentation** — event-driven orchestration
  with typed steps, the ephemeral-by-default behaviour, at-least-once
  resume, snapshot failure on unencodable values, and the 45-second
  default timeout. Cited in: `agent-frameworks`. Status: **no link
  given in the skill** — the docs state no latency, cost or benchmark
  numbers.
- **Haystack documentation by deepset** — explicit modular pipelines
  with typed sockets, the Pipeline versus Agent choice, the 100-step
  default agent cap, tool failures swallowed by default, and sync
  components completing their side effects after cancellation. Cited
  in: `agent-frameworks`. Status: **no link given in the skill** — the
  docs state no latency, cost or benchmark numbers.
- **Semantic Kernel documentation and the Microsoft Agent Framework
  blog post, 8 October 2025** — Semantic Kernel as a lightweight kit
  for C#, Python and Java enterprise codebases, and Agent Framework as
  its successor, with most new features going there and Semantic Kernel
  version 1.x receiving critical and security fixes. Cited in:
  `agent-frameworks`. Status: **no link given in the skill** — the
  failure modes in the skill are reasoned from the documented design,
  and the docs state no latency, cost or benchmark numbers.
- **Pydantic AI documentation, including the Retries page** — the typed
  Python agent loop, the seven retry layers and their multiplication,
  the docs' own worked example of 18 wire requests for one logical
  call, the request-limit blind spot, and unbounded durable retry on
  Temporal by default. Cited in: `agent-frameworks`. Status: **no link
  given in the skill** — the docs state no latency benchmark or pricing
  numbers.
- **Mastra documentation** — the open-source TypeScript framework for
  agents, workflows, memory and observability, model routing to more
  than 90 providers, and the default in-memory store losing data on
  restart. Cited in: `agent-frameworks`. Status: **no link given in the
  skill** — the docs state no latency, cost or benchmark numbers.
- **Google Research blog, Introducing MedGemma 2, 3 December 2026,
  and the Google blog post of the same date** — MedGemma 2 as an open
  model for health AI developers built on Gemma 4, native tool calling
  with SQL and FHIR queries, code generation for clinical scores and
  cited sources, the benchmark gains relative to Gemma 4 from Google's
  own tests, the deployment sizes, and the disclaimer that the outputs
  are not intended to inform clinical decisions directly. Cited in:
  `agent-frameworks`. Status: **no link given in the skill** — no
  accuracy scores are published for the 4-bit phone build, and the
  published gains are for the 16-bit models.
- **LangChain, "Improving Deep Agents with harness engineering",
  February 2026** — https://www.langchain.com/blog/improving-deep-agents-with-harness-engineering
  — source for the harness upgrade from 52.8 percent to 66.5 percent on
  Terminal-Bench 2.0 with GPT-5.2-Codex, the reasoning sandwich (maximum
  effort for planning and verification, lower in the middle; 53.9 percent
  at maximum throughout), and the fifth takeaway to tailor harnesses to
  models (Claude Opus 4.6 at 59.6 percent on a Codex-tuned harness
  because the improvement loop had not been run for Claude). Cited in:
  `agent-control`, `harness-profiles`. Status: **verified** — read in the
  primary source, December 2026. Replaces the earlier entry that cited
  this post second-hand through a video.
- **LangChain, "Tuning Deep Agents to Work Well with Different Models",
  April 2026** — https://www.langchain.com/blog/tuning-deep-agents-different-models
  — source for harness profiles: a declarative override layer (system
  prompt prefix and suffix, tool inclusion and naming, middleware,
  subagent configuration, skills), defaults for OpenAI, Anthropic and
  Google; the Codex profile (apply_patch replacing edit_file, execute
  aliased shell_command, parallel-batch prompt), the Opus profile
  (tool_result_reflection plus tool_usage prompt blocks); the tau2-bench
  subset (GPT 5.3 Codex 33 percent to 53 percent, Claude Opus 4.7 43
  percent to 53 percent, a 10 to 20 point jump over the default harness).
  Cited in: `agent-control`, `harness-profiles`. Status: **verified** —
  read in the primary source, December 2026. Note: the post ships a
  Google profile but does not publish what changed; no Google deltas are
  recorded.
- **OpenTelemetry GenAI semantic conventions v0.1.0 (open-telemetry/semantic-conventions-genai repository, release v0.1.0, 21 November 2026)** — the client inference, retrieval, tool execution, agent and metrics documents: span names (gen_ai.client.inference, gen_ai.retrieval, gen_ai.execute_tool, invoke_agent), the gen_ai.* attribute table including opt-in content attributes, and the standard metrics; Development status. The v0.1.0 release notes list the breaking changes since v1.41.0: gen_ai.usage.cache_creation.input_tokens renamed to gen_ai.usage.cache_write.input_tokens; gen_ai.client.token.usage histogram and gen_ai.token.type replaced by the gen_ai.client.inference.usage.* counters and gen_ai.client.inference.operation.* histograms; inference calls moved off gen_ai.client.operation.duration onto the new gen_ai.client.inference.duration; gen_ai.workflow.name replaced by gen_ai.agent.name; gen_ai.agent.id and gen_ai.agent.version removed from the internal agent span. Release notes: https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0 Cited in: `product-ai-architecture`, `otel-genai-tracing`, `agent-production`. Status: **verified** — read in the repository and the release notes, 5 December 2026. The v0.1.0 release itself was verified on the GitHub releases page that day; the 21 November 2026 date is the release record's date as corroborated by secondary sources — the GitHub page text does not expose the date directly. Note: every GenAI name is Development status; gen_ai.client.operation.duration still exists on main but must not be used for inference, embeddings, tool execution, agent invocation or retrieval.
- **Anthropic pricing page (Claude Platform docs)** — current model rates per million tokens, read 5 December 2026: Claude Opus 5.5 $4 input / $20 output, Claude Sonnet 5.5 $2 / $10, Claude Haiku 5.5 $0.10 / $0.50 for prompts up to 100,000 tokens, Claude Fable 5.2 $8 / $40; legacy Opus 4.5/4.6/4.7/4.8/5 $5 / $25, Sonnet 4.6 $3 / $15, retired Opus 4/4.1 $15 / $75. Prompt caching: 5-minute write 1.25x, 1-hour write 2x, cache read 0.1x on most models, 0.05x on Opus 5.5 ($0.20) and Sonnet 5.5 ($0.10), 0.025x on Fable 5.2, Mythos 5.2 ($0.20) and Fable 5.1, Mythos 5.1 ($0.25). https://platform.claude.com/docs/en/about-claude/pricing Cited in: none in this batch — verification record only. Status: **verified** — read on the official pricing docs, 5 December 2026.
- **OWASP Top 10 for Agentic Applications 2026** — OWASP GenAI Security
  Project, Agentic Security Initiative, published 9 December 2025 —
  https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/
  and PDF https://genai.owasp.org/wp-content/uploads/2026/11/OWASP-Top-10-for-Agentic-Applications-2026-12.6-1-1.pdf
  — source for the supply-chain expansion: ASI02 Tool Misuse and
  Exploitation (tool poisoning via MCP descriptors, schemas, metadata or
  routing at runtime), ASI03 Identity and Privilege Abuse (task-scoped,
  time-bound permissions; short-lived narrowly scoped tokens per
  delegation; detection of delegated and transitive permissions), ASI04
  Agentic Supply Chain Vulnerabilities (MCP descriptor poisoning, GitHub
  MCP exploit scenario; pinning by content hash and commit ID; re-checking
  signatures, hashes and SBOMs at runtime; auto-rollback on hash drift or
  behavioral change; SBOMs and AIBOMs with periodic attestations;
  Appendix B CycloneDX and AIBOM), ASI07 Insecure Inter-Agent
  Communication (sanitization, intent-diffing). Cited in:
  `agent-harness-safety`, `mcp-code-mode`. Status: **verified** — PDF
  read, December 2026. Note: the term "rug pull" does not appear in the
  document; OWASP's term is hash drift or behavioral change, and the
  skills use OWASP's language.
- **DSPy documentation, GEPA optimization tutorial** — source for the
  Shopify figure: Shopify converted a single-prompt GPT-5 task to DSPy,
  moved to a small Qwen model, optimized with GEPA, yielding about 75
  times cheaper and about 2 times more reliable; the GEPA walkthrough
  result of a small model rising from 78.1 percent to 90.1 percent,
  beating an unoptimized frontier model at 82.4 percent. Cited in:
  `prompt-compilation-and-post-training`. Status: **verified** — read
  from dspy.ai on 2026-12-04.
- **Anthropic pricing page** — prompt caching multipliers relative to
  base input: 5-minute cache write 1.25x, 1-hour cache write 2x, cache
  read 0.1x on most models, 0.05x on Opus 5.5 and Sonnet 5.5, 0.025x on
  Fable 5.2, Mythos 5.2, Fable 5.1 and Mythos 5.1; break-even after one
  cache read for the 5-minute write and two for the 1-hour write. Cited
  in: `token-economics-and-caching`. Status: **verified** — read on the
  pricing page 5 December 2026. Anthropic has no 12-hour cache tier
  (only the 5-minute and 1-hour writes); the 12-hour 2.5x tier is
  OpenAI's, stated on the OpenAI line below.
- **OpenAI pricing page** — prompt caching prices per million tokens:
  30-minute cache write 1.25x the input rate and 12-hour write 2.5x (for
  example GPT-6.2 Astra input $8.00, 30-minute write $10.00, 12-hour
  write $20.00); cached input 0.1x on GPT-6 Astra and 0.05x on GPT-6.1
  Sol, GPT-6.2 Sol and GPT-6.2 Astra; older models list no separate
  write price. Cited in: `token-economics-and-caching`. Status:
  **verified** — read on the pricing page 5 December 2026. GPT-6 Astra
  ($10 input / $50 output per 1M tokens) and GPT-6.1 Sol ($2 / $10) are
  listed on the same page, as are GPT-6.2 Astra ($8 / $40) and GPT-6.2
  Sol ($2 / $10).
- **WCAG 2.2 (W3C)** — the AA contrast thresholds the skill states:
  4.5:1 for normal text, 3:1 for large text, 3:1 for non-text interface
  components and graphical objects. Cited in: `real-world-testing`.
  Status: **no link given in the skill**.

## Public repositories

- **Khadoom agent harness** — https://github.com/ahmedharib/khadoom-agent-harness
  (commit bfbefdb), a TypeScript store-agent harness by Ahmed Harib. The
  pattern behind `deterministic-agent-harness` was learned from reading
  this repo's code (RFC 6902 patches, Zod validation with self-correction,
  reversible staging, human approval, immutable high-water-mark versions);
  the skill itself is written in general terms with a fictional worked
  example and copies no code from the repo. The repo carries no licence.
  Status: read and verified in the code for the design parameters the
  skill states; no performance numbers are quoted from it, because the
  repo commits no eval results.

## Own-project evidence

These are the author's own measured results, used as worked examples. Copy
the method, not the numbers.

- **SovereignFin-3M retrieval evaluation** — Recall@5 0.911 with ticker
  filter (0.868 without), numeric match 0.925 vs 0.875 (McNemar p = 0.289,
  not significant), citation 0.900 vs 0.825 (p = 0.064), latency p50/p95
  4172/7388 ms; `verify.py` recomputes 72 committed claims, 72 of 72 pass.
  Paired counts, from the committed per-row file
  evaluation/core/results.csv (run 29–30 November 2026, question seed
  20261125, code version a009cad): numeric match b of 6 and c of 2 on 80
  questions for the lenient match and 75 for the strict match (0.920 vs
  0.867); citation b of 14 and c of 5 on 120 questions. Both comparisons
  ran on subsets of the 1782-question set, not the full set.
  Cited in: `rag-quality`, `evals-and-testing`. Status: measured in the
  author's own project; the numbers are the example, not a target.
- **SovereignFin-3M, AegisMed-4M, folio-ocr, section-team** — the author's
  projects the skills are grounded in. Cited in: README, and across the
  skills as worked examples. Status: the author's own work.

- **Claude Code hooks reference** — Anthropic, code.claude.com/docs/en/hooks.md. The source for the `PreToolUse` stdin JSON shape (`hook_event_name`, `tool_name`, `tool_input`, `tool_use_id`, `session_id`, `transcript_path`, `cwd`, `permission_mode`), the Bash `tool_input.command` and file-tool `tool_input.file_path` fields, the `"*"` matcher, the `onFailure: "block"` setting, and the exit-code rules (2 blocks with stderr as the reason, 0 with no output means no decision). Cited in: `agent-harness-safety`. Status: **verified** — read from the official docs 2026-12-04.
- **Gemini CLI hooks reference** — Google, github.com/google-gemini/gemini-cli, `docs/hooks/reference.md` (main branch). The source for the `BeforeTool` stdin JSON shape (`session_id`, `transcript_path`, `cwd`, `hook_event_name`, `timestamp`, plus `tool_name` and `tool_input`), the `run_shell_command` and `read_file` tool names, and the exit-code rules (2 blocks with stderr as the reason). The `run_shell_command` `command` field and the file-tool `file_path` field were checked against the Gemini CLI tools reference. Cited in: `agent-harness-safety`. Status: **verified** — read from the official repo docs 2026-12-04.

## Creators credited in the README without a skill-level citation

The README credits public advice from Bashiri Smith, Hayden Smith, Jake
Van Clief and NextWork. No specific claim in any skill traces to them in
this sweep — they are credited at the repo level, not cited for a
particular rule or figure. If a skill later names one of them for a
specific claim, add the entry here with the skill and the status.
