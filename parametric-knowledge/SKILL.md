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

## Walk one snapshot and one update through the pipeline

- The trial below is fictional and invented for this example, with
  illustrative numbers from a trial on one workstation GPU, not the
  paper's results. It shows the shape of a trial to run, not a
  measurement you can quote. The graph is a small clinic graph: six
  entities (Cardionex, Clinic B, Clinic C, Dr. Amara, patient Lina,
  Rovaniemi) and eight triples: (Dr. Amara, prescribed, Cardionex),
  (Clinic B, stocks, Cardionex), (Clinic B, located-in, Rovaniemi),
  (Clinic C, located-in, Rovaniemi), (Dr. Amara, works-at, Clinic B),
  (patient Lina, treated-by, Dr. Amara), (Cardionex, treats,
  hypertension), (Clinic C, stocks, Amoxil).
- The snapshot is the encoded form of all eight triples, the entries
  the language model attends over. In this toy it is eight encoded
  entries, a few kilobytes. The size grows with the triple count, and
  the paper's example is 1 billion triples in under 20GB of VRAM,
  attributed to the paper. What the snapshot cost to encode, in this
  fictional trial, is about 4 seconds on a single workstation GPU.
  Record encoding time, encoding compute and encoding storage as their
  own budget lines, separate from anything the query costs.
- The query before the update is "Which clinic stocks Cardionex?" and
  the answer is "Clinic B". In this fictional trial the query took
  about 0.4 seconds with the encoded graph held in memory. Keep query
  numbers separate from encoding numbers: query latency, query memory
  and query throughput are one budget, encoding is another.
- The update changes one triple: (Clinic B, stocks, Cardionex) is
  removed and (Clinic C, stocks, Cardionex) is added. What is
  re-encoded is only the two changed triples' entries. What is left
  alone is the other seven triples, which are not re-encoded and not
  re-read. What the update cost, in this fictional trial, is under a
  second, a fraction of the original encoding, because the work scales
  with the change and not with the graph.
- The query after the update is the same question, "Which clinic
  stocks Cardionex?" and the answer is now "Clinic C", with the same
  query latency as before. A second question about an unchanged triple,
  "Where is Clinic B?", still returns "Rovaniemi", which is the check
  that the update did not disturb what it should not have touched.
- One unchanged control is not enough for the claim that nothing else
  changed: check at least three unchanged answers, each about a
  different triple and covering a different part of the graph — the
  location of a clinic, the doctor's workplace, what a drug treats —
  so a single lucky answer cannot carry the claim. The fixture test's
  one control ("Where is Clinic B?") is a smoke check, not the full
  claim; run the full set of controls before you claim nothing else
  changed.
- Run the trial yourself from the reproducible fixture: parametric-knowledge/trial-fixture.json holds the eight triples and the update, and scripts/tests/test_parametric_fixture.py applies the update and asserts seven triples unchanged, one replaced, and the new triple present. Run it with `python3 -m unittest discover -s scripts/tests` from the repo root. If the fixture and the skill ever disagree, the fixture is the record — fix the skill, not the fixture.
- The fixture test goes further than the graph edit: it encodes the snapshot with a stub encoder, answers "Which clinic stocks Cardionex?" before the update (Clinic B) and after it (Clinic C), and confirms "Where is Clinic B?" still returns "Rovaniemi". The encoder in the test is a stand-in — a dictionary lookup standing in for a real encoder — because the test is about the pipeline (update, encode, answer), not about a real model. What it proves is the update workflow: the update changes what the system answers, and nothing else. It does not prove a real encoder behaves this way, and it does not prove adoption: adoption still requires the same trial run with the intended encoder, and the adoption claim is only proven when that trial is repeated with the intended encoder and the answer changes. Run the same trial with your intended encoder before you commit, because a stub that answers from a dictionary cannot tell you whether a real encoder adopts the update.
- Report encoding resources separately from query resources, because
  the paper's reported GPU numbers cover query-time memory and the
  offline encoding cost is not in them. The encoding cost you measure
  yourself — time, compute, storage — is the number that matters for
  your budget, not the paper's query-time figure.
- What this trial shows, and what it does not: it shows the shape of
  the update path on a toy graph — one triple in and one triple out, the
  rest untouched, the answer changes and nothing else does — and that is
  what you should EXPECT to see when you run the same trial on your own
  graph, not proof that it will. It does not prove the method works at
  your scale, or that encoding a billion triples fits your budget. Run
  the same trial on your own graph at your own scale before you commit.

## Choose retrieval instead when it fits better

- Keep retrieval when the knowledge changes often, because editing a document in a retrieval store is simpler than updating knowledge baked into a model or an encoder.
- Keep retrieval when every answer must be cited to a source document, because retrieval returns the passage the answer came from.
- Keep retrieval when the graph is too small to justify the machinery, because building an encoder pipeline for a small graph costs more than it saves.
- Keep retrieval when you need to see exactly what the system used, because a retrieved passage is inspectable in a way that encoded knowledge is not.
- Run a retrieval baseline on your own questions before committing to the parametric route, so the choice rests on your numbers and not on the paper's claims.

## This skill ships with no script

- This skill ships with no standalone checker script. The trial runs from the fixture and its test instead: run `python3 -m unittest discover -s scripts/tests` from the repo root and read the parametric fixture test result, which applies the update and asserts seven triples unchanged, one replaced, and the new triple present. There is no automated check for the paper's scale claims — a billion triples in under 20GB of VRAM is the paper's example, and only a trial on your own graph at your own scale can check it.

## Check before you ship

- Confirm the graph size and the VRAM used were measured on your own setup, and attribute the paper's example figures to the paper when you quote them.
- Confirm you have a test for answers that need a citation, and that the system says so when it cannot provide one.
- Confirm you know how a knowledge update flows through the system, and that you have timed it end to end.
- Confirm the comparison against a retrieval baseline on the same questions is written down, with the questions and the results committed beside it.
- Confirm the latency and memory were measured on the deployment target, not on a developer machine.
