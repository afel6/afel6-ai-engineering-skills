# Memory as a Model

Use this skill whenever the user builds or reviews a system that needs knowledge spread across many documents, when retrieval keeps returning noisy passages, or when the language model is frozen or closed and cannot be retrained or opened. It covers when a dedicated memory model fits, how it differs from plain retrieval and from fine tuning the model itself, and what to measure before adopting it. The ideas come from the paper MEMo: Memory as a Model by Ryan Wei Heng Quek and colleagues at NUS, the University of Tokyo, Liquid AI, MIT CSAIL, AI Singapore, A*STAR and SMART, and every claim about the method below is attributed to that paper.

## Understand the problem the paper starts from

- Treat the language model as effectively frozen for long periods after pretraining, so its knowledge goes stale while the world keeps changing.
- Remember that retraining is prohibitively expensive at modern scales, according to the paper, so retraining is not a realistic way to keep knowledge fresh.
- Know the existing approach the paper names first, which is non-parametric methods that retrieve from an external store at inference time with lexical, dense or graph-based retrievers and fold the results in through in-context learning.
- Recognise the limits the paper assigns to those methods, which are that limited context windows constrain them and that they struggle to synthesise cross-document relationships when the relevant information is spread across many documents.

## Decide when a memory model fits

- Reach for a memory model when the answer needs knowledge combined across documents, because the paper claims its design captures complex cross-document relationships.
- Reach for a memory model when retrieval noise is a real problem, because the paper claims the method is robust to retrieval noise.
- Reach for a memory model when the language model is frozen or closed and you cannot retrain it or open it, because the paper claims the method needs no access to the weights or the output logits of the language model.
- Reach for a memory model when the corpus keeps growing, because the paper claims its retrieval cost is independent of corpus size at inference time.
- Reach for a memory model when you need to plug the same memory into different language models, because the paper claims the method works with both open and proprietary closed-source models.

## See how it differs from plain RAG

- Keep the language model parameters unchanged in a memory model design, and encode the new knowledge into a dedicated MEMORY model instead of pasting retrieved passages into the prompt.
- Compare it with plain RAG, which retrieves passages at inference time and folds them in through in-context learning, and which therefore depends on the retrieved passages being right and fitting inside the context window.
- Note that the paper claims the memory model approach captures cross-document relationships that plain retrieval struggles to synthesise.
- Note that the paper claims the memory model approach stays robust when retrieval is noisy, while plain RAG passes the noise straight into the prompt.
- Note that the paper claims the retrieval cost of the memory model approach does not grow with corpus size at inference time, while plain RAG must search a larger store as the corpus grows.

## See how it differs from fine tuning the language model

- Keep the language model untouched when you use a memory model, and put the new knowledge in a separate model that sits beside it.
- Contrast this with fine tuning the language model itself, which changes the model parameters and risks catastrophic forgetting of what the model already knew.
- Note that the paper claims the memory model approach avoids catastrophic forgetting in the language model, because the language model parameters never change.
- Note that the paper claims the method needs no access to the language model weights or output logits, so it can work with a closed-source model that fine tuning cannot touch.
- Treat the memory model as a plug and play component, because the paper claims it integrates with both open and proprietary closed-source language models without opening them up.

## Measure before you adopt it

- Measure accuracy on cross-document questions first, because combining knowledge across documents is the main claim, and a single-document test cannot show whether it works.
- Test behaviour when the memory is wrong or stale, by feeding it outdated or incorrect knowledge and recording what the system returns, because a wrong memory is worse than no memory.
- Measure the update cost when knowledge changes, by timing and costing a memory update end to end, and compare that cost with reindexing a retrieval store.
- Run the same questions through a plain RAG baseline and compare the two side by side, so the memory model has to earn its place against the simpler option.
- Check the paper's reported evidence, which is that the authors report strong performance on three benchmarks named BrowseComp-Plus, NarrativeQA and MuSiQue, compared with existing methods across diverse settings.
- State the limits of that evidence in your own words, because strong performance on three benchmarks does not prove the method wins on your questions, your documents or your language model.

## Run the comparison yourself

- Build a fixed fact set first, and commit it beside the results, so the
  comparison can be re-run by anyone. The set is one JSON object per line:
  question, answer, facts, and an optional split of train or held_out.
  Use at least 100 questions and at least 20 held out. Leave split out and
  the script below holds out every fifth item instead, deterministically.
- Make every question's answer appear verbatim in at least one of its
  facts, and include distractor facts with the same entities and different
  values, so keyword overlap alone is not trivially perfect.
- Run the baseline before you build anything: `python3
  scripts/memory-eval.py facts.jsonl`. It ranks every fact by keyword
  overlap with the question, takes the top fact, and scores the question
  correct when the expected answer appears verbatim in it. Record the
  top-1 accuracy on the held-out split. The script measures the baseline
  only — it has no model and no memory, and it does not pretend otherwise.
- Run the memory-model variant on the same file and the same held-out
  split, with the language model frozen. Score it with the same rule: a
  question is correct when the expected answer, normalised to lowercase
  with punctuation stripped, appears verbatim in the model's answer.
- The bar is the baseline's top-1 accuracy on that held-out set. The
  memory model must beat it. Report both numbers, the set size and the
  commit, side by side. If it cannot beat a keyword baseline, it has not
  earned its place — fix the memory model or drop it, and say which.
- Run the two checks the baseline cannot run: feed the memory outdated or
  incorrect knowledge and record what it returns, and time and cost a
  memory update end to end against reindexing a retrieval store.

## Check before you ship

- Confirm the cross-document accuracy was measured on your own questions, not only on the benchmarks the paper reports.
- Confirm you have a test for wrong or stale memory, and that the system fails safely instead of answering confidently from bad knowledge.
- Confirm you know the update cost and who pays it when knowledge changes.
- Confirm the comparison against a RAG baseline on the same questions is written down, with the questions and the results committed beside it.
- Confirm the language model parameters were left unchanged, if that was the reason for choosing this design.
