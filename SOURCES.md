# Sources

Every source the skills cite, in one place. If you quote a figure from a
skill, check here first: the entry says whether the skill gives a link or an
identifier, and whether that identifier was verified.

Verification statuses mean:

- **verified** — either the identifier is given in the skill exactly as
  written here and is well-formed (for example a well-formed arXiv ID or
  CVE ID), or the link given here was opened and found to state what the
  entry says. That confirms the reference exists in that form, not that
  every number taken from it was checked.
- **as cited in the skill — not independently verified** — the skill names
  the source but gives no link or identifier to check, or the claim comes
  from a video caption or on-screen card that was not independently checked.
- **no link given in the skill** — the skill names the source but gives no
  URL or identifier at all.

No URL in this file was invented. A link appears only when the skill gives
it or when it was opened and checked; otherwise none is shown. "Cited in"
names the skills that draw on a source, and says so where a skill uses the
material without naming its author.

## Papers

- **MeMo: Memory as a Model** — Ryan Wei Heng Quek and colleagues, NUS,
  University of Tokyo, Liquid AI, MIT CSAIL, AI Singapore, A*STAR, SMART,
  arXiv:2605.15156. The source for the memory-model method, its claims,
  the three benchmarks named in the abstract (BrowseComp-Plus,
  NarrativeQA and MuSiQue), the example of a 1.5B memory model against a
  32B executive model (section 4.2), and the five-step reflection QA
  generation pipeline (fact extraction, consolidation, verification and
  rewriting, entity surfacing, cross-document synthesis; supervised
  fine-tuning with loss over answer tokens only). Cited in:
  `memory-vs-rag-research` (references/memo.md,
  references/eval-protocol.md). Status: **verified** — arXiv ID quoted in
  the skill, pipeline checked against the paper §4.1–4.2. The paper says
  datasets and code are in its supplementary materials (§5); no public
  repository or arXiv ancillary files are linked.
- **AtlasKV: Augmenting LLMs with Billion-Scale Knowledge Graphs in 20GB
  VRAM** — Haoyu Huang and colleagues, HKUST and Huawei Theory Lab,
  arXiv:2510.17934 (ICLR 2026). The source for the knowledge-graph memory
  method and its scale and performance claims (1B triples in 20GB VRAM,
  as attributed in the skill; the abstract says "less than 20GB VRAM").
  The paper links the official code at
  https://github.com/HKUST-KnowComp/AtlasKV (MIT; training, embedding and
  dataset-generation scripts), which the skill gives as the build path.
  Cited in: `memory-vs-rag-research` (SKILL.md, references/atlaskv.md).
  Status: **verified** — arXiv ID quoted in the skill; the code link was
  found in the paper's HTML version and the repository opened on
  6 December 2026.
- **Harness Engineering: Anatomy, Architecture, and Evolution of Coding
  Agents** — Paul Barbaste, Tristan Darrigol, Germain Vu, Tom Wiltberger,
  Inclusive Brains and Wavestone AI Lab, 2026, arXiv:2609.00006v1.
  The source for the seven subsystems and the study of eleven production
  coding harnesses. The 90-line minimum-viable-harness scaffold is
  Listing 3 in §16.10, reproduced verbatim in
  examples/harness-anatomy/minimum_viable_harness.py. Cited in:
  `agent-harness-audit`. Status: **verified** — arXiv ID quoted in the skill;
  scaffold extracted from the PDF and verified to compile. Note: the PDF
  text layer splits some identifiers; they were rejoined to the required
  names, no logic changed.
- **Harness Engineering for Agentic AI Coding Tools** — Galster et al.,
  arXiv:2602.14690. The 2,853-repo study cited for the eight-pillar audit
  (context files the top mechanism at 90.6 percent, others under 20
  percent). Cited in: `agent-harness-audit`, as cited in the video.
  Status: **verified** — arXiv ID quoted in the skill.
- **STAIR** — Kumar, Pulivarthi, Kumar, Sen, Bhat and Joshi, IBM Research,
  arXiv:2609.03874. The source for the section-tree retrieval figures
  (82.6 percent Recall@1 on SearchTome, 18 books across 6 domains;
  hallucination under 0.05 percent), given in the skill as reported in
  the abstract. Cited in: `rag-patterns`
  (references/structured-retrieval.md).
  Status: **verified** — figures checked against the paper abstract; the
  paper's code and benchmark links point at an anonymous review-time
  address that no longer answers (410 Gone), so the numbers cannot be
  reproduced from released artifacts. Re-checked live 5 December 2026:
  the arXiv page exists (submitted 3 Sep 2026, v2 13 Oct 2026).
- **PageIndex** — a vectorless reasoning-based retrieval engine, described
  on its site, in its GitHub repo and in a Medium article by Vishal Mysore.
  The source for the section-tree retrieval figures (98.7 percent on
  FinanceBench, as attributed in the skill). Cited in:
  `rag-patterns` (references/structured-retrieval.md). Status: **verified as the vendor's own claim** —
  the 98.7 percent figure appears on the vendor's GitHub README, not as an
  independent measurement; an independent replication by
  agent-engineering.ch measured 87 percent on FinanceBench.
- **Self-grading loop paper: Harness Learning Enables Generalizable
  Test-Time Adaptation** — Alvin Zhang, Xuecheng Liu, Zixuan Wang, Fahim
  Tajwar, Daman Arora, Ruslan Salakhutdinov, Daniel Khashabi, Yuda Song
  and Andrea Zanette, arXiv:2609.35738 (v1 submitted 28 September 2026),
  https://arxiv.org/abs/2609.35738. The source for every figure in the
  self-grading harness loop: a proposer trained with reinforcement
  learning revises the harness of a solver it keeps fixed ("Qwen3-4B
  proposer, Qwen3-8B solver" for multi-hop QA); Appendix D.3 "samples G=8
  revisions and advances to the candidate with the highest scoring exact
  match", even below its parent; §5.3 "Both RL proposers continue to
  improve beyond the first revision and finish above Base on all three
  benchmarks". Cited in: `prompt-compilation-and-post-training`
  (references/loop.md). Status: **verified** — arXiv ID quoted in the
  skill; the quoted strings were found in the paper's HTML version on
  6 December 2026. Whether the 2026 reading notes behind the earlier
  version of the loop describe this paper is not confirmed: the paper has
  no "Algorithm 1" (the notes cited one), and its acknowledgments name
  Johns Hopkins and CMU compute facilities, while the notes spoke of a
  team of Chinese researchers. No figure in the skill rests on those notes.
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
  arXiv ID quoted in the skill. Note: a link between CAG and the
  ICLR 2026 AtlasKV reviews could not be verified (OpenReview blocked)
  and is not cited.
- **GEPA: Reflective Prompt Evolution Can Outperform Reinforcement
  Learning** — Agrawal, Tan, Soylu, Ziems, Khare, Opsahl-Ong, Singhvi,
  Shandilya, Ryan, Jiang, Potts, Sen, Dimakis, Stoica, Klein, Zaharia,
  Khattab, arXiv:2507.19457. Source for dspy.GEPA as a reflective
  optimizer (Genetic-Pareto) evolving textual components from scalar
  scores and text feedback; by the paper's own results it
  beats GRPO by 6 percent on average (author self-eval) and up to
  20 percent with up to 35 times fewer rollouts; beats MIPROv2 by over
  10 percent including 12 percent better accuracy on AIME-2025. The
  abstract also says RL methods such as Group Relative Policy
  Optimization (GRPO) often need thousands of rollouts to learn new
  tasks. Cited in: `prompt-compilation-and-post-training` (SKILL.md,
  references/evidence.md, references/loop.md). Status:
  **verified** — arXiv ID as quoted in the skill.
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
  Policy Optimization): samples a group of outputs per prompt, scores
  each against its group (reward minus the group mean, divided by the
  group standard deviation) as its advantage, drops the critic model.
  Cited in: `prompt-compilation-and-post-training`. Status: **verified** —
  arXiv ID as quoted in the skill.
- **Landis, J. R., and Koch, G. G., "The Measurement of Observer Agreement
  for Categorical Data", Biometrics 33(1), 1977, 159–174** — source for
  the kappa bands (below 0 poor, 0.00–0.20 slight, 0.21–0.40 fair,
  0.41–0.60 moderate, 0.61–0.80 substantial, 0.81–1.00 almost perfect),
  described by the authors as arbitrary. Cited in: `judge-calibration`.
  Status: **verified** — citation as quoted in the skill.
- **Length-Controlled AlpacaEval: A Simple Way to Debias Automatic
  Evaluators** — Yann Dubois, Balázs Galambosi, Percy Liang and Tatsunori
  B. Hashimoto, arXiv:2404.04475 (v1 6 April 2024),
  https://arxiv.org/abs/2404.04475. The abstract fits a generalized
  linear model to predict the auto-annotator's preferences from the
  mediators to control for (length difference) and other features, then
  gets length-controlled preferences by "conditioning the GLM with a zero
  difference in lengths". Source for the regression on length difference
  as an alternative length-bias check. Cited in: `judge-calibration`
  (SKILL.md, Fix what fails). Status: **verified** — abstract read on
  6 December 2026.

- **HarnessMM (HarnessMinusMinus)** — Yuhua Jiang (Tsinghua University),
  Chang Xu (Microsoft Research Asia), Feifei Gao (Tsinghua University) and
  Li Zhao (Microsoft Research Asia), arXiv:2610.32813 v3, last revised
  28 November 2026, https://arxiv.org/abs/2610.32813. The source for
  Executable Decision Graphs, Guarded Decision Reuse, Certified Callback
  Substitution, the Substitution Paradox and every HarnessMM figure, each
  given with its table and split in references/evidence.md. Cited in:
  `executable-decision-graphs`. Status: **verified** — v3 read on
  9 December 2026. Appendix Table 22 was not read.
- **xsci review of HarnessMM** —
  https://xsci.com/preprint/doi/10.66977/xsci.2611.000r. The source for
  the review's objections, among them that the risk-220 SearchQA candidate
  failed the paper's 20% release gate. Cited in:
  `executable-decision-graphs` (SKILL.md, references/evidence.md). Status:
  **verified** — page opened on 9 December 2026.
