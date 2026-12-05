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

## See how MeMo generates the reflection QA pairs

- Know that a frozen Generator model turns the target corpus into the reflection QA dataset before any training happens, following the paper, arXiv:2605.15156, section 4.1: the Generator distills the corpus into question and answer pairs called reflections, which expose the corpus knowledge under diverse query variations, and the Memory model is then trained on those pairs.
- Follow the five steps the paper names, in order, because each step feeds the next: fact extraction, consolidation, verification and rewriting, entity surfacing, and cross-document synthesis.
- In step 1, fact extraction, the Generator reads each chunk twice in parallel: direct extraction captures facts stated explicitly, and indirect extraction captures facts inferred or synthesised beyond the surface text, so both factual recall and inferential reasoning are in the training signal.
- In step 2, consolidation, the Generator merges question and answer pairs that share a common context, such as an entity, a time period or a relationship type, into pairs that encompass multiple facts, so the training set asks questions that need several facts at once instead of one fact at a time.
- In step 3, verification and rewriting, each pair is checked for self-containment, meaning it can be fully understood and correctly answered in isolation, without access to the source chunk: pairs with unresolved pronouns or implicit references are rewritten from the source chunk, and pairs that stay ambiguous after rewriting are discarded.
- In step 4, entity surfacing, the Generator writes pairs in which the question encodes an entity's attributes and relationships and the answer reveals its identity, with facts about each entity aggregated across the pairs first, so the Memory model learns to identify entities from indirect or partially specified descriptions. The paper says these pairs target the reversal curse, where a model trained on one direction of a fact fails to infer the other.
- In step 5, cross-document synthesis, the Generator takes the verified and entity-surfacing pairs from topically related document groups and builds pairs that need evidence from more than one document, of two kinds the paper names: converging clues, where several documents give complementary facts about the same entity, and parallel properties, where different entities share a common attribute or role.
- Know that no document identifiers or watermarks are embedded in the generated pairs at any step, so the Memory model cannot exploit shortcut signals during evaluation.
- Know that the Memory model is then trained by supervised fine-tuning on the finished pairs, mapping questions directly to answers without access to source documents, with the loss over answer tokens only, following the paper section 4.2 — conditioning only on the question forces the model to internalise the knowledge parametrically instead of copying from retrieved context.
- Know that the Memory model starts from a small pretrained model, substantially smaller than the Executive model: the paper's example is 1.5B parameters against 32B.
- Know that at inference the Executive queries the Memory model through a three-stage protocol, following the paper section 4.4: grounding, where the Executive decomposes the query into targeted sub-questions; entity identification, where it narrows candidate entities through follow-up sub-questions; and answer seeking and synthesis, where it gathers supporting facts and produces the final answer.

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
- A question may list facts from two documents instead of one flat list:
  use a documents field, one entry per document, each with a doc name and
  its facts. The corpus is still every fact in the file, and the script
  reports which documents each retrieved fact came from.
- For a single-document question, make the answer appear verbatim in one
  of its facts, and include distractor facts with the same entities and
  different values, so keyword overlap alone is not trivially perfect.
- For a multi-document question, write the answer so it appears in NO
  single fact, only in the combination of two facts from two documents.
  If the answer appears verbatim in one fact, the question is
  single-document and a retriever can pass it without combining anything.
  Check this before you commit the set: search each fact for the expected
  answer and reject any multi-document question where one fact contains
  it. Label every question with its expected answer and both supporting
  sources — the document name and the fact for each of the two — and
  freeze the set once it is labelled. Select the questions before you run
  the baseline, and never by how the baseline does on them: a question
  the baseline fails stays in the set and counts against it, and a
  question is never admitted because the baseline passes it. An earlier
  version of this skill did the opposite — it admitted a question only if
  the baseline passed it — which made the baseline 100% by construction
  and the adoption test impossible. Do not repeat that mistake.
- Run the baseline before you build anything: `python3
  scripts/memory-eval.py facts.jsonl`. It ranks every fact by keyword
  overlap with the question and takes the top facts. Its output is the
  top facts joined together. Score every question, single- or
  multi-document, on the same three results with the same definitions
  — one rule for both systems, not a looser one for the memory model.
  Answer correctness is the shared rule on the output, tightened by
  the three validity rules below. Source coverage
  is every supporting document named by the question retrieved — both
  documents for a multi-document question, the one document for a
  single-document question that names one. Joint success is both
  together. A joined string that happens to contain the answer with
  only one supporting document retrieved earns answer credit, but no
  coverage and no joint success — adjoining strings are not evidence
  that either document supports the answer. The worked example: a
  correct answer that cites only one of two supporting documents
  scores answer correctness 1, source coverage 0, joint success 0 —
  in BOTH arms of the comparison. A correct answer missing one source
  must never score better for the memory model than for the baseline.
  Record the three results separately, each with its own denominator,
  for single- and multi-document questions separately, on the held-out
  split — never one pooled figure. Adding multi-document questions
  that fail at top-1 must leave the single-document figure untouched:
  3 correct answers on 4 single-document questions is 75%, and adding
  6 multi-document questions that fail at top-1 leaves it at 75% — if
  the number moves, the denominators are pooled and the report is
  wrong. The script measures the baseline only — it has no model and
  no memory, and it does not pretend otherwise.
- Score numbers as numbers, not substrings, because the shared rule
  applies to both arms and a loose rule flatters both systems equally
  badly. An expected answer of "10" fails against an output of "100":
  a number inside a longer number is not a match, and a "10" inside
  "10,000" is not a match either. Integers must be exactly equal;
  decimals agree within 1%. The substring rule stays for names and
  places, where verbatim containment is the right test.
