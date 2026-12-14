---
name: memory-vs-rag-research
description: "Use when weighing research-scale alternatives to RAG that put knowledge inside a model: a trained memory model beside a frozen or closed LLM (MeMo) or a knowledge graph loaded into attention (AtlasKV), and how to trial either against a keyword floor and your RAG pipeline. Needs fine-tuning or encoder work. Not for retrieval fixes (rag-quality, rag-patterns) or GraphRAG (graphrag-knowledge-graph)."
---

# Memory vs RAG Research

This skill judges two research methods that put knowledge inside a model instead of retrieving it, and shows how to trial either one against a keyword-retrieval floor and your own RAG pipeline before you trust the paper. Both need training or encoder work. For everyday retrieval problems use rag-quality and rag-patterns.

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

## The two methods

MeMo: Memory as a Model (Quek et al., arXiv:2605.15156):

- Train a separate Memory model by supervised fine-tuning on reflection QA pairs generated from the corpus, with loss on answer tokens only, and run it beside a frozen Executive LLM.
- The paper claims it captures cross-document relationships and is robust to retrieval noise.
- The paper claims it needs no access to the LLM's weights or logits, its retrieval cost is independent of corpus size, and it works with open and closed models.
- The paper's example sizes are 1.5B parameters for the memory against 32B for the executive.

AtlasKV: Augmenting LLMs with Billion-Scale Knowledge Graphs in 20GB VRAM (Huang et al., arXiv:2510.17934, ICLR 2026):

- KG2KV turns knowledge graph triples into key-value entries and HiKVP organises them; they are injected through the LLM's attention.
- The paper claims billion-scale graphs in less than 20GB of VRAM, with sub-linear time and memory.
- The paper claims it needs no external retriever and no retraining for new knowledge.

AtlasKV has an official code release, linked from the paper: https://github.com/HKUST-KnowComp/AtlasKV (MIT). It has the KG2KV dataset generation, embedding, training and evaluation scripts, and the authors' Hugging Face collection holds the data and checkpoints. Start a trial from that repo, not from the paper. It still needs one training run of the KG-specific query heads and KG projection heads (the paper's run is 3K steps). The LLM backbone is not trained, and the sentence-encoder embeddings are computed offline. MeMo has no public repository: the paper says its datasets and code are in its supplementary materials, which are not on arXiv. Unless you can get those, using MeMo means rebuilding the generator pipeline and the memory-model fine-tuning from the paper. This skill helps you decide and run a trial. For AtlasKV, the build path is the repo.

- Read references/memo.md when you need MeMo's reflection pipeline or its claims in detail.
- Read references/atlaskv.md when you trial AtlasKV or any graph-in-attention method.

## When one may fit

- Answers need knowledge combined across many documents, or retrieval keeps returning noisy passages (MeMo's claims).
- The LLM is frozen or closed and cannot be retrained or opened (MeMo).
- The knowledge graph is huge and stable, and GPU memory or latency is tight (AtlasKV's claims).
- Many queries run against the same knowledge, so the one-time integration cost is reused.
- You want to drop the retriever and the long context.
- The corpus keeps growing and you want query cost that does not follow its size (MeMo's claim).

## Keep RAG when

- The knowledge changes often: editing a document in a store is simpler than updating a model or encoder.
- Every answer needs a cited source passage.
- The corpus or graph is small: the training or encoder pipeline costs more than it saves.
- You must inspect exactly what the system used.
- You have no budget to train or to run an encoder pipeline.

## Trial it against a keyword floor and your RAG pipeline

- Commit a fixed question set, with expected answers and supporting sources, before you run anything.
- Select questions before the baseline runs, never by its result. A question the baseline fails stays in and counts against it.
- Run the keyword floor first: `python "${CLAUDE_SKILL_DIR}/scripts/memory-eval.py" facts.jsonl`. It ranks facts by Jaccard keyword overlap and joins the top-k. It has no BM25 or dense retriever and no generator, so it is a minimum bar, not a RAG system.
- Exit code 1 with one line means the fact set was refused or nothing was scored (no held-out question, a split value other than train or held_out, an empty answer). Exit code 2 means a bad option, such as `--top-k` below 1 or `--show-misses` below 0. `--json` prints the report as JSON and `--show-misses N` sets how many missed questions are listed (0 lists none).
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- Run your real RAG pipeline (its own retriever and generator) on the same frozen held-out questions. Have it return the documents it used, and score each answer with score_generated_answer in `${CLAUDE_SKILL_DIR}/scripts/memory-eval.py`. Without this arm, report the result as "beats a keyword floor", never "beats RAG".
- Score every arm with the same three results: answer correctness, source coverage, joint success. The command line scores only the keyword floor; references/eval-protocol.md shows how to call score_generated_answer for the memory model and your RAG pipeline.
- Score on the held-out split only.
- Report single-document and multi-document questions separately, never pooled.
- The bar is joint success, not answer accuracy alone. The memory model must beat the keyword floor's joint success to be worth trialling, and your RAG pipeline's joint success to replace it.
- Test wrong or stale knowledge: feed outdated or incorrect knowledge and record what the system returns.
- Time and cost an update end to end, and compare it with reindexing a retrieval store.
- Report encoding resources (time, compute, storage) separately from query resources (latency, memory, throughput).
- After an update, check at least three unchanged answers about different triples.
- Treat each paper's figures as the paper's claims until your own trial on your own data confirms them.
- Read references/eval-protocol.md before you build the fact set or score either arm: the scorer rules (numbers, signs, units, negation, Unicode tokens) and a worked example.
- The update-path trial in references/atlaskv.md has a reproducible fixture at `${CLAUDE_SKILL_DIR}/trial-fixture.json`, checked by the repo's test suite with a stub encoder.

## Check before you ship

- Cross-document accuracy, graph size, VRAM, latency and memory were measured on your own questions and deployment target, not only the paper's benchmarks; quote paper figures as the paper's.
- You have a test for wrong or stale knowledge, and the system fails safely instead of answering confidently from bad knowledge.
- You have a test for answers that need a citation, and the system says so when it cannot give one.
- You know how a knowledge update flows through the system, who pays for it, and you have timed it end to end.
- The comparison against the keyword floor and against your RAG pipeline, on the same frozen questions, is written down, with the questions and results committed beside it.
- The LLM parameters were left unchanged, if that was the reason for choosing MeMo.