- **Text Embeddings Reveal (Almost) As Much As Text** — John X. Morris,
  Volodymyr Kuleshov, Vitaly Shmatikov, Alexander M. Rush, EMNLP 2023,
  arXiv:2310.06816 (https://arxiv.org/abs/2310.06816). The source for
  embedding inversion: the abstract reports (author self-eval) 92% of 32-token
  inputs recovered exactly, and full names from embeddings of clinical notes.
  Cited in: `permission-aware-retrieval` (references/leakage-channels.md).
  Status: **verified** — abstract page opened on 13 December 2026; the
  figure is the authors' own result in their setting, not re-run here.
- **Zanzibar: Google's Consistent, Global Authorization System** — Ruoming
  Pang, Ramon Caceres, Mike Burrows and colleagues, USENIX ATC 2019
  (https://research.google/pubs/zanzibar-googles-consistent-global-authorization-system/).
  The source for relationship-based access and decisions that respect the
  causal order of user actions. Cited in: `permission-aware-retrieval`
  (references/acl-indexing-and-sync.md). Status: **verified** — publication
  page and abstract opened on 13 December 2026; the full paper was not read.
- **From Local to Global: A Graph RAG Approach to Query-Focused
  Summarization** — Darren Edge, Ha Trinh, Newman Cheng, Joshua Bradley,
  Alex Chao, Apurva Mody, Steven Truitt, Dasha Metropolitansky, Robert
  Osazuwa Ness and Jonathan Larson, Microsoft, arXiv:2404.16130 (v1 24
  April 2024, v2 19 February 2025). The source for the GraphRAG method as
  the skill describes it: the chunk-size finding (600 against 2400 tokens
  on HotPotQA, Appendix A.2), self-reflection gleaning with a yes or no
  question forced by a logit bias, exact string matching for entities and
  the note that duplicates tend to cluster together (§3.1.3), hierarchical
  Leiden levels C0 to C3, bottom-up community summaries (§3.1.5),
  map-reduce global answers with 0 to 100 helpfulness scores (§3.1.6),
  persona, task and question generation (§3.2), the comprehensiveness,
  diversity, empowerment and directness criteria (§3.3), the claim-count
  measures (§4.2), the dataset sizes (Table 2) and the root-level token
  figure (§5.1). Cited in: `graphrag-knowledge-graph` (SKILL.md,
  references/build-and-update.md, references/search-and-eval.md). Status:
  **verified** — arXiv abstract page and the v2 HTML read on 13 December
  2026; the last tenth of the HTML (appendix tail) was not read.
- **From Louvain to Leiden: guaranteeing well-connected communities** —
  Vincent Traag, Ludo Waltman and Nees Jan van Eck, arXiv:1810.08473,
  Scientific Reports 9, 5233 (2019). The source for Leiden guaranteeing
  connected communities and for Louvain yielding badly connected or
  disconnected ones. Cited in: `graphrag-knowledge-graph` (SKILL.md,
  references/build-and-update.md). Status: **verified** — arXiv abstract
  page read on 13 December 2026; the paper body was not read.
- **LightRAG: Simple and Fast Retrieval-Augmented Generation** — Zirui
  Guo, Lianghao Xia, Yanhua Yu, Tu Ao and Chao Huang, arXiv:2410.05779
  (v3 28 April 2025). The source for dual-level retrieval over a graph
  combined with vectors and for its incremental update, as the abstract
  states them. Cited in: `graphrag-knowledge-graph` (SKILL.md,
  references/build-and-update.md, references/search-and-eval.md). Status:
  **verified** — arXiv abstract page read on 13 December 2026; the paper
  body and its code were not read, and the skill links neither.
- **Sagas** — Hector Garcia-Molina and Kenneth Salem, SIGMOD '87,
  pages 249–259, DOI 10.1145/38713.38742; also Princeton technical
  report TR-070-87. Link:
  https://www.cs.princeton.edu/research/techreps/598. The saga as a
  sequence of transactions, with compensating transactions run to amend
  a partial execution. Cited in: `agent-workflow-orchestration`
  (SKILL.md, references/durable-execution.md). Status: **verified** for
  that definition — the report page (title, authors, number, abstract)
  read on 13 December 2026; the DOI and pages come from a bibliographic
  record found by search, and the ACM full text was not opened.
- **Open Universal Arabic ASR Leaderboard** — Yingzhi Wang, Anas
  Alhmoud and Muhammad Alqurishi, ELM Company, arXiv:2412.13788
  (18 December 2024). The source for its test sets (SADA, Common Voice
  18.0, MASC clean and noisy, MGB-2), its text normalisation (punctuation
  and diacritics removed, hamza and madda forms normalised, Eastern
  Arabic digits turned Western; ta marbuta and alef maqsura not
  mentioned), WER and CER both reported, and the authors' own finding
  that every model they ran does best on MSA and clearly worse on
  dialects such as Egyptian and Khaliji. Cited in:
  `voice-interfaces` (references/arabic.md). Status: **verified** — the
  arXiv listing and the v1 HTML read on 13 December 2026; the Interspeech
  2025 venue comes from an ISCA archive entry found by search and not
  opened; the leaderboard's code and hosted board were not opened.
- **Speech Recognition Challenge in the Wild: Arabic MGB-3** — Ahmed
  Ali, Stephan Vogel and Steve Renals, arXiv:1709.07276 (21 September
  2017). The source for four transcriptions per test utterance because
  dialectal Arabic has no clearly defined orthography, multi-reference
  and average WER, and the five-class dialect identification task
  (Egyptian, Levantine, Gulf, North African, MSA). Cited in:
  `voice-interfaces` (references/arabic.md). Status: **verified** — the
  abstract page and the paper body (ar5iv HTML) read on 13 December 2026.
- **The MGB-2 Challenge: Arabic Multi-Dialect Broadcast Media
  Recognition** — Ahmed Ali, Peter Bell and colleagues, arXiv:1609.05625
  (v1 19 September 2016, v3 31 August 2019). The source for MGB-2 being
  broadcast speech from Aljazeera programmes with lightly supervised
  transcriptions. Cited in: `voice-interfaces`
  (references/arabic.md). Status: **verified** — abstract
  page read on 13 December 2026; the paper body was not read.
- **LSTM-TDNN with convolutional front-end for Dialect Identification in
  the 2019 Multi-Genre Broadcast Challenge** — Xiaoxiao Miao and Ian
  McLoughlin, arXiv:1912.09003 (19 December 2019). The source for the
  MGB-5 dialect identification task having 17 target dialects from 17
  Arabic countries, as this system paper describes the task. Cited in:
  `voice-interfaces` (references/arabic.md). Status:
  **verified** — abstract page and paper body (ar5iv HTML) read on
  13 December 2026; the MGB-5 overview paper itself was not opened.
- **Robust Speech Recognition via Large-Scale Weak Supervision** (Whisper)
  — Alec Radford, Jong Wook Kim, Tao Xu and colleagues, arXiv:2212.04356
  (6 December 2022). Cited only as a multilingual model evaluated
  zero-shot that reports results per language. Cited in:
  `voice-interfaces` (references/arabic.md). Status:
  **verified** — abstract page read on 13 December 2026; the paper body
  was not read and no figure is quoted from it.
- **Scaling Speech Technology to 1,000+ Languages** (MMS) — Vineel Pratap
  and colleagues, arXiv:2305.13516 (22 May 2023). The source for one ASR
  model and TTS models covering 1,107 languages, as the abstract states.
  Cited in: `voice-interfaces` (references/arabic.md).
  Status: **verified** — abstract page read on 13 December 2026; the
  paper body was not read and its comparison with Whisper is not quoted.
- **Glottolog: Hijazi Arabic, Najdi Arabic and Gulf Arabic** — languoid
  pages hija1235 (ISO 639-3 acw), najd1235 (ars) and gulf1241 (afb).
  Link: https://glottolog.org/resource/languoid/id/hija1235. The source
  for Najdi and Gulf Arabic being separate languoids under North Arabian
  Beduin Arabic (nort3402), and Hijazi Arabic sitting directly under
  Arabian Peninsula Arabic (arab1393), not under Gulf. Cited in:
  `voice-interfaces` (references/arabic.md). Status: **verified** — the
  three languoid pages and their classification paths read on
  14 December 2026; the classification sources they cite were not read.
- **Open ASR Leaderboard: Towards Reproducible and Transparent
  Multilingual and Long-Form Speech Recognition Evaluation** — Vaibhav
  Srivastav and colleagues, arXiv:2510.06961 (v1 8 October 2025, v4
  30 March 2026). The source for a leaderboard of open and proprietary
  recognisers with English short-form and long-form tracks and a
  multilingual track, WER and inverse real-time factor computed one way
  for all systems, and its English normalisation "closely following that
  of Whisper" (number normalisation, spelling standardisation, filler
  removal; section 2.3). Cited in: `voice-interfaces`
  (references/asr-and-normalisation.md). Status: **verified** — the
  abstract page and the v4 HTML (sections 2.2 and 2.3) read on
  13 December 2026; no leaderboard figure is quoted.
- **Racial disparities in automated speech recognition** — Allison
  Koenecke, Andrew Nam, Emily Lake and colleagues, Proceedings of the
  National Academy of Sciences 117(14):7684–7689 (2020),
  doi:10.1073/pnas.1915768117. The source for five commercial recognisers
  (Amazon, Apple, Google, IBM, Microsoft) showing an average word error
  rate of 0.35 for Black speakers against 0.19 for white speakers on
  audio matched on age and gender (independent study). Cited in: `voice-interfaces`
  (SKILL.md, references/asr-and-normalisation.md). Status: **verified**
  — the abstract and citation read on the IDEAS/RePEc record on
  13 December 2026; the PNAS page refused the request and the paper body
  was not read.
- **Efficient Guided Generation for Large Language Models** — Brandon T.
  Willard and Rémi Louf, arXiv:2307.09702 (v1 19 July 2023, v4 19 August
  2023). The source for guiding generation with regular expressions and
  context-free grammars through transitions of a finite-state machine and
  an index over the model's vocabulary, implemented in the open-source
  Python library Outlines. Cited in: `structured-extraction` (SKILL.md,
  references/schema-and-output.md). Status: **verified** — abstract page
  read on 13 December 2026; the paper body was not read, and no overhead
  figure is quoted (the abstract gives none).

## Creator videos, posts and notes

- **Aidan Murphy (murphmaxxing)** — videos: the 20 ways into a vibecoded
  app, the 20 pen-test attacks that hit real companies, and vibecoder vs
  senior dev ep. 1 (security, the 8 senior-dev rules), all in
  `vibecode-security/references/attack-checklist.md`; the 10 ways an app
  gets sued, in `vibecode-security/references/legal-risks.md`; the
  AI-slop video (20 de-slop checks, built on "unslop"), in
  `real-world-testing/references/ui-deslop.md`; the harness videos
  (8 pillars, three-file harness). Cited in:
  `vibecode-security`, `agent-harness-audit`, `real-world-testing`; the
  three-file harness also runs in `harness-prompt`, which does not name him.
  Status: **as cited in the skill — not independently verified** — the
  videos list the holes; their fixes are gated behind the creator's guides
  and were not obtained, so each fix in the skill is the standard
  mitigation, not the creator's fix. Lawsuit cases and amounts are as shown
  on the video's cards, not independently verified.
- **Walaa (code aether)** — videos: AI-built login systems (auth token in
  localStorage); five database commands; the one-line IDOR leak test.
  Cited in: `vibecode-security`, which uses the material without naming
  the creator. Status: **as cited in the skill — not independently verified**.
- **Mohamed Nabil (mnabilai66)** — videos and writing on AI products: the
  prompt-as-code lesson (a struck-through word in the system prompt undoes
  a rule while all checks stay green). Cited in: `agent-harness-audit`.
  Status: **as cited in the skill — not independently verified** — the
  skill gives the lesson without naming him.
- **Ryan Naghib** — the 18 pre-launch security settings; the secrets rules
  (in `vibecode-security`, "Before you build"). Cited in:
  `launch-security-checklist`, `vibecode-security`; neither skill names him.
  Status: **as cited in the skill — not independently verified**.
- **Matt Murphy (mattmurphyai)** — network exposure and patch-gap rules;
  agent enforcement rules (deny hooks, identities, approval, audit log).
  Cited in: `agent-harness-safety`, and `vibecode-security`, which uses
  the network rules without naming him. Status: **as cited in the skill —
  not independently verified**.
- **Shirin Jam** — "All the RAG in 45 seconds", the seven RAG patterns:
  Semantic, Hybrid, GraphRAG, Corrective, Self-RAG, Agentic and
  Multimodal. The skill's Keyword pattern (BM25 baseline) is its own
  addition with no outside source. Cited in: `rag-patterns`. Status: **as
  cited in the skill — not independently verified**.
- **DailyDoseofDS.com, "RAG vs. Graph RAG vs. Agentic RAG"** — Avi
  Chawla, 28 May 2026,
  https://blog.dailydoseofds.com/p/rag-vs-graph-rag-vs-agentic-rag. A
  post and diagram comparing the three architectures: plain RAG "embeds
  documents into vectors and retrieves the most similar chunks via
  similarity search"; in Graph RAG "an LLM extracts entities and
  relationships from the documents" and retrieval "traverses these
  connections"; in Agentic RAG "an LLM agent decides at query time which
  tools to invoke, which sources to query, and in what order". Cited in:
  `rag-patterns` (SKILL.md, RAG vs Graph RAG vs Agentic RAG). Status:
  **verified** for those three descriptions — post text read on
  6 December 2026. Not confirmed: the diagram itself was not read, and the
  post text names no graph database, web search, database or APIs as
  agent tools and no agent loop (it speaks of a "knowledge graph layer"
  and of "tools" in general), so those details in the skill rest on its
  own reading.
- **Damir Sokolovsky (@heydamir on X)** — "unslop", the basis of the
  20 de-slop checks. Cited in: `real-world-testing`
  (references/ui-deslop.md), via Aidan Murphy's
  video. Status: **as cited in the skill — not independently verified**.
- **Valentin, November 2026 notes on X** — the three-agent harness (planner,
  generator, evaluator), describing work by Anthropic's Labs team; solo one
  sentence prompt gave a broken game in 20 minutes for $9, the harness ran
  6 hours for $200 and the game was playable. Cited in: `harness-prompt`
  (references/three-agent-app-build.md). Status: **as cited in the skill —
  not independently verified** — the skill marks the cost and time pair as
  reported by a secondary source.
- **Anthropic engineering post, "Code execution with MCP: Building more
  efficient agents"** — https://www.anthropic.com/engineering/code-execution-with-mcp
  (published 4 November 2025). The worked example where token use fell
  from 150,000 to 2,000 tokens, a saving of 98.7 percent (vendor claim: one worked example, not a benchmark).
  Cited in: `mcp-code-mode`. Status: **verified** — page read 2026-12-06; the
  title and the 150,000 to 2,000 token figure match.
- **Research Note — "Cherny-inspired harness prompt — Opus 5.5"** — a
  research note the author saved, adapted from Claude Code habits Boris
  Cherny has shared publicly. Not written or endorsed by Boris Cherny.
  Cited in: `harness-prompt`. Status: **no link given in the skill** —
  the note itself is still unlinked.
- **InfoQ, "Inside the Development Workflow of Claude Code's Creator"** —
  Sergio De Simone, 10 January 2026,
  https://www.infoq.com/news/2026/01/claude-code-creator-workflow. Reports
  Boris Cherny's habits: plan mode until he likes the plan, giving Claude
  a way to verify its work, a CLAUDE.md in git to record mistakes, and
  many parallel sessions. The public report of the habits the research
  note above adapts. Cited in: `harness-prompt` (SKILL.md, after the
  attribution line; references/template.md). Status: **verified** — page
  read on 6 December 2026.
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
- **Tom Wilkie, the RED method** — Grafana Labs blog, "The RED Method:
  How to instrument your services" (Julie Dam, 2018, on Wilkie's talk; he
  created the method in 2015): rate, errors and duration of requests, for
  services. It also describes the USE method and the four golden
  signals.
  https://grafana.com/blog/2018/08/02/the-red-method-how-to-instrument-your-services/
  Cited in: `data-dashboards`. Status: **verified** — opened on
  13 December 2026.
- **Brendan Gregg, "The USE Method"** — for every resource, check
  utilization, saturation and errors.
  https://www.brendangregg.com/usemethod.html
  Cited in: `data-dashboards`. Status: **verified** — opened on
  13 December 2026.
- **Stephen Few, "Save the Pies for Dessert"** — Visual Business
  Intelligence Newsletter, August 2007: pie slices are compared by angle
  and area, tilted 3-D pies change how slices appear to compare, and a
  bar graph can show part-to-whole.
  https://www.perceptualedge.com/articles/visual_business_intelligence/save_the_pies_for_dessert.pdf
  Cited in: `data-dashboards`. Status: **verified** — the PDF was
  downloaded on 13 December 2026 and its text read.
- **Stephen Few, "Dual-Scaled Axes in Graphs: Are They Ever the Best
  Solution?"** — Visual Business Intelligence Newsletter, March 2008:
  where lines on different scales cross means nothing; he cannot think of
  a situation that warrants dual-scaled axes in light of better
  solutions (two graphs, or one common scale such as percent of January).
  https://www.perceptualedge.com/articles/visual_business_intelligence/dual-scaled_axes.pdf
  Cited in: `data-dashboards`. Status: **verified** — the PDF was
  downloaded on 13 December 2026 and its text read.
- **Stephen Few, "Information Dashboard Design" (book, 2006)** — a
  dashboard as a single screen of the most important information people
  need to do a job, read at a glance. Cited in: `data-dashboards`.
  Status: **as cited in the skill — not independently verified** — the
  book was not opened; the definition was checked only against a book
  review quoted in search results, and the skill paraphrases it.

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
- **Prisma Client Extension, "Row Level Security" README** —
  https://github.com/prisma/prisma-client-extensions/tree/main/row-level-security
  — the application "should connect to the database as a user with
  limited permissions that do not allow bypassing RLS", and FORCE ROW
  LEVEL SECURITY applies "even for the table's owner, which normally
  bypasses row security policies". These back the skill's "Connect
  Prisma as a role that cannot bypass RLS: if its role owns the tables,
  RLS applies to it only when the table has `FORCE ROW LEVEL SECURITY`."
  Cited in: `vibecode-security` (Leak test bullet). Status: **verified**
  for those two lines — read on 6 December 2026. The page does not say
  which role Prisma Client uses by default, and the skill does not claim
  one.
- **Vite documentation** — keys in frontend code and frontend env vars are
  public. Cited in: `vibecode-security`. Status: **no link given in the
  skill**.
