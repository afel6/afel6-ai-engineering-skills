# MeMo: Memory as a Model (arXiv:2605.15156)

Source: MeMo: Memory as a Model, Ryan Wei Heng Quek and colleagues at NUS, the University of Tokyo, Liquid AI, MIT CSAIL, AI Singapore, A*STAR and SMART, arXiv:2605.15156. The abstract names the benchmarks BrowseComp-Plus, NarrativeQA and MuSiQue. The paper says datasets and code are in its supplementary materials (§5); no public repository or arXiv ancillary files are linked. Every claim about the method below is attributed to that paper.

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

- Keep the language model parameters unchanged in a memory model design, and encode the new knowledge into a dedicated Memory model instead of pasting retrieved passages into the prompt.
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
- Run the same questions through the keyword floor and your own RAG pipeline and compare the two side by side, so the memory model has to earn its place against the simpler option.
- Check the paper's reported evidence, which is that the authors report strong performance on three benchmarks named BrowseComp-Plus, NarrativeQA and MuSiQue, compared with existing methods across diverse settings.
- State the limits of that evidence in your own words, because strong performance on three benchmarks does not prove the method wins on your questions, your documents or your language model.
