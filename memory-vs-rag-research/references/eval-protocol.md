# Evaluation protocol: knowledge in the model vs a keyword floor and your RAG pipeline

- Build a fixed fact set first, and commit it beside the results, so the
  comparison can be re-run by anyone. The set is one JSON object per line:
  question, answer, facts, and an optional split of train or held_out.
  Use at least 100 questions and at least 20 held out. Leave split out and
  the script below holds out every fifth item instead, deterministically.
- Write split as exactly train or held_out. Any other value ("test",
  "heldout") stops the run with its line number. A file with no held_out
  question scores nothing, so the script prints one line and exits 1. An
  empty question or answer, or one question listed with two different
  answers, stops the run the same way.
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
  question is never admitted because the baseline passes it.
- Run the baseline before you build anything: `python "${CLAUDE_SKILL_DIR}/scripts/memory-eval.py" facts.jsonl`. It ranks every fact by keyword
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
- Tokenise and normalise with the shared tokeniser in `${CLAUDE_SKILL_DIR}/scripts/unicode_tokens.py`. It keeps ASCII letters a-z, digits 0-9 and the Arabic block U+0600-U+06FF only, so an Arabic answer matches by the same verbatim rule as an English one: Arabic words and Eastern Arabic numerals count as tokens, and no diacritic or letter-variant normalisation is applied. Every other character is dropped, including accented Latin letters (é becomes nothing) and the CJK, Cyrillic, Greek and Indic scripts. An expected answer that loses letters or digits this way is rejected, not scored, because a dropped answer would match outputs it does not appear in.
- The sign is part of the number. An expected answer of "-10" matches
  only a negative number: "+10" does not earn credit for "-10", and a
  bare "10" never matches "-10". A bare expected number matches the
  same value with no sign or an explicit "+". The minus sign U+2212
  ("−10") counts as "-".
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
  prose, not a unit — "10 patients" still matches "10". A compound
  unit ("mg/dL", "km/h", "mg/day") is its own unit: "10 mg/dL" does
  not earn credit for "10 mg", so write the expected answer with the
  compound unit when the fact carries one. The scorer does not
  understand numbers written as words ("ten") or units outside the
  list, and it does not convert compound units.
- Write the expected answer with its unit when the fact carries one.
  If the fact says "the dose is 10 mg", the expected answer must be
  "10 mg", not "10" — a bare expected answer cannot match a number
  that carries a unit, so the question would score 0 by construction
  no matter what either system retrieves.
- Score a negated answer as wrong, even when the expected text appears
  in it. "not 10" fails for an expected answer of "10", and "it is not
  Cardionex" fails for "Cardionex": the scorer looks for a negation
  word (not, no, never, n't and the others in NEGATION_WORDS) before
  the match in the same clause, at most two words away. A negation
  after the match or further before it does not count, so "Cardionex
  has no known interaction with warfarin" still matches "Cardionex".
  One form after the match does count, a denial of the answer itself:
  "10 mg is not the dose" fails for "10 mg" and "Tripoli isn't the
  capital" fails for "Tripoli". Pass the question to answer_matches
  when you have it: under a question that holds a negation ("Which
  planet is not a gas giant?"), "Mars is not a gas giant" is the answer.
  It is a word-distance heuristic, not a scope analysis; the script
  docstring lists its limits under "Limits of the negation rule".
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
- Run your production RAG pipeline as a third arm on the same held-out split, and score it with score_generated_answer using the documents it retrieved as docs_cited.
- The command line scores only the keyword floor. Score the memory
  model and your RAG pipeline with
  score_generated_answer(answer, item, docs_cited) in
  `${CLAUDE_SKILL_DIR}/scripts/memory-eval.py`. docs_cited is the list of document names the
  system cited or retrieved, spelled as the doc names in the item's
  documents field. It returns answer_correct, source_covered and
  joint_success; source_covered is None for an item with a flat facts
  list. The file name has a hyphen, so load it by path, and give
  split_items the same held_out_every as the floor run's
  --held-out-every (default 5). Save this as score.py, replace
  run_your_system with a call to your arm, and run
  `python score.py "${CLAUDE_SKILL_DIR}/scripts/memory-eval.py"`:

  ```python
  import importlib.util, sys
  spec = importlib.util.spec_from_file_location("memory_eval", sys.argv[1])
  me = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(me)
  _, held_out = me.split_items(me.load_factset("facts.jsonl"), held_out_every=5)
  for item in held_out:
      answer, docs_cited = run_your_system(item["question"])
      print(item["question"], me.score_generated_answer(answer, item, docs_cited))
  ```
- The bar is whatever the baseline scores on the frozen set, on each
  axis separately — and the bar is joint success, not answer accuracy
  alone. The memory model must beat the baseline's joint success on
  both axes on the same frozen questions, and report all three results
  beside the baseline's — if it answers better while covering fewer
  sources, the memory advantage it claims is not demonstrated, and
  beating the keyword floor shows only that the memory model clears a
  minimum bar: the advantage over RAG is shown only by beating your own
  RAG pipeline's joint success on the same frozen questions, scored with
  score_generated_answer. That target is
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