- **Supabase, Clerk, Sentry documentation** — Supabase Auth / Clerk as
  proven auth providers; Sentry for error and failed-login alerting; RLS
  policies. Also Supabase Docs, "Row Level Security"
  (https://supabase.com/docs/guides/database/postgres/row-level-security):
  its service_role row reads "Full access. It bypasses RLS, so keep it
  server-side"; "A secret key authorizes access through the service_role
  Postgres role, which has the bypassrls attribute"; "The JWT-based
  service_role key is a legacy alternative. Prefer a secret key where
  possible."; and "A secret key bypasses RLS only when the request
  carries no user access token. If the request carries one, it runs
  under the RLS policies of that signed-in user". And Supabase Docs, "API
  keys" (https://supabase.com/docs/guides/getting-started/api-keys): its
  service_role row reads "Legacy version of secret keys"; "Supabase is
  deprecating the anon and service_role keys in early 2027"; and
  "Policies never apply to a secret key, because service_role has the
  BYPASSRLS attribute." Cited in: `vibecode-security` (the RLS and key
  lines back its Leak test bullet). Status: **no link given in the
  skill** for the auth and Sentry points; both Supabase pages were read
  on 6 December 2026 and the lines above found there. Note: the API keys
  page states the secret-key bypass with no user-token condition; the
  skill follows the RLS page, which gives the condition.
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
  of Misfortune practice. Also the Introduction (Change Management:
  about 70 percent of outages come from changes), the Workbook chapter on
  canarying releases, and the SRE material on load testing, N+2
  provisioning and testing beyond rated capacity. Cited in:
  `system-design-fundamentals`, `incident-response`, `load-testing`,
  `safe-deployment`. Status: **no link given in the skill** — the canary
  details (the 20 percent at 5 percent example, one canary at a time, the
  dozen-metric guidance) are cited via secondary summaries of the Workbook
  chapter, not the original chapter.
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
  behaviour. Also the Stripe testing docs
  (https://docs.stripe.com/testing and
  https://docs.stripe.com/testing/overview): test cards work only with
  test API keys, and 4242 4242 4242 4242 is a successful Visa; "Don't use
  real card details", and the "Always blocked" fraud test card, which
  Radar always blocks with a card error of code fraud. Also the decline
  codes page (https://docs.stripe.com/declines/codes): `testmode_decline`
  means "A Stripe test card number was used", so a test card in live mode
  is refused just for being one. Also the webhook pages: Manage webhook
  endpoints (https://docs.stripe.com/events/manage-webhook-endpoints:
  verify the exact raw body Stripe sent, since frameworks that parse or
  change it break the signature, and only a valid `v1` HMAC-SHA256
  signature authenticates the request) and the Python and Node libraries'
  webhook code
  (https://github.com/stripe/stripe-python/blob/master/stripe/_webhook.py,
  `DEFAULT_TOLERANCE = 300`;
  https://github.com/stripe/stripe-node/blob/master/src/Webhooks.ts,
  `DEFAULT_TOLERANCE: 300, // 5 minutes`), the source for the 5-minute
  replay tolerance. Cited in: `system-design-fundamentals`,
  `real-world-testing`, `launch-security-checklist` (launch-night payment
  test), `data-pipelines` (Webhooks bullet). Status: **no link given in
  the skill** for the first four pages; the testing, decline-codes and
  webhook links were read on 2026-12-06 and the facts above checked
  against them that day.
- **PostgreSQL documentation** — indexes introduction and types,
  building indexes concurrently, transaction isolation, using EXPLAIN,
  row-level security, data types and date and time types, runtime
  configuration defaults, and the ALTER TABLE lock table. The source
  for the B-tree, Hash, GIN, and BRIN operator coverage, the
  write-blocking build warning, the isolation anomaly table, the
  planner cost defaults, the timestamptz rules, the pool and timeout
  defaults, and the concurrent-build and enum restrictions. Also:
  ALTER TYPE (https://www.postgresql.org/docs/current/sql-altertype.html),
  row security policies
  (https://www.postgresql.org/docs/current/ddl-rowsecurity.html) and
  ALTER TABLE (https://www.postgresql.org/docs/current/sql-altertable.html).
  The row security page also backs `vibecode-security`'s leak-test rule:
  superusers and BYPASSRLS roles always bypass row security, and table
  owners normally do unless the table has FORCE ROW LEVEL SECURITY. Also
  these PostgreSQL 18 pages, read for `database-design`:
  Hot Standby (https://www.postgresql.org/docs/18/hot-standby.html:
  hot_standby_feedback delays cleanup of dead rows on the primary, and
  conflicting standby queries are canceled), SET TRANSACTION
  (https://www.postgresql.org/docs/18/sql-set-transaction.html:
  SERIALIZABLE READ ONLY DEFERRABLE is "well suited for long-running
  reports or backups"), Client Connection Defaults
  (https://www.postgresql.org/docs/18/runtime-config-client.html:
  transaction_timeout bounds a whole transaction, statement_timeout one
  statement), Explicit Locking
  (https://www.postgresql.org/docs/18/explicit-locking.html: ACCESS SHARE
  conflicts only with ACCESS EXCLUSIVE, and which commands take ACCESS
  EXCLUSIVE), The Cumulative Statistics System
  (https://www.postgresql.org/docs/18/monitoring-stats.html: all
  counters reset when the server starts from an unclean shutdown, such
  as an immediate shutdown, a crash, a base backup or point-in-time
  recovery; pg_stat_database.stats_reset), EXPLAIN
  (https://www.postgresql.org/docs/18/sql-explain.html: what a shared hit
  means, and read times only with track_io_timing), Run-time Statistics
  (https://www.postgresql.org/docs/18/runtime-config-statistics.html:
  track_io_timing is off by default), ALTER TABLE
  (https://www.postgresql.org/docs/18/sql-altertable.html: no table
  rewrite for a binary-coercible type change whose USING clause leaves
  the contents unchanged), SET
  (https://www.postgresql.org/docs/18/sql-set.html: SET LOCAL outside a
  transaction block only warns and has no effect) and System
  Administration Functions
  (https://www.postgresql.org/docs/18/functions-admin.html:
  current_setting errors without missing_ok; set_config with is_local
  true lasts only for the current transaction). The PostgreSQL 18 pages
  were read directly and are the authority for every PostgreSQL claim in
  `database-design`; the claim that statistics counters are per server is
  not stated as a sentence on the statistics page. Cited in:
  `system-design-fundamentals`, `database-design`, `vibecode-security`.
  Status: **no link given in the skill** for the general pages; the three
  /docs/current/ links returned HTTP 200 on 2026-12-06, and the PostgreSQL 18
  links were read and their quoted lines found on 2026-12-06. The example
  EXPLAIN outputs and timings in `database-design` are illustrative, not
  measured.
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
  90 percent cost cut (vendor claim) after consolidating into a single
  process. Cited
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
  source for the idempotent-load and schema-evolution rules. Also the
  dbt-adapters `default__test_unique` macro,
  https://github.com/dbt-labs/dbt-adapters/blob/main/dbt-adapters/src/dbt/include/global_project/macros/generic_test_sql/unique.sql:
  it selects the column value and `count(*) as n_records`, groups by the
  value and keeps groups with `count(*) > 1`, so the unique test returns
  one row per duplicated value. Cited in: `data-pipelines`. Status: **no
  link given in the skill** for the docs pages; the macro was read on
  2026-12-06.
- **Airflow defaults and backfill behaviour, as restated in the
  Astronomer rerunning guide** — task retries default 0, `retry_delay`
  300 seconds, `max_task_retry_delay` 86,400 seconds, and a retry
  repeating the whole task instance. For Airflow 3 the skill relies on
  the 3.1.6 files instead: `catchup_by_default` is False (release notes,
  https://github.com/apache/airflow/blob/3.1.6/RELEASE_NOTES.rst),
  catchup behaviour (timetable docs,
  https://github.com/apache/airflow/blob/3.1.6/airflow-core/docs/authoring-and-scheduling/timetable.rst),
  and `airflow backfill create --dag-id <dag_id> --from-date <start>
  --to-date <end>` (start docs,
  https://github.com/apache/airflow/blob/3.1.6/airflow-core/docs/start.rst).
  Cited in: `data-pipelines`. Status: **as cited in the skill — not
  independently verified** — the retry defaults come via the Astronomer
  guide, not the Airflow configuration reference read in full; the three
  3.1.6 links returned HTTP 200 on 2026-12-06.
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
  prevent self-review. Plan limits: on GitHub Free, Pro and Team plans,
  required reviewers, wait timers and custom deployment protection rules
  are available only in public repositories, while deployment branch and
  tag restrictions also work in private repositories on Pro and Team.
  https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/deployments-and-environments.md
  Cited in: `safe-deployment`. Status: **verified** — the link returned
  HTTP 200 on 2026-12-06; the figures are as cited in the skill, and the
  plan limits were read in the page source that day.
- **Argo Rollouts guides** — canary steps (`setWeight`, `pause`,
  `analysis`), failed analysis aborting to the stable version, and the
  pod-ratio approximation without a traffic router. Cited in:
  `safe-deployment`. Status: **as cited in the skill — not
  independently verified** — community guides, not the official docs;
  read the official Argo Rollouts canary docs before relying on a field
  name.
- **LaunchDarkly documentation** — temporary versus permanent flags,
  the stale definition, the 7-day launched rule, and the 30-day
  minimum before code-removal recommendation. Cited in:
  `safe-deployment`. Status: **no link given in the skill**.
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
  `http_req_duration: ['p(99)<1000']`. Also, for the summary formats:
  the options reference
  (https://grafana.com/docs/k6/latest/using-k6/k6-options/reference/:
  default trend stats `avg,min,med,max,p(90),p(95)` and
  `--summary-trend-stats`), the custom summary page
  (https://grafana.com/docs/k6/latest/results-output/end-of-test/custom-summary/:
  `handleSummary()` data with a top-level `metrics` object and
  `state.testRunDurationMs`), the v1.5.0 release notes
  (https://grafana.com/docs/k6/latest/release-notes/v1.5.0/: the opt-in
  `--new-machine-readable-summary` format that will become the default in
  k6 v2), the grafana/k6-summary example
  (https://github.com/grafana/k6-summary/blob/main/examples/v1/example-summary-v1-basic.json:
  metrics listed under `results.metrics`) and the k6 source at v2.4.0
  (https://github.com/grafana/k6/blob/v2.4.0/internal/cmd/runtime_options.go:
  the flag still defaults to false). Cited in: `load-testing`
  (references/tools.md, references/loadtest-check.md). Status: **no link
  given in the skill** for the general pages — read directly; the
  summary-format links were read on 2026-12-06. No sourced latency or
  error-rate target applies across systems, so the skill gives none; its
  other numbers are illustrative examples.
- **Locust documentation** — `wait_time` with `between`,
  `constant_throughput`, `constant_pacing`, and the warnings that wait
  time applies after task execution and to tasks, not requests. Cited
  in: `load-testing`. Status: **no link given in the skill** — read
  directly.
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
  `database-design`. Status: **no link given in the skill** — the formula
  is a starting point, not a measured optimum for your hardware.
- **PgBouncer documentation** — the three pool modes (session,
  transaction, statement) and what transaction mode breaks. The
  prepared-statement version detail (support in 1.21, default in
  1.24, max_prepared_statements 200) comes from a 2026 guide
  summarising the release notes. Also the configuration page
  (https://www.pgbouncer.org/config.html: with server_reset_query_always
  off, the default, server_reset_query runs only in session pooling, and
  server connections are reused last-in first-out by default), the usage
  page (https://www.pgbouncer.org/usage.html: SHOW CONFIG, and the SHOW
  DATABASES pool_mode column that is NULL when the default applies) and
  the features page (https://www.pgbouncer.org/features.html: SET/RESET
  "Never" in transaction pooling), behind the transaction-mode worked
  check in references/pooling.md. Cited in: `database-design`. Status:
  mixed — the docs read, and the three links above read on 2026-12-06;
  the version detail not read in the release notes in full, flagged in
  the skill.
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
  for explicit control over state and flow. Links:
  https://docs.langchain.com/oss/python/langgraph/overview (the
  low-level runtime, and Deep Agents or LangChain agents for a quick
  build), https://github.com/langchain-ai/langgraph (Klarna, Replit and
  Elastic named as production users; the names are in the README, not
  the docs overview) and
  https://docs.langchain.com/oss/python/langchain/overview (a minimal,
  highly configurable harness built on LangGraph, agent equals model
  plus harness). Cited in: `agent-frameworks`. Status: **verified** for
  the points named beside each link — read on 6 December 2026; other
  points were not rechecked. The failure modes in the skill are reasoned
  from the documented architecture, not quoted from the docs, and the
  docs state no latency, cost or benchmark numbers for either framework.
- **CrewAI documentation** — Flows as the structured event-driven
  backbone and Crews as role-playing agent teams, when to choose each,
  and the complexity-precision guidance. Links:
  https://docs.crewai.com/en/introduction (Flows, Crews, and "start any
  production-ready application with a Flow") and
  https://docs.crewai.com/en/guides/concepts/evaluating-use-cases (low
  complexity and high precision to Flows with direct LLM calls; high
  complexity and high precision to Flows orchestrating Crews with
  validation steps). Neither page shows a version number. Cited in:
  `agent-frameworks`. Status: **verified** for those points — read on
  6 December 2026; simple automation as a single Flow with Python tasks
  was not found on these pages. The failure modes in the skill are
  reasoned from the documented design, and the docs state no latency,
  cost, accuracy or benchmark figures.
- **Microsoft AutoGen repository README, archived** —
  https://github.com/microsoft/autogen. AutoGen is no longer actively
  maintained by Microsoft, with no bug fixes, security fixes, new
  features or support; Microsoft advises against production use and
  directs new users to Microsoft Agent Framework, which the README calls
  "the enterprise-ready successor to AutoGen", "a production-ready
  release" and "Microsoft Agent Framework 1.0"; AutoGen Studio is for
  rapid prototyping, not a production-ready app. Cited in:
  `agent-frameworks`. Status: **verified** — read on 6 December 2026.
- **AG2 repository README, version 1.0** — https://github.com/ag2ai/ag2.
  AG2 (formerly AutoGen), which calls itself a fork and gives no fork
  date; the Network and Hub design, the Hub owning the registry, the
  write-ahead log and the audit trail; AG2 Classic in its own repository
  and "not a drop-in upgrade from Classic"; the four-message, 120-second
  channel bound; and the compaction warning to subscribe to both the
  completed and the failed compaction events. Cited in:
  `agent-frameworks`. Status: **verified** for the Hub, Classic, channel
  bound and compaction points — read on 6 December 2026; the rest of the
  Network design was not rechecked.
- **OpenAI Agents SDK documentation** — the SDK as a lightweight
  Python-first toolkit, the guardrail parallel-run behaviour, the
  max-turns and unknown-tool-name errors, and the 60-minute websocket
  limit. Links: https://openai.github.io/openai-agents-python/ (few
  primitives; use the Responses API directly to own the loop or for a
  short-lived workflow),
  https://openai.github.io/openai-agents-python/guardrails/ (input
  guardrails run in parallel by default, so the agent may already have
  used tokens and run tools before it is cancelled; blocking mode avoids
  this) and https://openai.github.io/openai-agents-python/running_agents/
  (the max-turns error, the unknown-tool-name model-behaviour error and
  the tool-not-found setting; a Responses websocket connection is limited
  to 60 minutes). Cited in: `agent-frameworks`. Status: **verified** for
  those points — read on 6 December 2026. The docs state no latency, cost
  or benchmark numbers.
- **Google ADK documentation** — the Agent Development Kit for
  building, debugging and deploying agents at enterprise scale, the
  in-memory session loss on restart, and third-party reports that
  ADK 2.x deprecates the sequential, parallel and loop workflow agents in
  favour of graph workflows. Links: https://adk.dev/ (google.github.io/adk-docs
  now redirects here: "build, debug and deploy reliable agents at
  enterprise scale"; Python, TypeScript, Go, Java and Kotlin; the
  Sequential, Parallel and Loop workflow agents still documented and not
  marked deprecated) and https://adk.dev/sessions/session/ (the in-memory
  session service is for local testing, and "All conversation data is
  lost if the application restarts"). Cited in: `agent-frameworks`.
  Status: **verified** for those points — read on 6 December 2026. The
  deprecation claim has no link and stays **as cited in the skill — not
  independently verified**, third-party. The docs state no latency, cost
  or benchmark numbers.
- **LlamaIndex Workflows documentation and source** — event-driven
  orchestration with typed steps, the ephemeral-by-default behaviour,
  at-least-once resume, snapshot failure on unencodable values, and the
  45-second default timeout. Links:
  https://developers.llamaindex.ai/python/llamaagents/workflows/durable_workflows/
  ("Workflows are ephemeral by default", at-least-once resume, the whole
  snapshot failing on a value it cannot encode, instance attributes not
  in the snapshot) and
  https://github.com/run-llama/workflows-py/blob/main/packages/llama-index-workflows/src/workflows/workflow.py
  (`timeout: float | None = 45.0`; exceeding it raises
  WorkflowTimeoutError; the docs pages read do not state the default).
  Cited in: `agent-frameworks`. Status: **verified** for those points —
  read on 6 December 2026; "simple and lightweight ... minimal
  boilerplate" and a timed-out event on expiry were not found there. The
  docs state no latency, cost or benchmark numbers.
- **Haystack documentation by deepset** — explicit modular pipelines
  with typed sockets, the Pipeline versus Agent choice, the 100-step
  default agent cap, tool failures swallowed by default, and sync
  components completing their side effects after cancellation. Link:
  https://docs.haystack.deepset.ai/docs/agent (100 maximum steps by
  default; `raise_on_tool_invocation_failure` defaults to False, and the
  error goes back to the model as a message). Cited in:
  `agent-frameworks`. Status: **verified** for those two points — read
  on 6 December 2026; the bounded model calls of a fixed pipeline, the
  cost warning on raising the step cap and the sync-component side
  effects after cancellation were not confirmed on that page. The docs
  state no latency, cost or benchmark numbers.
- **Semantic Kernel documentation and the Microsoft Agent Framework
  blog posts, 7 October 2025 and 3 April 2026** — Semantic Kernel as a
  lightweight kit for C#, Python and Java enterprise codebases, and
  Agent Framework as its successor, with most new features going there
  and Semantic Kernel version 1.x receiving critical and security fixes.
  Links: https://learn.microsoft.com/en-us/semantic-kernel/overview/ (the
  lightweight, open-source kit and middleware, OpenAPI sharing, the
  version 1.0+ non-breaking commitment),
  https://devblogs.microsoft.com/agent-framework/semantic-kernel-and-microsoft-agent-framework/
  (7 October 2025: Agent Framework as "the successor to Semantic Kernel
  for building AI agents", most new features going there, critical-bug
  and security fixes continuing for Semantic Kernel) and
  https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/
  (3 April 2026: Agent Framework "has reached version 1.0", "the
  production-ready release"; the post does not say "generally available"
  and does not call itself a successor to Semantic Kernel or AutoGen).
  Cited in: `agent-frameworks`. Status: **verified** for those points —
  read on 6 December 2026. The failure modes in the skill are reasoned
  from the documented design, and the docs state no latency, cost or
  benchmark numbers.
- **Pydantic AI documentation, including the Retries page** — the typed
  Python agent loop, the retry layers and their multiplication, the
  docs' own worked example of 18 wire requests for one logical call, the
  request-limit blind spot, and unbounded durable retry on Temporal by
  default. Link: https://pydantic.dev/docs/ai/core-concepts/retries/ (18
  requests for one logical call, 36 with a two-model fallback, up to 180
  seconds of request time before backoff; the request limit defaults to
  50 and does not count retries beneath it; Temporal durable retry
  unbounded by default). The page says "Retry" means "nine different
  things in an agent run, at nine different layers", and that "Batched
  requests add one more layer"; the skill says the same: nine layers,
  plus one more for batched requests. Cited in: `agent-frameworks`.
  Status: **verified** for those points — read on 6 December 2026. The
  docs state no latency benchmark or pricing numbers.
- **Mastra documentation** — the open-source TypeScript framework for
  agents, workflows, memory and observability, model routing to more
  than 90 providers, and the default in-memory store losing data on
  restart. Links: https://mastra.ai/docs/agents/overview (agents iterate
  until a final answer or an optional stop condition; workflows for
  predetermined multi-step processes; in-memory storage loses data on
  restart) and https://mastra.ai/models (now 9274 models from 317
  providers, so "more than 90" holds but understates it). Cited in:
  `agent-frameworks`. Status: **verified** for those points — read on
  6 December 2026. The docs state no latency, cost or benchmark numbers.
