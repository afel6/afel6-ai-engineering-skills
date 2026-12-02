# Parametric Knowledge

Use this skill whenever the user needs to put a large knowledge graph inside a language model system, when GPU memory and latency budgets are tight, or when many queries run against the same knowledge. It covers when integrating knowledge into the model fits, the trade-offs against plain retrieval, and when retrieval is still the right call. The ideas come from the paper AtlasKV: Augmenting LLMs with Billion-Scale Knowledge Graphs in 20GB VRAM by Haoyu Huang and colleagues at HKUST and Huawei Theory Lab, and every scale and performance claim below is attributed to that paper.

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

## Choose retrieval instead when it fits better

- Keep retrieval when the knowledge changes often, because editing a document in a retrieval store is simpler than updating knowledge baked into a model or an encoder.
- Keep retrieval when every answer must be cited to a source document, because retrieval returns the passage the answer came from.
- Keep retrieval when the graph is too small to justify the machinery, because building an encoder pipeline for a small graph costs more than it saves.
- Keep retrieval when you need to see exactly what the system used, because a retrieved passage is inspectable in a way that encoded knowledge is not.
- Run a retrieval baseline on your own questions before committing to the parametric route, so the choice rests on your numbers and not on the paper's claims.

## Check before you ship

- Confirm the graph size and the VRAM used were measured on your own setup, and attribute the paper's example figures to the paper when you quote them.
- Confirm you have a test for answers that need a citation, and that the system says so when it cannot provide one.
- Confirm you know how a knowledge update flows through the system, and that you have timed it end to end.
- Confirm the comparison against a retrieval baseline on the same questions is written down, with the questions and the results committed beside it.
- Confirm the latency and memory were measured on the deployment target, not on a developer machine.
