# Structured Retrieval

Use this skill whenever the user builds, changes or reviews a retrieval system over long structured documents, such as books, filings, manuals or reports, and especially when flat vector chunking keeps losing context or returning fragments that do not answer the question. It covers structure aware retrieval: using a document's own Table of Contents and headings as the addressing scheme instead of arbitrary chunks, and measuring whether that change actually helps.

The two sources behind this skill are STAIR, a generative retrieval system from IBM Research described in the paper by Kumar and colleagues, arXiv:2609.03874, and PageIndex, a vectorless reasoning based retrieval engine described on its site, in its GitHub repo and in a Medium article by Vishal Mysore. Attribute every figure below to its source, and never present a reported figure as a measured fact about the user's own system.

## How structure aware retrieval differs from flat chunking

- Start from the document's own structure instead of cutting the text into flat arbitrary chunks.
- Know that standard RAG breaks documents into flat text chunks, and the write-up gives 500 tokens as its example size, then matches those chunks by vector similarity.
- Know that flat chunking often destroys global context, because a chunk carries no record of where it sits in the document or what surrounds it.
- Know that flat chunking can cause the "lost in the middle" problem, where relevant material buried in the middle of a long context gets ignored.
- Use the document's Table of Contents tree as the primary addressing scheme, so retrieval returns entire structured sections rather than fragments.
- Retrieve a whole section when the question needs the section, and let the section's headings carry the context that a flat chunk would lose.
- Constrain generation to valid section titles when the system generates an answer, so the model cannot invent a section that does not exist.
- Use a trie data structure to enforce that constraint when the implementation needs one, because the write-up names a trie as the mechanism STAIR often uses.
- Know that the paper reports hallucination rates of less than 0.05 percent for STAIR, compared with higher rates in traditional setups, and treat that figure as the paper's claim, not as a result measured on the user's documents. The paper's own code and benchmark links point at an anonymous review-time address that no longer answers, so nobody outside IBM can re-run the benchmark from released artifacts — the figure is the paper's report, and it cannot be reproduced from the paper alone.
- Know that the paper reports 82.6 percent Recall at 1 for STAIR on the SearchTome benchmark, which the paper describes as 18 books across 6 domains, and treat that figure as the paper's claim, verified against the paper itself (arXiv:2609.03874) but not measured on the user's documents.
- Know that PageIndex takes a different route to the same idea: it reads documents the way a person reads them, reasoning over the structure instead of relying on vectors, and its site claims 98.7 percent accuracy on FinanceBench. That figure is the vendor's own claim on its GitHub README, not an independent measurement, and an independent replication by agent-engineering.ch measured 87 percent on FinanceBench, so treat 98.7 percent as a claim to test, not as a result.
- Keep the retrieval traceable, so every answer can point to the exact section it came from, because traceability is the point of mirroring how a person reads a document.

## Choose structure when the document has structure

- Prefer structure aware retrieval for long structured documents, such as books, filings, manuals and reports, where headings already mark the ideas.
- Prefer it when the question needs a whole section rather than a fragment, for example a chapter summary, a policy explanation or a procedure.
- Prefer it when flat retrieval keeps failing with "lost in the middle" symptoms, and split that symptom into its two failure modes before choosing a fix, because they need different tests and different fixes. Poor retrieval rank means the evidence was never retrieved: test the passage's rank in the returned list, and fix it by improving retrieval — better chunking, a section tree, or a reranker. A model overlooking evidence already in context means the passage WAS retrieved and the answer ignored it: test it by placing the passage in the context and confirming the answer uses it, and fix it by improving the prompt or the answer step, not the retriever. A rank test cannot catch an in-context miss, and a prompt fix cannot rescue a passage that was never retrieved.
- Prefer it when the user needs explainable retrieval, where the answer must show which section it came from and why that section was chosen.
- Prefer it when the document set is stable enough to parse once, so the section tree can be built at ingestion time and reused for every query.
- Know that building the section tree costs a full read of every document, so on a large multi-document corpus the tree build is expensive: use hybrid vector search first to narrow the corpus to a few documents, then build and navigate the tree inside those documents, and measure the build cost beside the retrieval gain before committing to a tree over the whole corpus.
- Check that the documents actually have reliable headings before committing to this approach, because the whole method rests on the structure being real.

## Stay with vector search when there is no structure