- **LangChain, "Improving Deep Agents with harness engineering",
  February 2026** — https://www.langchain.com/blog/improving-deep-agents-with-harness-engineering
  — source for the harness upgrade from 52.8 percent to 66.5 percent
  (+13.7 points, about 26 percent relative) on
  Terminal-Bench 2.0 with GPT-5.2-Codex, the reasoning sandwich (maximum
  effort for planning and verification, lower in the middle; 53.9 percent
  at maximum throughout), and the fifth takeaway to tailor harnesses to
  models (Claude Opus 4.6 at 59.6 percent on a Codex-tuned harness
  because the improvement loop had not been run for Claude). Cited in:
  `agent-harness-audit`. Status: **verified** — read in the
  primary source, December 2026.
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
  Cited in: `agent-harness-audit`. Status: **verified** —
  read in the primary source, December 2026. Note: the post ships a
  Google profile but does not publish what changed; no Google deltas are
  recorded.
- **OpenTelemetry GenAI semantic conventions v0.1.0 (open-telemetry/semantic-conventions-genai repository, release v0.1.0, 21 November 2026)** — the client inference, retrieval, tool execution, agent and metrics documents: span names (gen_ai.client.inference, gen_ai.retrieval, gen_ai.execute_tool, invoke_agent), the gen_ai.* attribute table including opt-in content attributes, and the standard metrics; Development status. The v0.1.0 release notes list the breaking changes since v1.41.0: gen_ai.usage.cache_creation.input_tokens renamed to gen_ai.usage.cache_write.input_tokens; gen_ai.client.token.usage histogram and gen_ai.token.type replaced by the gen_ai.client.inference.usage.* counters and gen_ai.client.inference.operation.* histograms; inference calls moved off gen_ai.client.operation.duration onto the new gen_ai.client.inference.duration; gen_ai.workflow.name replaced by gen_ai.agent.name; gen_ai.agent.id and gen_ai.agent.version removed from the internal agent span. Release notes: https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0 Cited in: `otel-genai-tracing` (references/attributes.md, the only place that pins the names, as read on 5 December 2026). Status: **verified** — read in the repository and the release notes, 5 December 2026. The v0.1.0 release itself was verified on the GitHub releases page that day; the 21 November 2026 date is the release record's date as corroborated by secondary sources — the GitHub page text does not expose the date directly. Note: every GenAI name is Development status; gen_ai.client.operation.duration still exists on main but must not be used for inference, embeddings, tool execution, agent invocation or retrieval. The v0.1.0 span documents (https://github.com/open-telemetry/semantic-conventions-genai/tree/v0.1.0/docs/gen-ai, read 6 December 2026) list the attributes that "SHOULD be provided at span creation time" for sampling: client-inference.md (operation, provider, request model, server.address, server.port), execute-tool.md (agent name, operation, tool name, tool type), the invoke agent internal span in gen-ai-agent-spans.md (agent name, operation, request model; the model only "if and only if the instrumented library allows to set only a single model per agent") and retrieval.md (operation only). Cited for the SKILL.md Spans bullets and the "Sampling-relevant at creation" line in references/attributes.md.
- **Anthropic pricing page (Claude Platform docs)** — current model rates per million tokens, read 5 December 2026: Claude Opus 5.5 $4 input / $20 output, Claude Sonnet 5.5 $2 / $10, Claude Haiku 5.5 $0.10 / $0.50 for prompts up to 100,000 tokens, Claude Fable 5.2 $8 / $40; legacy Opus 4.5/4.6/4.7/4.8/5 $5 / $25, Sonnet 4.6 $3 / $15, retired Opus 4/4.1 $15 / $75. Prompt caching: 5-minute write 1.25x, 1-hour write 2x, cache read 0.1x on most models, 0.05x on Opus 5.5 ($0.20) and Sonnet 5.5 ($0.10), 0.025x on Fable 5.2, Mythos 5.2 ($0.20) and Fable 5.1, Mythos 5.1 ($0.25). https://platform.claude.com/docs/en/about-claude/pricing Cited in: `token-economics-and-caching` (references/pricing.md). Status: **verified** — read on the official pricing docs, 5 December 2026.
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
  times cheaper and about 2 times more reliable (vendor claim); the GEPA walkthrough
  result of a small model rising from 78.1 percent to 90.1 percent,
  beating an unoptimized frontier model at 82.4 percent. Cited in:
  `prompt-compilation-and-post-training`. Status: **verified** — read
  from dspy.ai on 2026-12-04.
- **Anthropic pricing page** — prompt caching multipliers relative to
  base input: 5-minute cache write 1.25x, 1-hour cache write 2x, cache
  read 0.1x on most models, 0.05x on Opus 5.5 and Sonnet 5.5, 0.025x on
  Fable 5.2, Mythos 5.2, Fable 5.1 and Mythos 5.1; break-even after one
  cache read for the 5-minute write and two for the 1-hour write. Cited
  in: `token-economics-and-caching` (references/pricing.md). Status:
  **verified** — read on the pricing page 5 December 2026; the multipliers
  were checked again on 6 December 2026 against the Claude API prompt
  caching reference. Anthropic has no 12-hour cache tier
  (only the 5-minute and 1-hour writes); the 12-hour 2.5x tier is
  OpenAI's, stated on the OpenAI line below.
- **OpenAI pricing page** — prompt caching prices per million tokens:
  30-minute cache write 1.25x the input rate and 12-hour write 2.5x (for
  example GPT-6.2 Astra input $8.00, 30-minute write $10.00, 12-hour
  write $20.00); cached input 0.1x on GPT-6 Astra and 0.05x on GPT-6.1
  Sol, GPT-6.2 Sol and GPT-6.2 Astra; older models list no separate
  write price. Cited in: `token-economics-and-caching`
  (references/pricing.md). Status: **verified** — read on the pricing
  page 5 December 2026; not checked again since. GPT-6 Astra
  ($10 input / $50 output per 1M tokens) and GPT-6.1 Sol ($2 / $10) are
  listed on the same page, as are GPT-6.2 Astra ($8 / $40) and GPT-6.2
  Sol ($2 / $10).
- **Anthropic prompt caching (Claude Platform docs)** —
  https://platform.claude.com/docs/en/build-with-claude/prompt-caching:
  "Different organizations never share caches, even if they use
  identical prompts"; on the Claude API, Claude Platform on AWS and
  Microsoft Foundry, "caches are also isolated between workspaces"; and
  "Cache hits require 100 percent identical prompt segments". Cited in:
  `token-economics-and-caching` (SKILL.md, Use prompt caching where it
  helps). Status: **verified** — read on 2026-12-06.
- **OpenAI prompt caching guide** —
  https://developers.openai.com/api/docs/guides/prompt-caching: "Caches
  are not shared across organizations and cannot be reused across
  regional processing boundaries"; "Cache reuse requires the entire
  rendered prefix to match"; and `prompt_cache_key` values "influence
  routing; they do not pin requests to a machine or guarantee a cache
  hit". Cited in: `token-economics-and-caching` (SKILL.md, Use prompt
  caching where it helps). Status: **verified** — read on 2026-12-06.
- **WCAG 2.2 (W3C)** — the AA contrast thresholds the skill states:
  4.5:1 for normal text, 3:1 for large text, 3:1 for non-text interface
  components and graphical objects. Cited in: `real-world-testing`.
  Status: **no link given in the skill**.
- **WCAG 2.2 (W3C), success criteria 1.4.1 Use of Color, 1.4.11 Non-text
  Contrast and 1.4.3 Contrast (Minimum)** — 1.4.1 (Level A): colour is
  not the only visual means of conveying information; its failure F13 is
  a chart that conveys information by colour only. 1.4.11 (Level AA):
  graphical objects need a contrast ratio of at least 3:1 against
  adjacent colours, with pie charts and line graphs as the Understanding
  document's examples. 1.4.3 (Level AA): at least 4.5:1 for text, 3:1 for
  large text. The glossary defines the contrast ratio as
  (L1 + 0.05) / (L2 + 0.05) over relative luminance, with the sRGB
  threshold 0.04045 (0.03928 before May 2021).
  https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html,
  https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html,
  https://www.w3.org/TR/WCAG22/
  Cited in: `data-dashboards` (SKILL.md, references/dashboard-check.md,
  references/charts-access-performance.md, scripts/dashboard-check.py).
  Status: **verified** — the three pages were opened on 13 December 2026
  and state these points.
- **Google SRE book, chapter 6 "Monitoring Distributed Systems"** — Rob
  Ewaschuk, edited by Betsy Beyer. The four golden signals (latency,
  traffic, errors, saturation); a healthy mean can hide a slow tail, so
  record request counts in latency buckets (a histogram) with roughly
  exponential boundaries; tell the latency of successful requests from
  that of failed ones.
  https://sre.google/sre-book/monitoring-distributed-systems/
  Cited in: `data-dashboards`. Status: **verified** — the chapter was
  opened on 13 December 2026 and states these points.
- **Grafana documentation, "Grafana dashboard best practices"** — USE for
  hardware resources, RED for services, and the four golden signals; "a
  dashboard should tell a story or answer a question"; avoid dashboard
  sprawl; avoid unnecessary refreshing (data that changes hourly needs no
  30-second refresh); separate left and right Y axes for series with
  different units.
  https://grafana.com/docs/grafana/latest/dashboards/build-dashboards/best-practices/
  Cited in: `data-dashboards`. Status: **verified** — opened on
  13 December 2026.
- **dbt documentation: "About MetricFlow", "Ratio metrics", "freshness"
  and "Add data tests to your DAG"** — metrics in YAML kept in git;
  semantic models with entities and dimensions; metric types simple,
  ratio, cumulative, derived and conversion; a ratio metric names a
  numerator and a denominator metric, each with its own optional filter,
  aggregated apart and then joined; `warn_after` and `error_after` with a
  `count` and a `period`, `loaded_at_field`, and the `dbt freshness`
  command, labelled "Applies to dbt v2.0 and later" (`dbt source
  freshness` is the legacy command, sources only, still supported for
  backward compatibility); a data test is a
  select that returns failing rows, with the built-in tests unique,
  not_null, accepted_values and relationships.
  https://docs.getdbt.com/docs/build/about-metricflow,
  https://docs.getdbt.com/docs/build/ratio,
  https://docs.getdbt.com/reference/resource-properties/freshness,
  https://docs.getdbt.com/docs/build/data-tests
  Cited in: `data-dashboards`. Status: **verified** — the four pages were
  opened on 13 December 2026.
- **PostgreSQL documentation, "Materialized Views", "REFRESH
  MATERIALIZED VIEW", "ALTER MATERIALIZED VIEW", "Row Security Policies"
  and "CREATE POLICY"** — results kept like a table, reads often much
  faster, data not always current; a refresh replaces the contents and,
  without CONCURRENTLY, can block readers; CONCURRENTLY needs a populated
  view and a unique index on column names only that covers all rows; one
  refresh at a time per view. A policy is defined for a table and applies
  once `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` is set; the actions of
  ALTER MATERIALIZED VIEW include no row-security action; table owners
  normally bypass row security unless `FORCE ROW LEVEL SECURITY` is set;
  a view applies the view owner's rights and policies to the tables it
  reads unless it is defined with `security_invoker`.
  https://www.postgresql.org/docs/current/rules-materializedviews.html,
  https://www.postgresql.org/docs/current/sql-refreshmaterializedview.html,
  https://www.postgresql.org/docs/current/sql-altermaterializedview.html,
  https://www.postgresql.org/docs/current/ddl-rowsecurity.html,
  https://www.postgresql.org/docs/current/sql-createpolicy.html
  Cited in: `data-dashboards`. Status: **verified** — the five pages
  were opened on 13 December 2026 (the current release then was
  PostgreSQL 19). The pages do not say whose rights a REFRESH runs
  with, so the skill makes no claim about it.
- **Snowflake documentation, "CREATE MATERIALIZED VIEW"** — the syntax
  takes `[ [ WITH ] ROW ACCESS POLICY <policy_name> ON ( <col_name> ... ) ]`,
  described as the row access policy to set on the materialized view;
  used to scope the PostgreSQL rule that row-level security does not
  cover a materialized view.
  https://docs.snowflake.com/en/sql-reference/sql/create-materialized-view
  Cited in: `data-dashboards`. Status: **verified** — opened on
  14 December 2026. The limitations section it links to was not opened.
- **Prometheus documentation, "Histograms and summaries"** — quantiles
  from a summary cannot be aggregated and averaging them gives
  statistically nonsensical values; histograms aggregate with
  `histogram_quantile()` while bucket boundaries do not change.
  https://prometheus.io/docs/practices/histograms/
  Cited in: `data-dashboards`. Status: **verified** — opened on
  13 December 2026.
- **data.europa.eu data visualisation guide, "Starting bars at zero"** —
  when the scale does not start at zero, bar lengths are no longer
  proportional to the values.
  https://data.europa.eu/apps/data-visualisation-guide/starting-bars-at-zero
  Cited in: `data-dashboards`. Status: **verified** — opened on
  13 December 2026.
- **Hugging Face Hub environment variables** — `HF_HUB_OFFLINE` and
  `HF_HUB_DISABLE_TELEMETRY`.
  https://github.com/huggingface/huggingface_hub/blob/main/docs/source/en/package_reference/environment_variables.md
  Cited in: `air-gapped-deployment`. Status: **verified** — the link
  returned HTTP 200 on 2026-12-06.
- **vLLM documentation, Usage Stats Collection** —
  https://docs.vllm.ai/en/stable/usage/usage_stats.html — usage stats are
  switched off with `VLLM_NO_USAGE_STATS` or `DO_NOT_TRACK`. Cited in:
  `air-gapped-deployment`. Status: **verified** — page read 2026-12-06.
- **Qdrant documentation, Usage statistics** —
  https://qdrant.tech/documentation/ops-configuration/usage-statistics/
  (the old /documentation/guides/usage-statistics/ URL redirects here) —
  the self-hosted open-source image collects anonymized usage statistics
  by default; turn them off with the `QDRANT__TELEMETRY_DISABLED`
  environment variable, the `telemetry_disabled` config option or the
  `--disable-telemetry` CLI option. Cited in: `air-gapped-deployment`
  (SKILL.md, Call-home paths to close). Status: **verified** — page read
  2026-12-06.
- **Ollama, importing a model** (GGUF and Modelfile) —
  https://github.com/ollama/ollama/blob/main/docs/import.mdx Cited in:
  `air-gapped-deployment`. Status: **verified** — the link returned HTTP
  200 on 2026-12-06.
- **Ollama documentation** — https://github.com/ollama/ollama — the
  server binds to 127.0.0.1:11434 by default, changed by `OLLAMA_HOST`.
  Cited in: `vibecode-security`. Status: **verified** — the link returned
  HTTP 200 and the default bind was checked against the Ollama docs on
  2026-12-06.
- **Claude Agent SDK documentation** — code.claude.com/docs/en/agent-sdk —
  Python `claude-agent-sdk`, TypeScript `@anthropic-ai/claude-agent-sdk`,
  the Claude Code harness as a library. Cited in: `agent-frameworks`.
  Status: **as cited in the skill — not independently verified** — checked
  against current docs on 2026-12-06; the page itself was not fetched.
- **Claude Opus 5.5 migration guide, Claude Platform docs** —
  https://platform.claude.com/docs/en/models/opus-5-5/migration-guide —
  "Omit `temperature`, `top_p`, and `top_k`"; effort is the only request
  parameter that controls thinking depth (levels `low` to `max`, default
  `medium`), and every request runs with adaptive thinking; "If you were
  using `temperature = 0` for determinism, note that it never guaranteed
  identical outputs on prior models." The source for recording the
  generation settings as sent and for replays not being deterministic.
  Cited in: `product-ai-architecture` (SKILL.md, Make traces replayable).
  Status: **verified** — read on 2026-12-06. Whether the Messages API has
  a `seed` parameter was not checked; the skill does not claim it.
- **Claude Managed Agents (beta), Claude Platform documentation** — hosted
  loop and per-session sandbox, versioned agents, sessions, permission
  policies, vaults, outcomes, scheduled deployments; beta, billed by
  session runtime, not ZDR or HIPAA eligible; beta on the Claude API,
  Amazon Bedrock, Claude Platform on AWS and Claude Models on Google
  Cloud (Anthropic managed); not on Vertex AI or Microsoft Foundry; off
  the Claude API some features and session behaviour differ.
  https://platform.claude.com/docs/en/managed-agents/overview
  Cited in: `agent-frameworks`
  (references/frameworks/claude-managed-agents.md). Status: **verified**
  — the overview's API support table and eligibility notes read on
  2026-12-06.