- Tokenise and normalise with Unicode-aware word tokens, so an Arabic answer matches by the same verbatim rule as an English one: Arabic words and Eastern Arabic numerals count as tokens, and no diacritic or letter-variant normalisation is applied.
- The sign is part of the number. An expected answer of "-10" matches
  only a negative number: "+10" does not earn credit for "-10", and a
  bare "10" never matches "-10". A bare expected number matches the
  same value with no sign or an explicit "+".
- The unit is part of the number. The output's number must carry the
  same unit, or an equivalent under a defined conversion. The closed
  conversion list is: mass in mg, g, kg; length in mm, cm, m, km;
  volume in ml, l — each converting by the stated factors (1000
  within mass and volume; 10, 100, and 1000 within length). "%" and
  "$" never convert and must match exactly, and a unit outside the
  list must match word for word. So "10 g" does not earn credit for
  "10 mg" and "10 mg" does not earn credit for "10 g" — a thousandfold
  error is a wrong answer, not a match. But "10,000 mg" does earn
  credit for "10 g", because the conversion is defined. A number with
  no unit matches only a number with no recognised unit: "10" fails
  against "the dose is 10 mg". An unknown word after a number is
  prose, not a unit — "10 patients" still matches "10". The scorer
  does not understand numbers written as words ("ten"), compound
  units ("mg/dL"), or units outside the list.
- Write the expected answer with its unit when the fact carries one.
  If the fact says "the dose is 10 mg", the expected answer must be
  "10 mg", not "10" — a bare expected answer cannot match a number
  that carries a unit, so the question would score 0 by construction
  no matter what either system retrieves.
- Score a negated answer as wrong, even when the expected text appears
  in it. "not 10" fails for an expected answer of "10", and "it is not
  Cardionex" fails for "Cardionex": the scorer looks for not, no,
  never, or n't in the clause around the match. It is a heuristic, not
  a scope analysis — it catches explicit negation in the same clause,
  not sarcasm and not a negation three sentences away.
- Keep every document association when the same fact appears in two
  sources. If one fact text is carried by two documents, the fact stays
  linked to both of them, so source coverage still requires both
  documents — deduplicating the fact list must never silently drop one
  of its sources, or coverage could never be satisfied for that
  question.
- Run the memory-model variant on the same file and the same held-out
  split, with the language model frozen. Score it on the same frozen
  questions with the same three results, defined exactly as for the
  baseline: answer correctness is the shared rule applied to the
  model's answer (numbers match as numbers with their sign and unit,
  a negated answer does not match); source coverage is every supporting document named
  by the question cited with the answer; joint success is both
  together. A verbatim match alone is NOT evidence that both sources
  support the answer: a model can repeat a composite answer it
  memorised without combining anything. So for each question, report
  all three: a correct answer that cites only one of two supporting
  documents scores answer correctness 1, source coverage 0, joint
  success 0 — the same scores the baseline gets for the same answer
  with the same missing evidence. Report the three numbers separately,
  so a system that answers well without showing its sources cannot
  look better than it is.
- The bar is whatever the baseline scores on the frozen set, on each
  axis separately — and the bar is joint success, not answer accuracy
  alone. The memory model must beat the baseline's joint success on
  both axes on the same frozen questions, and report all three results
  beside the baseline's — if it answers better while covering fewer
  sources, the memory advantage it claims is not demonstrated, because
  joint success is the number that shows the memory advantage. That target is
  possible because the baseline's score is whatever it is — the
  questions were selected before the baseline ran and its misses stayed
  in — not 100% by construction. Report all three numbers, the set size
  and the commit, side by side. If it cannot beat a keyword baseline, it
  has not earned its place — fix the memory model or drop it, and say
  which.
- Worked example, invented and fictional: a small clinic fact set with
  two documents. The prescriptions document holds one fact: "Dr. Amara
  prescribed Cardionex." The clinics document holds two facts: "Clinic B
  stocks Cardionex." and "Clinic B is in Rovaniemi." The question is
  "Which drug was prescribed by Dr. Amara, and which clinic stocks it?"
  and the expected answer is "Cardionex, Clinic B". The answer appears
  in no single fact: the drug is in the first document and the clinic in
  the second. The wording matters, and this is the part to check: the
  first fact ends with the drug and the second fact starts with the
  clinic, so the joined output contains the answer, and the question
  uses "prescribed" so the prescription fact ranks first. Run through
  the script, the baseline fails this question at top-1, because the top
  fact is the prescription and it does not contain the clinic, and
  passes it with its joined top-3 output, because both supporting
  documents were retrieved and the joined output contains the answer.
  That is what a multi-document question must do: separate a system
  that combines facts from one that returns a single passage. The
  question is labelled with its expected answer and both supporting
  sources — prescriptions: "Dr. Amara prescribed Cardionex." and
  clinics: "Clinic B stocks Cardionex." If you change the wording and
  the baseline stops passing, the question is not broken — it stays in
  the set, and the baseline's score drops. A failing baseline is the
  measurement working, not a question to fix.
- Run the two checks the baseline cannot run: feed the memory outdated or
  incorrect knowledge and record what it returns, and time and cost a
  memory update end to end against reindexing a retrieval store.

## Check before you ship

- Confirm the cross-document accuracy was measured on your own questions, not only on the benchmarks the paper reports.
- Confirm you have a test for wrong or stale memory, and that the system fails safely instead of answering confidently from bad knowledge.
- Confirm you know the update cost and who pays it when knowledge changes.
- Confirm the comparison against a RAG baseline on the same questions is written down, with the questions and the results committed beside it.
- Confirm the language model parameters were left unchanged, if that was the reason for choosing this design.