- Keep flat vector search for unstructured text with no headings, such as chat logs, raw notes or freeform prose, because there is no tree to retrieve from.
- Keep it for short documents, where a single chunk already holds the whole answer and a section tree adds nothing.
- Keep it for queries that need a single fact, such as a number, a date or a name, because retrieving a whole section wastes context on material the answer does not need.
- Keep it for mixed collections where only some documents have structure, and use structure only for the documents that have it.
- Combine the two when the collection is mixed: retrieve sections for structured documents and chunks for the rest, and measure which path wins per query type.
- Do not force a heading tree onto text that has none, because invented structure is worse than no structure.

## Apply the idea without the full system

- Build a section tree from headings before changing anything else, using the document's own Table of Contents or its heading levels.
- Store each section with its full path in the tree, such as chapter, section and subsection, so the retriever knows where every section sits.
- Record form_type and filing_date in the metadata of every section that comes from a filing, beside the section path, so the retriever can tell an original filing from its amendment.
- Retrieve whole sections instead of flat chunks, and pass the section path with the text so the model sees the context the headings carry.
- Prefer the latest amendment at retrieval time: when two sections cover the same company and fiscal period, keep only the one from the filing with the newer filing_date, or the 10-K/A over the 10-K, and drop the superseded section from the candidate list before ranking, so the superseded version can never outrank the restatement. Log every superseded section you drop, because a dropped section is evidence you chose, not evidence you lost.
- Constrain generated answers to real section titles, and reject any answer that cites a section that does not exist in the tree.
- Keep the section tree beside the vector index, not instead of it, until measurement shows which one answers the user's questions better.
- Add a fallback to flat chunk retrieval for queries that match no section well, and log every fallback so the gap stays visible.
- Add a cited-subsection fallback for a correct section that exceeds the context budget: when the right section is too long to fit, return the cited subsection — the part of the section the citation points to — instead of dropping the section or truncating blindly. The fallback triggers when the retrieved section's length exceeds the context budget for the answer step; it returns the subsection named by the citation, heading path plus the passage around the cited lines, with the section path attached, so the answer stays grounded in the cited part. Log the fallback, because a subsection is narrower evidence than the whole section.
- For a new question, where no citation exists yet to name the subsection, select the child passage before the answer has a citation: match the question's key terms against the section's subsection headings and the first lines of each subsection, pick the subsection whose heading and opening lines best match the question, then verify it answers the question before returning it — read the passage and check it contains the answer, instead of returning the best-matching heading on faith. If no subsection answers the question, fall back to flat chunk retrieval and log it.
- Keep the ingestion script that builds the tree in the repo, so the tree is reproducible from the source files alone.

## Measure before you believe any reported figure

- Build a golden question set on the user's own documents before trusting any figure from a write-up or a product site.
- Measure Recall at 1 on that set, because the paper's headline figure for STAIR is Recall at 1, and the user's number must be measured the same way to mean anything.
- Measure section retrieval and answer support as two separate numbers, because they are two different failures. Section retrieval is the share of questions where the retriever returned the right section. Answer support is the share of answers whose cited passage actually supports the specific claim being scored. A passage in the right section that does not support the claim earns no support credit — location alone is not support. Report both, side by side, on the same question set.
- Include a case with a long correct section: the section was retrieved, but the answer missed evidence buried inside it. That is a support failure, not a retrieval failure, and a single combined score would hide it. A worked example on a 20-question set: 17 questions retrieved the right section (85 percent section retrieval), but only 12 answers cited a passage that supports the specific claim being scored (60 percent answer support) — the other 5 cited passages from inside the right section that did not support the claim, so the bottleneck is support, not retrieval, and the fix is in generation, not in the retriever.
- Report the set size, the document count and the split beside every number, and never quote a figure without them.
- Compare structure aware retrieval against the existing flat baseline on the same questions, and keep both numbers side by side — both the section-retrieval number and the answer-support number, for each system.
- Treat a near perfect reported score as a claim to test, not as a result, and re-run the evaluation on the user's own documents before repeating the claim.
- Say plainly what a number does not prove, in the same sentence as the number, including whether it was measured on the user's data or only reported by its source.

## This skill ships with no script

- This skill ships with no script. There is no genuine automated check for whether structure aware retrieval beats flat retrieval on the user's documents: a script cannot build a section tree from headings it has never seen, judge whether a retrieved section answers the question, or decide whether a cited passage supports the claim, and a script that pretended to do those things would be dishonest. The checks in this skill are human checks: build the golden set, measure section retrieval and answer support side by side, and read the failures.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