- **Vercel AI SDK documentation, agents** — ai-sdk.dev/docs/agents
  (building agents, loop control): `ToolLoopAgent`, and the default stop
  after 20 steps (`stopWhen: isStepCount(20)`). Cited in:
  `agent-frameworks`. Status: **as cited in the skill — not independently
  verified** — checked against current docs on 2026-12-06; the page itself
  was not fetched.
- **Claude Code MCP documentation ("Scale with MCP Tool Search") and the
  Agent SDK tool-search page** — code.claude.com/docs/en/mcp and
  code.claude.com/docs/en/agent-sdk/tool-search — `ENABLE_TOOL_SEARCH`
  unset, true, auto, auto:N or false. Cited in: `mcp-code-mode`,
  `agent-frameworks`. Status: **as cited in the skill — not independently
  verified** — checked against current docs on 2026-12-06; the pages
  themselves were not fetched.
- **Claude API tool search tool and programmatic tool calling** —
  `tool_search_tool_regex_20251119`, `tool_search_tool_bm25_20251119`,
  `defer_loading`; programmatic tool calling cannot call tools provided
  by the MCP connector (nor the computer-use and browser-use toolsets);
  custom client tools (including ones wrapping MCP servers) can be called
  programmatically once marked with `allowed_callers`; not ZDR-eligible.
  Programmatic tool calling, Tool restrictions:
  https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling
  Cited in: `mcp-code-mode`. Status: **verified** for the programmatic
  tool calling points — page read on 2026-12-06; the tool search names
  are **as cited in the skill — not independently verified**, checked on
  2026-12-06 with no link given.
- **TRL GRPO documentation (Hugging Face)** — GRPO's advantage is
  (r_i - mean(r)) / std(r) within the group. Cited in:
  `prompt-compilation-and-post-training` (references/evidence.md).
  Status: **as cited in the skill — not independently verified** — no
  link given; checked against the TRL docs on 2026-12-06.
- **FacebookAI/roberta-large-mnli model config (Hugging Face)** —
  https://huggingface.co/FacebookAI/roberta-large-mnli/raw/main/config.json
  — `id2label` is `{"0": "CONTRADICTION", "1": "NEUTRAL", "2":
  "ENTAILMENT"}`, so the model names its entailment label, as rag-eval.py
  requires for `--nli-model`. Cited in: `rag-quality` (SKILL.md, Evaluate
  with committed numbers, NLI hook). Status: **verified** — config read
  on 2026-12-06.
- **PyMuPDF documentation** — `Page.get_text("dict")` returns blocks with
  `bbox` (x0, y0, x1, y1) in points. Cited in:
  `document-ingestion-and-ocr`. Status: **as cited in the skill — not
  independently verified** — no link given; checked against the PyMuPDF
  docs on 2026-12-06.
- **Tesseract documentation, Command-Line Usage** — TSV output with
  `left, top, width, height, conf` per word, conf 0 to 100 and -1 on
  non-word rows. Cited in: `document-ingestion-and-ocr`. Status: **as
  cited in the skill — not independently verified** — no link given;
  checked against the Tesseract docs on 2026-12-06.
- **OpenTelemetry Collector contrib** —
  https://github.com/open-telemetry/opentelemetry-collector-contrib — the
  tail_sampling processor (`status_code` and `probabilistic` policies,
  `decision_wait`) and the redaction processor (`allowed_keys`,
  fail-closed, `allow_all_keys`). The redaction processor source
  (https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/processor/redactionprocessor/processor.go)
  applies `allowed_keys` to resource, scope, span and span-event
  attributes on every span in its pipeline, not only GenAI spans. Cited
  in: `otel-genai-tracing`. Status: **verified** — the link returned
  HTTP 200 and the processor options were checked against the docs on
  2026-12-06; the source file was read the same day.
- **OpenTelemetry specification, Tracing SDK and Resource SDK** —
  https://github.com/open-telemetry/opentelemetry-specification/blob/main/specification/trace/sdk.md
  ("The default sampler is `ParentBased(root=AlwaysOn)`"; on `DROP`,
  `IsRecording` is false and the span is not recorded) and
  https://github.com/open-telemetry/opentelemetry-specification/blob/main/specification/resource/sdk.md
  ("A Resource is an immutable representation of the observed entity",
  associated with the TracerProvider when it is created). The source for
  leaving the SDK sampler at its parent-based always-on default when a
  tail sampler keeps errors, and for using a resource attribute for the
  tenant only when one process serves one tenant. Cited in:
  `otel-genai-tracing` (SKILL.md, Sampling; references/attributes.md).
  Status: **verified** — both pages read on 2026-12-06.
- **OpenTelemetry Python and JavaScript SDKs** — a SpanProcessor's
  on_end (onEnd) receives a read-only ReadableSpan. Cited in:
  `otel-genai-tracing`. Status: **as cited in the skill — not
  independently verified** — no link given; checked against the SDK docs
  on 2026-12-06.
- **Resilience4j defaults** — the circuit-breaker defaults. Cited in:
  `system-design-fundamentals`. Status: **as cited in the skill — not
  independently verified** — taken from search results, not the library's
  own docs page.
- **AWS Architecture Blog, exponential backoff and jitter** — Cited in:
  `system-design-fundamentals`. Status: **as cited in the skill — not
  independently verified** — summarised from a secondary source, not
  opened directly.
- **curl documentation and source** — how curl reads its options and
  URLs, which the pre-tool guard's host check follows.
  https://raw.githubusercontent.com/curl/curl/master/docs/cmdline-opts/_OPTIONS.md
  (a short option's value "with or without a space between it and its
  value"; a long option ending in `=` takes the text on its right, added
  in 8.16.0),
  https://raw.githubusercontent.com/curl/curl/master/src/tool_getparam.c
  (long options are looked up by exact name with bsearch; the `no-` and
  `expand-` prefixes),
  https://raw.githubusercontent.com/curl/curl/master/docs/cmdline-opts/proxy.md
  ("Long: proxy", "Short: x"),
  https://raw.githubusercontent.com/curl/curl/master/docs/cmdline-opts/config.md
  (the default config file under `CURL_HOME`, `XDG_CONFIG_HOME` or
  `HOME`, and on Windows `USERPROFILE` and `APPDATA`),
  https://raw.githubusercontent.com/curl/curl/master/docs/cmdline-opts/_ENVIRONMENT.md
  (`[url-protocol]_PROXY`, `ALL_PROXY`, `NO_PROXY`),
  https://raw.githubusercontent.com/curl/curl/master/docs/URL-SYNTAX.md
  ("curl allows one, two or three slashes after the colon"; on Windows a
  `file://` URL "*might* be converted into a network access" over SMB),
  https://raw.githubusercontent.com/curl/curl/master/docs/cmdline-opts/_GLOBBING.md
  (lists within braces) and
  https://raw.githubusercontent.com/curl/curl/master/lib/urlapi.c
  (hosts are percent-decoded; `ipv4_normalize` reads numeric forms such
  as `16843009`). Cited in: `agent-harness-safety`
  (references/pre-tool-guard.md). Status: **verified** — each file opened
  on 6 December 2026 and the lines above found there.
