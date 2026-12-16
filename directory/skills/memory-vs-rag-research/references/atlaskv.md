# AtlasKV (arXiv:2510.17934, ICLR 2026)

Source: AtlasKV: Augmenting LLMs with Billion-Scale Knowledge Graphs in 20GB VRAM, Haoyu Huang and colleagues at HKUST and Huawei Theory Lab, arXiv:2510.17934, ICLR 2026. Code: https://github.com/HKUST-KnowComp/AtlasKV (MIT, linked from the paper's author block). Every scale and performance claim below is attributed to that paper.

## Understand the three paradigms the paper contrasts

- Know the non-parametric paradigm first, which is a retriever plus long context into the language model, and which the paper says suffers retriever-limited performance and substantial inference latency.
- Know the traditional parametric paradigm next, which is adaptors, LoRA and QLoRA, and which the paper says requires re-training the model when adapting to new knowledge.
- Know the AtlasKV paradigm, which is an encoder feeding attention into the language model, and which the paper presents as the third option.
- Note the scale the paper gives as its example, which is billion-scale knowledge graphs, with 1B triples named as the example scale.
- Note the memory the paper gives as its example, which is less than 20GB of VRAM.

## Understand how AtlasKV works

- Learn the two components the paper introduces, which are KG2KV and HiKVP, used to integrate knowledge graph triples into language models at scale.
- Note the complexity the paper claims, which is sub-linear time and memory complexity for integrating the triples.
- Note the grounding the paper claims, which is that it maintains strong knowledge grounding and generalisation using the language model inherent attention mechanism.
- Note what the paper claims is not needed, which is no external retrievers, no long context priors, and no retraining when adapting to new knowledge.
- Remember that every one of those claims is the paper's claim, not a measured result of your own, until you test it on your own graph and your own questions.

## Decide when integrating knowledge into the model fits

- Reach for this approach when the knowledge graph is huge and stable, because the paper frames it for billion-scale graphs that do not change every day.
- Reach for this approach when GPU memory is tight, because the paper gives less than 20GB of VRAM as its example for a billion-scale graph.
- Reach for this approach when latency budgets are tight, because the paper says the retriever plus long context paradigm carries substantial inference latency.
- Reach for this approach when many queries run against the same knowledge, because the cost of integrating the graph is paid once and then reused across queries.
- Reach for this approach when you want to drop the retriever entirely, because the paper claims the method needs no external retrievers.

## Weigh the trade-offs against RAG

- Drop the retriever and the long context when you integrate knowledge into the model, because the paper claims AtlasKV needs neither.
- Accept that knowledge now lives in weights or in an encoder, so updates and audits work differently from a retrieval store where you can read the passage that was used.
- Plan how you will update the knowledge, because the paper claims no retraining is needed when adapting to new knowledge, and you should verify that claim on your own graph before relying on it.
- Plan how you will audit an answer, because a retrieval system can point at the source passage, while a parametric system cannot point at a document in the same way.
- Compare the total cost honestly, by counting the encoder and integration work on one side and the retriever, index and long context on the other.

## Walk one snapshot and one update through the pipeline

- The trial below is fictional and invented for this example, with illustrative numbers from a trial on one workstation GPU, not the paper's results. It shows the shape of a trial to run, not a measurement you can quote. The graph is a small clinic graph: six entities (Cardionex, Clinic B, Clinic C, Dr. Amara, patient Lina, Rovaniemi) and eight triples: (Dr. Amara, prescribed, Cardionex), (Clinic B, stocks, Cardionex), (Clinic B, located-in, Rovaniemi), (Clinic C, located-in, Rovaniemi), (Dr. Amara, works-at, Clinic B), (patient Lina, treated-by, Dr. Amara), (Cardionex, treats, hypertension), (Clinic C, stocks, Amoxil).
- The snapshot is the encoded form of all eight triples, the entries the language model attends over. In this toy it is eight encoded entries, a few kilobytes. What the snapshot cost to encode, in this fictional trial, is about 4 seconds on a single workstation GPU.
- The query before the update is "Which clinic stocks Cardionex?" and the answer is "Clinic B". In this fictional trial the query took about 0.4 seconds with the encoded graph held in memory.
- The update changes one triple: (Clinic B, stocks, Cardionex) is removed and (Clinic C, stocks, Cardionex) is added. What is re-encoded is only the two changed triples' entries. What is left alone is the other seven triples, which are not re-encoded and not re-read. What the update cost, in this fictional trial, is under a second, a fraction of the original encoding, because the work scales with the change and not with the graph.
- The query after the update is the same question, "Which clinic stocks Cardionex?" and the answer is now "Clinic C", with the same query latency as before. A second question about an unchanged triple, "Where is Clinic B?", still returns "Rovaniemi", which is the check that the update did not disturb what it should not have touched.
- One unchanged control is not enough: check at least three unchanged answers, each about a different triple and covering a different part of the graph — the location of a clinic, the doctor's workplace, what a drug treats — so a single lucky answer cannot carry the claim that nothing else changed. The fixture test's one control is a smoke check, not the full claim.
- Run the trial from the reproducible fixture: `optional further reading in the full repository` holds the eight triples and the update. The your project test suite applies the update and asserts seven triples unchanged, one replaced and the new triple present, and answers "Which clinic stocks Cardionex?" before and after with a stub encoder. The stub is a dictionary lookup standing in for a real encoder, so it proves the update workflow only, not that a real encoder adopts the update. Repeat the trial with your intended encoder before you commit. No standalone checker script ships. If the fixture and this text disagree, the fixture is the record.
- Report encoding resources separately from query resources, because the paper's reported GPU numbers cover query-time memory and the offline encoding cost is not in them. The encoding cost you measure yourself — time, compute, storage — is the number that matters for your budget, not the paper's query-time figure.

## Paper scale claims

- No automated check covers the paper's scale claims: a billion triples in under 20GB of VRAM is the paper's example, and only a trial on your own graph at your own scale can check it.