- **GNU Wget manual, Wget source and glibc getopt** —
  https://www.gnu.org/software/wget/manual/wget.html ("Since Wget uses
  GNU getopt to process command-line arguments, every option has a long
  form along with the short one"; `--config`, `-e`, `WGETRC`, the proxy
  variables; wgetrc "commands are case-, underscore- and
  minus-insensitive"),
  https://raw.githubusercontent.com/mirror/wget/master/src/main.c (the
  options `print_help` shows with a value) and
  https://sourceware.org/glibc/manual/latest/html_node/Getopt-Long-Options.html
  ("The option name may be abbreviated as long as the abbreviation is
  unique"). The source for how the pre-tool guard reads wget options and
  prefixes. Cited in: `agent-harness-safety`
  (references/pre-tool-guard.md). Status: **verified** — each page opened
  on 6 December 2026 and the lines above found there.
- **Microsoft PowerShell and Windows commands documentation** — how
  PowerShell and cmd read the text the pre-tool guard judges, and the
  Windows downloaders it checks. PowerShell (pages open at version 7.6):
  https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_quoting_rules
  (smart quotes are read "as normal quotation marks"),
  https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_special_characters
  ("Escape sequences are only interpreted when contained in double-quoted
  (`"`) strings"),
  https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_assignment_operators
  (compound and chained assignment),
  https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/start-process
  (the aliases `saps` and `start`; `-ArgumentList` elements joined
  "separated by a single space"),
  https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/invoke-webrequest
  and
  https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/invoke-restmethod
  (the parameters that take a value, and their aliases),
  https://learn.microsoft.com/en-us/powershell/scripting/learn/shell/using-aliases
  (the "Compatibility aliases in Windows" table for `Copy-Item`,
  `Move-Item`, `Remove-Item`, `Rename-Item` and `New-Item`) and
  https://learn.microsoft.com/en-us/powershell/module/bitstransfer/start-bitstransfer
  (`-Source` at position 0, `-Destination` at position 1, `-ProxyList`,
  `-NotifyCmdLine`). Windows commands:
  https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/cmd
  (`/c` "Carries out the command specified by <string> and then exits";
  the characters that need quotes),
  https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/rename
  ("This command is the same as the ren command"),
  https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/bitsadmin-transfer
  (remote and local file name pairs after the job name) and
  https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/certutil
  (`-URLCache`). Cited in: `agent-harness-safety`
  (references/pre-tool-guard.md). Status: **verified** — each page opened
  on 6 December 2026 and the lines above found there.

- **OAuth Workload Authorization Grant, IETF Internet-Draft
  draft-carleton-workload-authz-grant-02** — P. Carleton (Anthropic,
  editor), N. Steele, A. Parecki, A. Schwenkschuster and B. Campbell,
  2 November 2026, expires 6 May 2027,
  https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02.
  The source for the grant flow, the `typ` header `oauth-wag+jwt`, the
  grant-profile and token-type URNs, and the open `jti` replay issue (§9).
  Cited in: `workload-authorization-grants`. Status: **verified** — -02
  read on 9 December 2026. That the -02 additions were open issues in -01
  is taken from the research brief; -01
  (https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-01)
  was not compared line by line.
- **Anthropic article on Workload Authorization Grants** —
  https://claude.com/resources/articles/workload-authorization-grant,
  8 December 2026. The source for availability (public beta in Claude Tag,
  private beta in Claude Managed Agents by request at
  https://claude.com/form/workload-authorization-grants) and the named
  adopters. Cited in: `workload-authorization-grants`. Status:
  **verified** — article and form URL opened on 9 December 2026.
- **Claude Managed Agents documentation** — "Accept workload
  authorization grants",
  https://platform.claude.com/docs/en/managed-agents/accept-workload-authorization-grants
  (metadata, the ten checks, no refresh token); "Workload authorization
  grants",
  https://platform.claude.com/docs/en/managed-agents/workload-authorization-grants
  (the `wag` vault credential); "Vaults",
  https://platform.claude.com/docs/en/managed-agents/vaults (the three
  credential types); "Overview",
  https://platform.claude.com/docs/en/managed-agents/overview (the
  `managed-agents-2026-04-01` beta header). Cited in:
  `workload-authorization-grants`. Status: **verified** — each page opened
  on 9 December 2026.
- **Claude Tag federated access documentation** — token reference,
  https://claude.com/docs/claude-tag/admins/federated-access/token-reference,
  and authorization server,
  https://claude.com/docs/claude-tag/admins/federated-access/authorization-server.
  The source for the Tag token claims and the gateway and
  authorization-server flows with their replay windows. Cited in:
  `workload-authorization-grants` (references/claude-tag.md). Status:
  **verified** — both pages opened on 9 December 2026; no publication date
  was found on them.
- **"Unhobbling agent harnesses"** — Lance Martin, claude.dev blog,
  8 December 2026, https://claude.dev/blog/unhobbling-agent-harnesses/.
  The source for the nine anti-patterns and their families, the figures,
  the three benchmark caveats, the audit commands and the guardrails to
  keep. Cited in: `unhobbling-agent-harnesses`. Status: **verified** —
  article read on 9 December 2026. The audit commands were not run.
- **claude-api skill audits, anthropics/skills** —
  https://github.com/anthropics/skills/blob/main/skills/claude-api/shared/harness-audit.md
  and
  https://github.com/anthropics/skills/blob/main/skills/claude-api/shared/prompt-audit.md.
  The source for what `/claude-api harness-audit` and `/claude-api
  prompt-audit` read, and the prompt audit's "Every token earns its place"
  framing. Cited in: `unhobbling-agent-harnesses`. Status: **verified** —
  both files opened on 9 December 2026.
- **OWASP Top 10 for LLM Applications 2025, LLM02:2025 Sensitive
  Information Disclosure and LLM08:2025 Vector and Embedding Weaknesses** —
  https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/
  and https://genai.owasp.org/llmrisk/llm082025-vector-and-embedding-weaknesses/
  — least-privilege access to data (LLM02); unauthorized access and data
  leakage, cross-context leaks in multi-tenant vector stores, embedding
  inversion, permission-aware vector stores, partitioned datasets and
  immutable retrieval logs (LLM08). Cited in: `permission-aware-retrieval`
  (SKILL.md, references/leakage-channels.md). Status: **verified** — both
  pages opened on 13 December 2026.
- **Microsoft Learn, Document-Level Access Control and Security Filter
  Pattern, Foundry IQ (Azure AI Search)** —
  https://learn.microsoft.com/en-us/azure/search/search-document-level-access-overview
  and
  https://learn.microsoft.com/en-us/azure/search/search-security-trimming-for-azure-search
  — permission metadata on every chunk, permission fields filled only by
  the connector, the `x-ms-query-source-authorization` header, roughly
  daily ADLS ACL refresh with no immediate revocation, `search.in` security
  filters with a cap on values per call, filters that leave BM25 statistics
  unchanged, no autocomplete or suggest on Purview-label indexes. Cited in:
  `permission-aware-retrieval` (SKILL.md, references/acl-indexing-and-sync.md,
  references/query-enforcement.md, references/leakage-channels.md).
  Status: **verified** — both pages opened on 13 December 2026 (updated
  26 November and 8 December 2026).
- **Elastic documentation, Controlling access at the document and field
  level, and Filter approximate kNN results** —
  https://www.elastic.co/docs/deploy-manage/users-roles/cluster-or-deployment-auth/controlling-access-at-document-field-level
  and https://www.elastic.co/docs/solutions/search/vector/knn/filtered-knn-search
  — role queries templated over `_user`; DLS leaves the index statistics
  used for scoring unchanged, aggregations can still reveal the whole
  index, suggesters are ignored; a filter inside the kNN clause returns k
  matches while a post-filter can return fewer than k. Cited in:
  `permission-aware-retrieval` (references/query-enforcement.md,
  references/leakage-channels.md). Status: **verified** — both pages opened
  on 13 December 2026.
- **OpenSearch documentation, Document-level security** —
  https://docs.opensearch.org/latest/security/access-control/document-level-security/
  — role DLS queries with `${user.name}` and `${user.roles}` substitution.
  Cited in: `permission-aware-retrieval` (references/query-enforcement.md).
  Status: **verified** — page opened on 13 December 2026.
- **PostgreSQL documentation, Row Security Policies** —
  https://www.postgresql.org/docs/current/ddl-rowsecurity.html — default
  deny when RLS is on and no policy exists; superusers, BYPASSRLS roles and
  table owners without FORCE ROW LEVEL SECURITY bypass it. Cited in:
  `permission-aware-retrieval` (references/query-enforcement.md) and
  `data-dashboards` (SKILL.md, references/charts-access-performance.md).
  Status: **verified** — page (PostgreSQL 19) opened on 13 December 2026.
- **Qdrant documentation, Configure Multitenancy** —
  https://qdrant.tech/documentation/guides/multitenancy/ — one collection
  partitioned by a payload field with an `is_tenant` keyword index;
  separate collections only for a few tenants that need strict isolation.
  Cited in: `permission-aware-retrieval` (references/query-enforcement.md).
  Status: **verified** — page opened on 13 December 2026.
- **Pinecone documentation, Implement multitenancy** —
  https://docs.pinecone.io/guides/index-data/implement-multitenancy — one
  namespace per tenant; every read and write targets one namespace;
  metadata filters scan the whole namespace; avoid filters on large lists
  of user ids. Cited in: `permission-aware-retrieval`
  (references/query-enforcement.md, references/acl-indexing-and-sync.md).
  Status: **verified** — page opened on 13 December 2026.
- **OpenFGA documentation, Search with permissions** —
  https://openfga.dev/docs/interacting/search-with-permissions — three
  ways to combine search with authorization: search then check, a local
  index from the changes feed, or list object ids then search. Cited in:
  `permission-aware-retrieval` (references/query-enforcement.md,
  references/acl-indexing-and-sync.md). Status: **verified** — page opened
  on 13 December 2026. A reference only; no code was copied.
- **SpiceDB documentation, Consistency** —
  https://authzed.com/docs/spicedb/concepts/consistency — the four
  consistency levels, ZedTokens and the "new enemy" problem. Cited in:
  `permission-aware-retrieval` (references/acl-indexing-and-sync.md).
  Status: **verified** — page opened on 13 December 2026. A reference
  only; no code was copied.
- **NIST SP 800-162, Guide to Attribute Based Access Control (ABAC)
  Definition and Considerations** — Hu, Ferraiolo, Kuhn and colleagues,
  January 2014, updated 2 August 2019
  (https://csrc.nist.gov/publications/detail/sp/800-162/final). Cited in:
  `permission-aware-retrieval` (references/acl-indexing-and-sync.md).
  Status: **verified** — publication page opened on 13 December 2026
  (final, no newer revision listed); the PDF was not read.
- **Microsoft GraphRAG documentation** — https://microsoft.github.io/graphrag/
  and the package page https://pypi.org/project/graphrag/ (version 3.3.0
  of 8 October 2026, MIT licence). Pages read: the home page (index steps,
  query modes), index/default_dataflow (merging by title and type, claim
  extraction off by default, FastGraphRAG), index/outputs (tables and
  fields, the default entity types organization, person, geo and event,
  `period` and `size` for incremental merges), index/methods (FastGraphRAG;
  graph extraction estimated at roughly 75% of indexing cost), query/local_search,
  query/global_search, query/drift_search, config/yaml (`max_gleanings`,
  `cluster_graph` keys, `dynamic_search_*` keys) and cli (the `update`
  command and its output folder, `query --method local|global|drift|basic`,
  `prompt-tune`). The package page warns that indexing can be expensive.
  Source files read in the microsoft/graphrag repository (main branch,
  MIT licence), folder packages/graphrag/graphrag/index:
  operations/extract_graph/graph_extractor.py (the gleaning loop: the
  first follow-up unasked, a Y or N check before each later one),
  workflows/create_communities.py (`id` a new UUID, `community`,
  `parent` and `children` integers, `entity_ids` from `entities.id`) and
  workflows/generate_text_embeddings.py (text unit text, entity title and
  description, community report full content). Also read, in
  packages/graphrag/graphrag, for how
  answers and reports cite records: prompts/query (local, global map,
  basic and DRIFT search: `[Data: Sources (..), Reports (..)]`, at most
  five ids and `+more`), prompts/index/community_report.py,
  query/indexer_adapters.py and query/input/loaders/dfs.py (short ids:
  `community` for reports, `human_readable_id` for entities,
  relationships and claims, the row index for text units),
  query/context_builder/source_context.py and community_context.py,
  query/structured_search/base.py (`context_data`),
  data_model/schemas.py, and
  index/operations/summarize_communities/build_mixed_context.py (a
  context too long is replaced by sub-community reports).
  Cited in: `graphrag-knowledge-graph`. Status: **verified** — every page
  and file named here read on 13 December 2026, the files added for
  citations on 14 December 2026; the config page gives no
  default values, so the skill quotes none. No code is copied.
- **Moving to GraphRAG 1.0 – Streamlining ergonomics for developers and
  users** — Nathan Evans, Alonso Guevara Fernández and Joshua Bradley,
  Microsoft Research blog, 16 December 2024,
  https://www.microsoft.com/en-us/research/blog/moving-to-graphrag-1-0-streamlining-ergonomics-for-developers-and-users/.
  The source for the `update` command computing the delta between an
  index and new content, the model-call cache on re-index, and LanceDB as
  the default local vector store at 1.0. Cited in:
  `graphrag-knowledge-graph` (references/build-and-update.md). Status:
  **verified** — post read on 13 December 2026; it does not say how
  deletions are handled, and the skill says so.
- **LazyGraphRAG: Setting a new standard for quality and cost** — Darren
  Edge, Ha Trinh and Jonathan Larson, Microsoft Research blog, 25
  November 2024,
  https://www.microsoft.com/en-us/research/blog/lazygraphrag-setting-a-new-standard-for-quality-and-cost/.
  The source for query-time deferral of model calls, the concept graph
  from noun phrases, the relevance test budget, and the figures the skill
  quotes as vendor self-eval: indexing cost identical to vector RAG and
  0.1% of full GraphRAG (vendor self-eval), comparable quality to global
  search at more than 700 times lower query cost (vendor self-eval), on
  5,590 AP news articles and 100 synthetic queries. Cited in:
  `graphrag-knowledge-graph`
  (references/build-and-update.md, references/search-and-eval.md).
  Status: **verified** — post read on 13 December 2026, editor's note of
  6 June 2025 included; no independent replication was found.
- **BenchmarkQED: Automated benchmarking of RAG systems** — Darren Edge,
  Ha Trinh, Andres Morales Esquivel and Jonathan Larson, Microsoft
  Research blog, 5 June 2025,
  https://www.microsoft.com/en-us/research/blog/benchmarkqed-automated-benchmarking-of-rag-systems/.
  The source for AutoQ's local and global, data- and activity-driven
  query classes, AutoE's pairwise judging in counterbalanced order with
  win, tie and loss scores, assertions as answer checks, and the
  1,397-article, 200-query comparison quoted as vendor self-eval. Cited
  in: `graphrag-knowledge-graph` (references/search-and-eval.md).
  Status: **verified** — post read on 13 December 2026; the post names no
  software licence, and the skill links no code.
- **Neo4j GraphRAG for Python, knowledge graph builder user guide** —
  https://neo4j.com/docs/neo4j-graphrag-python/current/user_guide_kg_builder.html.
  The source for the lexical graph (Document and Chunk nodes, entities
  linked to the chunk they came from), the exact-match, RapidFuzz fuzzy
  and spaCy semantic entity resolvers, and the experimental label. Cited
  in: `graphrag-knowledge-graph` (references/build-and-update.md).
  Status: **verified** — page read on 13 December 2026; it shows no
  package version and no resolver thresholds, and it names the
  chunk-to-document relationship two ways, so the skill names neither.
- **Apache AGE** — https://age.apache.org/, a graph database extension
  for PostgreSQL with Cypher-like queries; the page states PostgreSQL 16
  compatibility. Cited in: `graphrag-knowledge-graph`
  (SKILL.md, references/build-and-update.md). Status: **verified** — page
  read on 13 December 2026; it states no licence, and the skill gives no
  install command.
- **graspologic, partition reference (`hierarchical_leiden`)** —
  https://graspologic-org.github.io/graspologic/reference/reference/partition.html,
  the documentation of the hierarchical Leiden that GraphRAG runs through
  `graspologic_native` (graphs/hierarchical_leiden.py in
  microsoft/graphrag). The source for a cluster being split again only
  when its membership reaches `max_cluster_size`, so a smaller community
  has no children and its entities no community at deeper levels.
  Licence: MIT (https://github.com/graspologic-org/graspologic). Cited
  in: `graphrag-knowledge-graph` (SKILL.md). Status: **verified** — page
  and repository read on 14 December 2026; GraphRAG's own wrapper has no
  docstring on `max_cluster_size`, so its meaning is taken from this
  page. No code is copied.
- **Unicode Character Database, DerivedCoreProperties.txt (Unicode
  18.0.0)** — https://www.unicode.org/Public/UCD/latest/ucd/DerivedCoreProperties.txt.
  The source for the Default_Ignorable_Code_Point ranges (4,174 code
  points) that `scripts/graph-rag-check.py` prints as escapes in text
  output, beside the Cc, Cf, Zl and Zp categories. Cited in:
  `graphrag-knowledge-graph` (scripts/graph-rag-check.py,
  references/export-format.md). Status: **verified** — the
  Default_Ignorable_Code_Point section read on 14 December 2026 (file
  dated 7 August 2026); the script's ranges match 4,174 code points
  under Python 3.12. No data file is copied.
- **Anthropic, "Building effective agents"** — Erik S. and Barry Zhang,
  19 December 2024. Link:
  https://www.anthropic.com/engineering/building-effective-agents. The
  workflow and agent definitions, the advice to find the simplest
  solution, the five workflow patterns with their "when to use" tests,
  the gate in prompt chaining, and stopping conditions such as a maximum
  number of iterations. Cited in: `agent-workflow-orchestration`
  (SKILL.md, references/patterns.md). Status: **verified** — page read on
  13 December 2026; the page itself notes that the tooling it describes
  has changed since 2024.
- **Temporal documentation: retry policies, activity timeouts, workflow
  definition, approval pattern** — Links:
  https://docs.temporal.io/encyclopedia/retry-policies,
  https://docs.temporal.io/encyclopedia/detecting-activity-failures,
  https://docs.temporal.io/workflow-definition,
  https://docs.temporal.io/design-patterns/approval. Activity retry
  defaults (1 second, coefficient 2.0, maximum interval 100 times the
  initial one, unlimited attempts), no workflow retry by default,
  Start-To-Close or Schedule-To-Close required, activity code not stopped
  on a timeout, determinism and replay with LLM calls in activities,
  Worker Versioning recommended and patching, a Signal with a timed wait
  for approvals. Cited in: `agent-workflow-orchestration` (SKILL.md,
  references/durable-execution.md, references/engines.md). Status:
  **verified** — the four pages read on 13 December 2026; the retry page
  does not mention jitter.
- **Temporal SDK documentation: replay-safe workflow APIs and Reset** —
  Links: https://docs.temporal.io/develop/python/workflows/basics,
  https://python.temporal.io/temporalio.workflow._context.html,
  https://docs.temporal.io/develop/java/workflows/basics,
  https://docs.temporal.io/workflow-execution/event. `workflow.now()` in
  place of `datetime.now()` (the time of the last Workflow Task,
  consistent across replays), `workflow.uuid4()` in place of
  `uuid.uuid4()` ("a deterministically-seeded v4 UUID"),
  `Workflow.currentTimeMillis()` and `Workflow.randomUUID()` as the Java
  SDK's replay-safe replacements, and a Reset that creates a new Workflow
  Execution with the same Workflow ID. Cited in:
  `agent-workflow-orchestration` (SKILL.md, references/workflow-spec.md,
  references/durable-execution.md). Status: **verified** — the four pages
  read on 14 December 2026; the Java page presents `Workflow.randomUUID()`
  among "replay-safe alternatives" without calling it deterministic by
  name, and the Reset section does not mention the Run ID.
- **LangGraph documentation: interrupts and checkpointers** — Links:
  https://docs.langchain.com/oss/python/langgraph/interrupts,
  https://docs.langchain.com/oss/python/langgraph/checkpointers.
  `interrupt()` with a checkpointer and thread id, `Command(resume=...)`,
  the node restarting from its start, side effects before an interrupt
  made idempotent, no bare try/except around it, an indefinite wait; the
  `exit`, `async` and `sync` durability modes; Postgres and MongoDB
  checkpointers for production, SQLite and in-memory for experiments.
  Cited in: `agent-workflow-orchestration` (SKILL.md,
  references/durable-execution.md, references/engines.md). Status:
  **verified** — both pages read on 13 December 2026; the
  durable-execution page now opens as a persistence overview and was not
  used.
- **AWS Builders' Library, "Timeouts, retries, and backoff with
  jitter"** — 2019. Link:
  https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter
  (the old aws.amazon.com/builders-library address redirects there).
  Retries are selfish, retry at a single point in the stack, jitter
  spreads retries in time, timeouts from a downstream latency percentile,
  side effects safe to retry only with idempotency. Cited in:
  `agent-workflow-orchestration` (SKILL.md,
  references/durable-execution.md). Status: **verified** — page read on
  13 December 2026; the skill quotes none of its figures.
- **AWS Step Functions Developer Guide: error handling, integration
  patterns, Inline Map, workflow types** — Links:
  https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html,
  https://docs.aws.amazon.com/step-functions/latest/dg/connect-to-resource.html,
  https://docs.aws.amazon.com/step-functions/latest/dg/state-map-inline.html,
  https://docs.aws.amazon.com/step-functions/latest/dg/choosing-workflow-type.html,
  https://docs.aws.amazon.com/step-functions/latest/apireference/API_StartExecution.html.
  Retrier fields and defaults (`JitterStrategy` NONE by default,
  `MaxAttempts` 0 never retried), `Catch`, task-token waits up to the
  one-year quota with `HeartbeatSeconds`, `MaxConcurrency` 0 meaning no
  limit and 40 inline iterations, Standard exactly-once up to one year,
  Express up to five minutes, `StartExecution` idempotent by name for
  Standard (a name free again 90 days after its execution closes). Cited
  in: `agent-workflow-orchestration` (SKILL.md,
  references/durable-execution.md, references/engines.md). Status:
  **verified** — the five pages read on 13 December 2026.
- **AWS documentation: Step Functions redrive, SQS dead-letter queues**
  — Links:
  https://docs.aws.amazon.com/step-functions/latest/dg/redrive-executions.html,
  https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html,
  https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/dead-letter-queues-alarms-cloudwatch.html.
  A redrive continues a failed Standard Workflow execution from the
  failed step with the same input, state machine definition and
  execution ARN, within 14 days of its close, and resets retry counts to
  0; a standard queue keeps a message's original enqueue time when it
  moves it to a dead-letter queue, so the dead-letter queue's retention
  should be longer than the source's; a CloudWatch alarm on
  `ApproximateNumberOfMessagesVisible` watches the dead-letter queue.
  Cited in: `agent-workflow-orchestration`
  (references/durable-execution.md). Status: **verified** — the three
  pages read on 14 December 2026.
- **Inngest documentation: error handling, step.waitForEvent, how
  functions are executed** — Links:
  https://www.inngest.com/docs/guides/error-handling,
  https://www.inngest.com/docs/reference/functions/step-wait-for-event,
  https://www.inngest.com/docs/learn/how-functions-are-executed,
  https://www.inngest.com/docs/reference/functions/create,
  https://www.inngest.com/docs/guides/concurrency. Four
  retries after the first attempt, a retry counter per step,
  `NonRetriableError`, `onFailure`, a wait that returns null on timeout,
  memoized steps and code outside a step running again on replay, the
  `idempotency` key expression that keeps an event from triggering a
  function more than once in 24 hours, and a concurrency `key` that
  applies the limit to each evaluated value. Cited in:
  `agent-workflow-orchestration` (SKILL.md,
  references/durable-execution.md, references/engines.md). Status:
  **verified** — the five pages read on 13 December 2026.
- **Hatchet documentation: durable execution, retry policies, timeouts,
  concurrency** — Links: https://docs.hatchet.run/home/durable-execution,
  https://docs.hatchet.run/home/retry-policies,
  https://docs.hatchet.run/home/timeouts,
  https://docs.hatchet.run/home/concurrency. Durable tasks with an event
  log, `retries` defaulting to 0 with backoff settings,
  `NonRetryableError`, scheduling and execution timeouts with their
  defaults, concurrency keyed by a CEL expression with `max_runs`. Cited
  in: `agent-workflow-orchestration` (SKILL.md,
  references/durable-execution.md, references/engines.md). Status:
  **verified** — the four pages read on 13 December 2026.
- **Prefect documentation: retries, pause and resume, write and run
  workflows** — Links:
  https://www.prefect.io/docs/v3/how-to-guides/workflows/retries,
  https://www.prefect.io/docs/v3/develop/pause-resume,
  https://www.prefect.io/docs/v3/how-to-guides/workflows/write-and-run.
  `retries`, `retry_delay_seconds`, `exponential_backoff`,
  `retry_jitter_factor`, `retry_condition_fn`, pausing or suspending a
  run for input, `timeout_seconds` on tasks and flows, and the note that
  for sync tasks on `ThreadPoolTaskRunner` (the default) the timeout
  cannot interrupt blocking operations. Cited in:
  `agent-workflow-orchestration` (references/durable-execution.md,
  references/engines.md). Status: **verified** — the three pages read on
  13 December 2026.
- **DBOS documentation: workflow and step tutorials, architecture,
  contexts reference** — Links:
  https://docs.dbos.dev/python/tutorials/workflow-tutorial,
  https://docs.dbos.dev/python/tutorials/step-tutorial,
  https://docs.dbos.dev/architecture,
  https://docs.dbos.dev/python/reference/contexts. Deterministic
  workflows with non-deterministic work in steps, a workflow id acting
  as an idempotency key, workflow timeouts that cancel children,
  checkpoints in Postgres with no separate orchestration server, step
  retries off by default (`retries_allowed`, `interval_seconds`,
  `max_attempts`, `backoff_rate`), queues with `global_concurrency` and
  `worker_concurrency`, and `DBOS.recv` returning `None` when its
  `timeout_seconds` passes. Cited in: `agent-workflow-orchestration`
  (SKILL.md, references/durable-execution.md, references/engines.md).
  Status: **verified** — the four pages read on 13 December 2026.
- **Restate documentation: sagas, error handling, services** — Links:
  https://docs.restate.dev/guides/sagas,
  https://docs.restate.dev/guides/error-handling,
  https://docs.restate.dev/foundations/services. Compensations run in
  reverse order after a `TerminalError` and made idempotent, retries with
  exponential backoff, `maxRetryAttempts` and `maxRetryDuration` on a
  `run` block, pausing or killing an exhausted invocation, `.orTimeout`
  on awakeables, and Virtual Objects with keyed state where at most one
  handler with write access runs per object key. Cited in:
  `agent-workflow-orchestration` (SKILL.md,
  references/durable-execution.md, references/engines.md). Status:
  **verified** — the three pages read on 13 December 2026.
- **Unicode Standard Annex #9: Unicode Bidirectional Algorithm** —
  Unicode 18.0.0, revision 52, 2026-09-01. Link:
  https://www.unicode.org/reports/tr9/. The source for the isolate,
  embedding and mark controls with their code points, rules P2 and P3
  (paragraph direction from the first strong character, skipping
  isolates), W2, W4, W5 and W7 (digits after Arabic and Latin letters,
  one separator between two numbers, terminators beside digits), N1 and
  N2 (neutrals), X8 (a paragraph end closes every control), N0 and BD16
  (bracket pairs: inside a pair EN and AN are treated as R; a 63-entry
  bracket stack), X6 (an override makes the characters inside it R or L),
  X10 (sos and eos from the higher of the two levels at a run's edge),
  and the encouragement to use isolates instead of embeddings in new
  documents.
  Cited in: `voice-interfaces` (references/bidi-display.md,
  scripts/voice_text.py). Status:
  **verified** — read on 13 December 2026 (N0, BD16, X6 and X10 on
  14 December 2026); the bidi classes of single
  characters (slash, no-break space, Arabic punctuation and digits) were
  read from Python's `unicodedata` rather than from the annex.
- **W3C Internationalization: Inline markup and bidirectional text in
  HTML** — Link: https://www.w3.org/International/articles/inline-bidi-markup/.
  The source for `bdi` and `dir="auto"` around inserted text, spillover
  of numbers next to opposite-direction text, embedding controls not
  isolating text, and the isolate controls for places where markup
  cannot be used. Cited in: `voice-interfaces`
  (references/bidi-display.md). Status: **verified** — read on
  13 December 2026; no last-updated date was in the text read.
- **W3C Internationalization: Structural markup and right-to-left text
  in HTML** — Link: https://www.w3.org/International/questions/qa-html-dir.
  The source for `dir="auto"` taking the first strongly typed character
  and not being foolproof. Cited in: `voice-interfaces`
  (references/bidi-display.md). Status: **verified** — read on
  13 December 2026.
- **General Data Protection Regulation, Regulation (EU) 2016/679** —
  Link: https://eur-lex.europa.eu/eli/reg/2016/679/oj. The source for
  the definition of biometric data (Article 4(14)), the prohibition on
  processing it to uniquely identify a person (Article 9(1)) and the
  explicit-consent exception (Article 9(2)(a)). Cited in:
  `voice-interfaces` (references/accessibility-and-privacy.md).
  Status: **verified** — those articles read on 13 December 2026.
- **EDPB Guidelines 02/2021 on virtual voice assistants** — Link:
  https://www.edpb.europa.eu/our-work-tools/our-documents/guidelines/guidelines-022021-virtual-voice-assistants_en.
  Named as further reading; final version adopted 7 July 2021. Cited in:
  `voice-interfaces` (references/accessibility-and-privacy.md). Status:
  **verified** for the title and adoption date only — the EDPB page read
  on 13 December 2026; the guideline text (a PDF) could not be read, and
  the skill draws no rule from it.
- **DLA Piper, Data Protection Laws of the World: Saudi Arabia and United
  Arab Emirates** — Links:
  https://www.dlapiperdataprotection.com/index.html?c=SA&t=law,
  https://www.dlapiperdataprotection.com/?t=law&c=AE. The source for the
  Saudi Personal Data Protection Law (Royal Decree M/19, amended by
  Royal Decree M/148, in force since 14 September 2023, SDAIA as
  regulator, biometric data listed as sensitive) and the UAE's Federal
  Decree-Law No. 45 of 2021 (biometric data within sensitive personal
  data, and its definition of biometric data). Cited in:
  `voice-interfaces` (references/arabic.md).
  Status: **verified** — both pages read on 13 December 2026; they are a
  law firm's summary, and the official texts of either law were not
  opened.
- **W3C Speech Synthesis Markup Language (SSML) Version 1.1** — W3C
  Recommendation, 7 September 2010. Link:
  https://www.w3.org/TR/speech-synthesis11/. The source for the `say-as`,
  `sub`, `phoneme`, `lexicon`, `lookup`, `lang`, `voice`, `emphasis`
  (3.2.2), `break` (3.2.3) and `prosody` (3.2.4) elements, PLS
  as the default lexicon type, and SSML 1.1 not enumerating the `say-as`
  attribute values. Cited in: `voice-interfaces` (SKILL.md, references/tts.md).
  Status: **verified** — read on 13 December 2026 (the first part of the
  page; the elements named were all in it).
- **W3C Note: SSML 1.0 say-as attribute values** — W3C Working Group
  Note, 26 May 2005. Link: https://www.w3.org/TR/ssml-sayas/. The source
  for the `interpret-as` values `date` (with formats such as `mdy`, `dmy`
  and `ymd`), `time`, `telephone`, `characters`, `cardinal` and
  `ordinal`. Cited in: `voice-interfaces` (references/tts.md). Status: **verified** —
  read on 13 December 2026.
- **W3C Pronunciation Lexicon Specification (PLS) Version 1.0** — W3C
  Recommendation, 14 October 2008. Link:
  https://www.w3.org/TR/pronunciation-lexicon/. The source for a lexicon
  format shared by ASR and TTS engines, with `lexeme`, `grapheme`,
  `phoneme` and `alias`. Cited in: `voice-interfaces` (SKILL.md, references/tts.md).
  Status: **verified** — read on 13 December 2026.
- **WCAG 2.2 (W3C), success criteria 1.2.2 Captions (Prerecorded), 1.2.4
  Captions (Live) and 2.2.1 Timing Adjustable** — Links:
  https://www.w3.org/TR/WCAG22/ and
  https://www.w3.org/WAI/WCAG22/Understanding/timing-adjustable.html.
  1.2.2 (Level A): captions for all prerecorded audio content in
  synchronized media; 1.2.4 (Level AA): captions for all live audio
  content in synchronized media; 2.2.1 (Level A): a time limit set by the
  content can be turned off, adjusted or extended. Cited in: `voice-interfaces`
  (references/accessibility-and-privacy.md). Status: **verified** — the
  Recommendation (version dated 12 December 2024) and the Understanding
  page read on 13 December 2026; applying 2.2.1 to voice timeouts is the
  skill's analogy, not a WCAG requirement.
- **WebVTT: The Web Video Text Tracks Format** — W3C Candidate
  Recommendation Draft, 20 May 2026. Link:
  https://www.w3.org/TR/webvtt1/. The source for timed caption cues and
  voice spans (`<v>`) naming the speaker. Cited in: `voice-interfaces`
  (references/accessibility-and-privacy.md). Status: **verified** — read
  on 13 December 2026.
- **RFC 3551: RTP Profile for Audio and Video Conferences with Minimal
  Control** — July 2003. Link: https://www.rfc-editor.org/rfc/rfc3551.html.
  The source for PCMU and PCMA (G.711) at an 8,000 Hz clock rate
  (Table 4) and G.722 audio being sampled at 16,000 Hz (section 4.5.2).
  Cited in: `voice-interfaces` (references/asr-and-normalisation.md). Status:
  **verified** — read on 13 December 2026.
- **RFC 7874: WebRTC Audio Codec and Processing Requirements** — May
  2016. Link: https://www.rfc-editor.org/rfc/rfc7874.html. The source for
  WebRTC endpoints being required to implement Opus and G.711 (PCMA and
  PCMU), with Opus recommended to be offered first by endpoints that
  handle audio above 8 kHz (section 3). Cited in: `voice-interfaces`
  (references/asr-and-normalisation.md). Status: **verified** — section 3
  read on 14 December 2026.
- **Twilio Media Streams: WebSocket messages** — Link:
  https://www.twilio.com/docs/voice/media-streams/websocket-messages.
  The source for the media format of a stream: encoding always
  `audio/x-mulaw`, sample rate always 8000, one channel. Cited in: `voice-interfaces`
  (references/asr-and-normalisation.md). Status: **verified** — read on
  13 December 2026 (vendor documentation).
- **OpenAI API documentation: Voice activity detection (VAD)** — Link:
  https://developers.openai.com/api/docs/guides/realtime-vad. The source
  for the Realtime API's `server_vad` (silence-based, with
  `silence_duration_ms`) and `semantic_vad` (a classifier on the user's
  words, with `eagerness`). Cited in: `voice-interfaces`
  (references/architecture-and-turn-taking.md). Status: **verified** —
  read on 13 December 2026 (vendor documentation; no default value is
  quoted).
- **FCC Declaratory Ruling FCC 24-17, CG Docket No. 23-362** —
  "Implications of Artificial Intelligence Technologies on Protecting
  Consumers from Unwanted Robocalls and Robotexts", adopted 2 February
  2024, released 8 February 2024. Link:
  https://docs.fcc.gov/public/attachments/FCC-24-17A1.pdf. The source for
  the TCPA's restrictions on artificial or prerecorded voice covering
  current AI technologies that generate human voices, so such calls need
  the called party's prior express consent absent an emergency purpose
  or exemption (paragraph 2). Cited in: `voice-interfaces` (SKILL.md,
  references/dialogue-and-telephony.md,
  references/accessibility-and-privacy.md). Status: **verified** — the
  ruling's first pages read on 13 December 2026.
- **47 CFR 64.1200, Delivery restrictions** — US Code of Federal
  Regulations, title 47. Link:
  https://www.law.cornell.edu/cfr/text/47/64.1200. The source for
  paragraphs (a)(2) and (a)(3): a call that includes an advertisement or
  constitutes telemarketing with an artificial or prerecorded voice
  needs the called party's prior express written consent, to a wireless
  number (a)(2) or a residential line (a)(3), with the exemptions (a)(3)
  lists. Cited in: `voice-interfaces` (SKILL.md,
  references/dialogue-and-telephony.md). Status: **verified** — the two
  paragraphs read on 14 December 2026 on Cornell's Legal Information
  Institute copy, because the eCFR site refused the request.
- **Reporters Committee for Freedom of the Press: California Reporter's
  Recording Guide** — Link:
  https://reporterscommittee.org/reporters-recording-guide/california/.
  The source for California requiring that all parties to a
  confidential conversation consent to its recording, tied to Penal Code
  section 632(a). Cited in: `voice-interfaces`
  (references/accessibility-and-privacy.md). Status: **verified** — read
  on 13 December 2026; it is a press-freedom group's summary, and the
  statute text itself could not be opened.
- **JSON Schema 2020-12, core and validation** — Internet-Drafts
  draft-bhutton-json-schema-01 and
  draft-bhutton-json-schema-validation-01 (16 June 2022). Links:
  https://json-schema.org/draft/2020-12/json-schema-core and
  https://json-schema.org/draft/2020-12/json-schema-validation. The
  source for `required` checking presence only (validation §6.5.3),
  `null` as a type and `integer` as a number with a zero fractional part
  (§6.1.1), `enum` and `const` (§6.1.2, §6.1.3), `format` as an
  annotation by default with `date` and `date-time` taken from RFC 3339
  (§7), equality of numbers by mathematical value (core §4.2.2), and
  `$ref`, `$defs`, `anyOf`, `items`, `properties` and
  `additionalProperties` (core §8.2.3.1, §8.2.4, §10.2.1.2, §10.3.1.2,
  §10.3.2.1, §10.3.2.3). Cited in: `structured-extraction`
  (SKILL.md, references/schema-and-output.md, references/evaluation.md, and the
  schema subset of scripts/extraction-eval.py). Status: **verified** —
  both pages read on 13 December 2026.
- **RFC 3339, Date and Time on the Internet: Timestamps** — G. Klyne and
  C. Newman, July 2002 (updated by RFC 9557). Link:
  https://www.rfc-editor.org/rfc/rfc3339. The source for `full-date`, a
  `date-time` that needs `Z` or a numeric offset, `T` and `Z` that may be
  lower case, a space that is outside the grammar, a seconds value of
  60 for a leap second, a four-digit year from 0000, a numeric offset
  with hour 00–23 and minute 00–59, and a fraction with no digit limit
  (§5.6), and the leap-year rule (Appendix C). Cited in:
  `structured-extraction` (SKILL.md, references/schema-and-output.md,
  references/evaluation.md, scripts/extraction-eval.py). Status:
  **verified** — §5.6 read on 13 December 2026, and §5.6 and Appendix C
  again on 14 December 2026.
- **Anthropic, Structured outputs** — Link:
  https://platform.claude.com/docs/en/build-with-claude/structured-outputs.
  The source for `output_config.format` with `type: "json_schema"`, the
  deprecated `output_format`, Pydantic models passed to `parse()`, the
  supported and unsupported JSON Schema features, the SDK helpers that
  strip unsupported constraints and validate client-side, the per-request
  limits (20 strict tools, 24 optional parameters, 16 parameters with
  union types, type arrays such as `["string", "null"]` counted as union
  types), a 400 for an unsupported schema feature, the "Schema is too
  complex for compilation" error and
  the 180-second compilation timeout, the 24-hour grammar cache,
  required properties first in the output, refusal and `max_tokens`
  outputs that may not match the schema, enum casing that is not
  guaranteed, the `reasoning_extraction` refusal note, map types that
  come back as `{}`, incompatibility with Citations (a 400) and with
  prefilling, and PHI kept out of schema definitions; also the ten
  supported string formats, `additionalProperties` that must be `false`
  on every object, `enum` and `const` of strings, numbers, booleans or
  null only, `anyOf` refused beside `type` or `properties`, and every
  parameter not listed in `required` counted as optional while every
  `anyOf` or type array counts as a union type. Cited in:
  `structured-extraction` (SKILL.md, references/schema-and-output.md,
  references/provenance-and-review.md). Status: **verified** — the page
  read on 13 December 2026, and its limits sections again on
  14 December 2026 (JSON Schema limitations and Explicit limits read
  twice that day).
- **Anthropic, Effort** — Link:
  https://platform.claude.com/docs/en/build-with-claude/effort. The
  source for `output_config.effort` on a Messages request and for
  `medium` as the default effort of Claude Opus 5.5 (`high` on most other
  models). Cited in: `structured-extraction`
  (references/schema-and-output.md). Status: **verified** — the page read
  on 14 December 2026.
- **Anthropic, Define tools (Forcing tool use) and Citations** — Links:
  https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools
  and https://platform.claude.com/docs/en/build-with-claude/citations.
  The source for `tool_choice` `any` and `tool` returning a 400 on Claude
  Fable 5.2, Mythos 5.2, Opus 5.5, Sonnet 5.5, Fable 5.1 and Mythos 5.1,
  and failing with manual extended thinking on any model, with strict
  tools or structured outputs named instead; and for
  structured data with citations as one `field: value` line per field,
  prompts that ask for only JSON returning few or no citations, and
  `cited_text` not counting toward output tokens. Cited in:
  `structured-extraction` (SKILL.md, references/schema-and-output.md,
  references/provenance-and-review.md). Status: **verified** — both pages
  read on 13 December 2026, and the Forcing tool use table of Define tools
  again on 14 December 2026. That current Claude 5.x models reject an
  assistant prefill with a 400 is taken from Anthropic's claude-api
  reference skill (model notes cached 3 November 2026); the migration
  guide that states it was not opened.
- **OpenAI, Structured model outputs** — Link:
  https://developers.openai.com/api/docs/guides/structured-outputs (the
  older platform.openai.com address redirects there). The source for
  `text.format` with `type: "json_schema"` and `strict: true`, a root
  object that is not `anyOf`, every field `required` with optional
  fields as a union with `null`, `additionalProperties: false`, up to
  5,000 object properties and 10 levels of nesting, the unsupported
  composition keywords, the `refusal` field, and JSON mode giving no
  schema adherence. Cited in: `structured-extraction` (SKILL.md,
  references/schema-and-output.md). Status: **verified** — the page read
  on 13 December 2026.
- **Pydantic, Models** — Link:
  https://pydantic.dev/docs/validation/latest/concepts/models/ (the older
  docs.pydantic.dev address redirects there). The source for
  `model_validate_json`, one `ValidationError` that reports every error,
  and `model_fields_set` naming the fields set explicitly. Cited in:
  `structured-extraction` (SKILL.md, references/schema-and-output.md).
  Status: **verified** — the page read on 13 December 2026. No package is
  installed or copied by the skill.
- **instructor, Validation and re-asking** — Link:
  https://python.useinstructor.com/concepts/reask_validation/. The source
  for re-asking after a failed Pydantic validation by sending the error
  back in a follow-up message, bounded by `max_retries`. Cited in:
  `structured-extraction` (SKILL.md, references/schema-and-output.md).
  Status: **verified** — the page read on 13 December 2026; it states no
  default for `max_retries`, and no package is installed or copied by the
  skill.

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

- **HarnessMinusMinus** — https://github.com/microsoft/HarnessMinusMinus,
  the code link the HarnessMM paper gives; a public repository by the
  first author, https://github.com/YuhuaJiang2002/HarnessMM, carries the
  same project description. The source for the README's title and the
  MiniWoB++ figure in references/evidence.md. Cited in:
  `executable-decision-graphs`. Status: **verified** — the Microsoft README
  read on 9 December 2026, and both repositories confirmed public and not
  archived through the GitHub API the same day. The second repository is
  not a GitHub fork and its contents were not compared. The demos were not
  run, and no figure is quoted from a run of them. Licence: Apache-2.0 in
  both repositories, read on 11 December 2026 from each LICENSE file and
  pyproject.toml (microsoft/HarnessMinusMinus at commit 03724aa, which
  also carries an MIT file named LICENSE-MICROSOFT; YuhuaJiang2002/HarnessMM
  at commit 6467fb9). The skill is prose only and copies no code from
  either repository.

- **gstack** — https://github.com/garrytan/gstack (commit 2905d06), by
  Garry Tan, MIT License. The list of destructive commands blocked by
  `scripts/pre-tool-guard.py` (force push, hard reset, tree discard,
  destructive SQL through a database CLI, terraform destroy, kubectl
  delete, docker system prune, helm uninstall, mkfs, dd to a device,
  chmod 777 on /) is adapted from its `careful/bin/check-careful.sh`. No
  code is copied; the MIT notice is reproduced in
  `THIRD_PARTY_NOTICES.md` and in the guard file. Cited in:
  `agent-harness-safety`. Status: **verified** — the licence file and the
  script were opened on 11 December 2026.

- **Kùzu** — https://github.com/kuzudb/kuzu, an embedded graph database,
  MIT License (stated in its README). The source for the repository
  being archived by its owner on 10 October 2025 and read-only, with
  v0.11.3 named as the latest version. Cited in:
  `graphrag-knowledge-graph` (SKILL.md, references/build-and-update.md),
  which advises against starting a new build on it. Status: **verified**
  — repository page read on 13 December 2026; no code is copied or
  recommended for install.

- **CAMeL Tools** — https://github.com/CAMeL-Lab/camel_tools, by the
  CAMeL Lab, New York University Abu Dhabi, MIT License (the header of
  the source files read). The source for the characters its
  `normalize_alef_ar` (U+0622, U+0623, U+0625, U+0671 to U+0627),
  `normalize_alef_maksura_ar` (U+0649 to U+064A) and
  `normalize_teh_marbuta_ar` (U+0629 to U+0647) map, and for
  `dediac_ar` removing U+064B to U+0652 and U+0670 (`AR_DIAC_CHARSET`).
  Cited in: `voice-interfaces`
  (references/arabic.md). Status: **verified** —
  `camel_tools/utils/normalize.py`, `dediac.py` and `charsets.py` on the
  master branch and the `camel_tools.utils.normalize` documentation page
  read on 13 December 2026. No code is copied: the checker's steps are
  written from the Unicode code points, and nothing is installed.

- **Whisper** — https://github.com/openai/whisper, MIT License
  (Copyright (c) 2022 OpenAI, LICENSE file read). The source for
  `whisper/normalizers/basic.py`: `remove_symbols` applies NFKC and turns
  every character of the Unicode mark, symbol and punctuation categories
  into a space, and `remove_symbols_and_diacritics` applies NFKD and
  drops nonspacing marks; and `whisper/normalizers/english.py`: its
  filler list (hmm, mm, mhm, mmm, uh, um), its contraction table (won't,
  can't and let's first, then n't, 're, 's, 'd, 'll, 't, 've, 'm), the
  removal of commas between digits, spelled numbers turned into digits
  with successive single digits joined into one number, and British and
  American spellings standardised; `EnglishTextNormalizer` calls
  `remove_symbols_and_diacritics` with `keep=".%$¢€£"`, so accents on
  Latin letters are dropped (café becomes cafe) and `ADDITIONAL_DIACRITICS`
  maps ß to ss, æ to ae and ø to o (both files re-read on the main branch
  on 14 December 2026). Cited in: `voice-interfaces`
  (SKILL.md, references/asr-and-normalisation.md, references/arabic.md,
  scripts/voice_text.py). Status: **verified** — `basic.py` and the
  licence read on the main branch on 13 December 2026 and `english.py`
  read on the same day; the effect on Arabic words was checked by running
  the same `unicodedata` operations locally. No code is copied: the
  English profile's filler list and contraction table are written from
  that reading, and nothing is recommended for install.

## Tools a skill tells the reader to install

- **@anthropic-ai/sandbox-runtime (`srt`)** — the OS sandbox that
  `mcp-code-mode` tells the reader to install with npm for
  `scripts/codemode.mjs exec`. Licence: Apache-2.0, read on 11 December
  2026 from the package.json of version 0.0.83 as npm installed it and
  from the npm registry record. Nothing from the package is copied into
  this repo. Cited in: `mcp-code-mode`. Status: **licence verified**;
  the Windows sandbox was not run (see the round 4 follow-up report).
- **bubblewrap and socat** — the two system packages that
  `mcp-code-mode` tells a Linux reader to install beside
  sandbox-runtime. Licences: not read for this entry; read each from
  your distribution's package record before you rely on it. Nothing
  from either package is copied into this repo. Cited in:
  `mcp-code-mode`. Status: **licence not read**.
- **playwright** — the browser automation package that
  `real-world-testing` tells the reader to install with npm for its
  scripted contrast and de-slop check. Licence: Apache-2.0, read on
  11 December 2026 from the npm registry record of version 1.66.0. The
  Chromium build that `npx playwright install chromium` downloads comes
  under Chromium's own licences, which were not read for this entry.
  Nothing from the package is copied into this repo. Cited in:
  `real-world-testing`. Status: **licence verified** for the npm package
  only.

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
  Cited in: `rag-quality` (references/worked-example.md),
  `evals-and-testing` (references/worked-example.md). Status: measured in the
  author's own project; the numbers are the example, not a target.
- **SovereignFin-3M, AegisMed-4M, folio-ocr, section-team** — the author's
  projects the skills are grounded in. Cited in: README, and in the skills'
  references/worked-example.md files, labelled example from one project.
  Status: the author's own work.

- **Claude Code hooks reference** — Anthropic, code.claude.com/docs/en/hooks.md. The source for the `PreToolUse` stdin JSON shape (`hook_event_name`, `tool_name`, `tool_input`, `tool_use_id`, `session_id`, `transcript_path`, `cwd`, `permission_mode`), the Bash `tool_input.command` and file-tool `tool_input.file_path` fields, the `"*"` matcher, the `onFailure: "block"` setting, and the exit-code rules (2 blocks with stderr as the reason, 0 with no output means no decision). Cited in: `agent-harness-safety`. Status: **verified** — read from the official docs 2026-12-04.
- **Gemini CLI hooks reference** — Google, github.com/google-gemini/gemini-cli, `docs/hooks/reference.md` (main branch). The source for the `BeforeTool` stdin JSON shape (`session_id`, `transcript_path`, `cwd`, `hook_event_name`, `timestamp`, plus `tool_name` and `tool_input`), the `run_shell_command` and `read_file` tool names, and the exit-code rules (2 blocks with stderr as the reason). The `run_shell_command` `command` field and the file-tool `file_path` field were checked against the Gemini CLI tools reference. Cited in: `agent-harness-safety`. Status: **verified** — read from the official repo docs 2026-12-04.
- **Harness²: Recursive Agent Harnessing for an Open World** — Ruiyao Xu, Yanfei Chen, Zhongying CuiZhu, Bhavana Dalvi Mishra, Yifei Ming, Han Yu, Rujun Han, Chen-Yu Lee and Tomas Pfister (Google Research), arXiv:2610.14224, Apache 2.0 code at `https://github.com/google-research/harness2`. The source for the eight editable harness components (`c1..c8`), task-level Propose–Probe–Compose (`4k` rollouts, `3k` stages, `STAGE_ATTEMPTS = 2` in `harness2/core/recursion.py`), `SurfaceSpec` allowlist and reserved scripts (`harness2/core/tree.py`), blind anonymised selection and base exclusion (`harness2/core/selection.py`), per-domain experience library (`harness2/core/library.py`), grader-verdict leakage guard (`harness2/core/context.py`), deterministic local demo (`harness2/demo.py`), LAB 1,143-task count and 0.5 default split fraction (`docs/EXPERIMENTS.md`), and the unrestricted-network / `RUBRICS.json` download caveat (`docs/EXPERIMENTS.md`). Headline point gains listed in the upstream README without split/table provenance were deliberately omitted. Cited in: `recursive-improvement-loop`. Status: **verified against the cloned repository on 2026-12-10**.
- **Caveman (`JuliusBrussee/caveman`)** — Apache 2.0, `https://github.com/JuliusBrussee/caveman`. Inspiration for stripping prose filler from agent chat while preserving technical facts; no upstream token-saving headline figure is quoted in `terse-agent-chat` (savings are measured per task with `scripts/terse-chat-check.py --measure`). Cited in: `terse-agent-chat`. Status: **verified** — repo inspected on 2026-12-10.
- **JetBrains paired A/B of forced terse chat (Caveman)** — JetBrains reports 8.5% fewer output tokens for forced Caveman against a claimed 65% (independent paired A/B, 86 tasks run, 82 clean pairs, p = 0.82 for quality); the figure and its source type are taken from the owner's verification list of 11 December 2026. No link is given in the skills. Cited in: `terse-agent-chat`, `how-to-build-a-skill`. Status: **as cited in the skill — not independently verified** — the JetBrains write-up was not opened in this sweep.
- **Snapshot against targeted find measurement** — one page cost 43,445 tokens as a full snapshot against 340 tokens with a targeted find (classed as an independent measurement on the owner's verification list of 11 December 2026; one example, never quoted as a multiple). No link is given in the skills. Cited in: `terse-agent-chat`, `how-to-build-a-skill`. Status: **as cited in the skill — not independently verified** — the measurement was not re-run or opened in this sweep.
- **Aider unified-diff benchmark** — Aider's own 89-task Python refactoring benchmark: unified diffs raised GPT-4 Turbo from 20% to 61% and cut lazy elision comments from 12 to 4 (vendor self-eval, Aider's own benchmark, per the owner's verification list of 11 December 2026). No link is given in the skills. Cited in: `terse-agent-chat`, `how-to-build-a-skill`. Status: **as cited in the skill — not independently verified** — the Aider page was not opened in this sweep.
- **Anthropic programmatic tool calling and context editing figures** — Anthropic reports a 37% token cut on complex research tasks with programmatic tool calling (provider self-eval) and an 84% token cut with context editing (provider self-eval); both are the provider's figures for its own features, per the owner's verification list of 11 December 2026, and never a skill saving. No link is given in the skills. Cited in: `terse-agent-chat`, `how-to-build-a-skill`. Status: **as cited in the skill — not independently verified** — the Anthropic posts for these two figures were not opened in this sweep.
- **Chain of Draft: Thinking Faster by Writing Less** — Silei Xu, Wenhao Xie, Lingxiao Zhao and Pengcheng He, arXiv:2502.18600. The source for Chain-of-Draft: 68–92.4% fewer output tokens on math and logic tasks and 80% on GSM8K at 91% accuracy, with few-shot drafts only and far worse zero-shot (classed as independent on the owner's verification list of 11 December 2026). Cited in: `terse-agent-chat`. Status: **verified** — abstract page read 2026-12-11; title and authors match; the abstract says CoD used as little as 7.6% of the tokens (the authors' own evaluation); the per-task figures are not in the abstract and the full paper was not opened.
- **Reinforcement Learning-Guided Chain-of-Draft for Token-Efficient Code Generation (Multi-CoD)** — Xunzhu Tang, Iyiola Emmanuel Olatunji, Tiezhu Sun, Jacques Klein and Tegawende F. Bissyande, arXiv:2509.25243. The source for Multi-CoD: +24.5 pp on SWE-bench Verified with several ranked drafts (classed as independent on the owner's verification list of 11 December 2026); a reliability fix, not a token saving. Cited in: `terse-agent-chat`. Status: **verified** — abstract page read 2026-12-11; title and authors match and the abstract names SWE-bench Verified; the +24.5 pp figure is not in the abstract and the full paper was not opened.
- **The Complexity Trap: Simple Observation Masking Is as Efficient as LLM Summarization for Agent Context Management** — Tobias Lindenbauer, Igor Slinko, Ludwig Felder, Egor Bogomolov and Yaroslav Zharov, arXiv:2508.21433. The source for observation masking: about 53% lower cost while matching the solve rate of LLM summarization (JetBrains, classed as independent on the owner's verification list of 11 December 2026); a harness feature, never a skill saving. Cited in: `terse-agent-chat`, `how-to-build-a-skill`. Status: **verified** — abstract page read 2026-12-11; title and authors match; the abstract says masking halves cost relative to the raw agent; the 53% figure and the JetBrains affiliation are not on the abstract page and the full paper was not opened.
- **LLMLingua prompt compression** — natural-language prompt compression of up to 20× (classed as independent on the owner's verification list of 11 December 2026, the authors' paper); never applied to code or to the user's prompt. No link or identifier is given in the skill. Cited in: `terse-agent-chat`. Status: **as cited in the skill — not independently verified** — the paper was not opened in this sweep.
- **Factory.ai structured-summary evaluation** — Factory.ai's own evaluation of structured handoff summaries: 3.70 out of 5.0 against 3.44 and 3.35 for two other methods (vendor self-eval, per the owner's verification list of 11 December 2026). No link is given in the skill. Cited in: `terse-agent-chat`. Status: **as cited in the skill — not independently verified** — the Factory.ai post was not opened in this sweep.
- **Manus context-engineering guidance** — Manus's own blog: input to output of about 100:1 for its agent (vendor claim: Manus's own telemetry, not independent, per the owner's verification list of 11 December 2026), plus the filesystem-as-context and keep-the-errors-in patterns, which carry no figure. No link is given in the skills. Cited in: `terse-agent-chat`, `how-to-build-a-skill`. Status: **as cited in the skill — not independently verified** — the Manus post was not opened in this sweep.
- **Trae agent accumulated-input measurement (cited in the skill as OSSA/Trae)** — 99% of accumulated input is prior context (classed as independent on the owner's verification list of 11 December 2026). No link is given in the skill. Cited in: `terse-agent-chat`. Status: **as cited in the skill — not independently verified** — the measurement was not opened in this sweep.

## Creators credited in the README without a skill-level citation

The README credits public advice from Bashiri Smith, Hayden Smith, Jake
Van Clief and NextWork. No specific claim in any skill traces to them in
this sweep — they are credited at the repo level, not cited for a
particular rule or figure. If a skill later names one of them for a
specific claim, add the entry here with the skill and the status.
