"""Max-test regression tests, group gC, part 2: rag-route-check.py,
doc-layout-check.py and memory-eval.py.

Every test here failed on the tree before the fix it names, unless its
docstring says "guard". Each test builds its input in a temp folder and
runs the script as a subprocess with PYTHONIOENCODING=utf-8. Run from
the repo root:

    python3 -m unittest scripts.tests.test_max_gC_layout_route_memory -v
"""

import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, ".."))
REPO = os.path.normpath(os.path.join(SCRIPTS, ".."))
ROUTE = os.path.join(SCRIPTS, "rag-route-check.py")
LAYOUT = os.path.join(SCRIPTS, "doc-layout-check.py")
MEMORY = os.path.join(SCRIPTS, "memory-eval.py")
BOM = b"\xef\xbb\xbf"


def run(script, argv, timeout=120):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run([sys.executable, script] + list(argv), capture_output=True,
                          env=env, timeout=timeout)
    return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"))


def run_file(script, name, data, *args):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name)
        if not isinstance(data, (bytes, str)):
            data = json.dumps(data, ensure_ascii=False)
        if isinstance(data, str):
            data = data.encode("utf-8")
        with open(path, "wb") as f:
            f.write(data)
        return run(script, [path] + list(args))


def load(script, name):
    spec = importlib.util.spec_from_file_location(name, script)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------
# rag-route-check.py
# --------------------------------------------------------------------------
RECORD = {
    "question_set": "support-golden-240",
    "n_questions": 240,
    "current_pattern": "keyword",
    "candidate_pattern": "hybrid",
    "baseline": {"pattern": "keyword", "correct": 171, "n_questions": 240,
                 "latency_p50_ms": 85, "cost_per_query_usd": 0.0004},
    "candidate": {"pattern": "hybrid", "correct": 198, "n_questions": 240,
                  "latency_p50_ms": 310, "cost_per_query_usd": 0.0031},
    "thresholds": {"min_quality_gain": 12, "max_latency_p50_ms": 800,
                   "max_cost_per_query_usd": 0.01, "pre_registered": True},
    "decision": "adopt",
    "run_id": "run-2026-11-18-b",
}


def record(**changes):
    """RECORD with overrides; a__b=value sets RECORD[a][b]; None deletes."""
    r = copy.deepcopy(RECORD)
    for path, value in changes.items():
        keys = path.split("__")
        node = r
        for k in keys[:-1]:
            node = node[k]
        if value is None:
            node.pop(keys[-1], None)
        else:
            node[keys[-1]] = value
    return r


def route(data, *args):
    return run_file(ROUTE, "route.json", data, *args)


class RouteCheck(unittest.TestCase):
    def test_utf8_byte_order_mark_is_read_as_utf8(self):
        """T1: was "FAIL ROUTE-01 routing record could not be read"."""
        rc, out, err = route(BOM + json.dumps(RECORD).encode())
        self.assertEqual(rc, 0, out + err)
        self.assertIn("ROUTE-06", out)

    def test_negative_minimum_gain_cannot_adopt_a_loss(self):
        """T2: min_quality_gain -20 let "adopt" pass with a candidate
        that answers 11 fewer questions than the baseline."""
        rc, out, err = route(record(candidate__correct=160, thresholds__min_quality_gain=-20))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("ROUTE-04", out)
        self.assertIn("'min_quality_gain' is negative", out)

    def test_negative_latency_or_cost_cap_fails_even_on_keep(self):
        """T2: a negative cap is not a threshold, whatever the decision."""
        for key in ("max_latency_p50_ms", "max_cost_per_query_usd"):
            with self.subTest(key=key):
                rc, out, err = route(record(**{f"thresholds__{key}": -1, "decision": "keep"}))
                self.assertEqual(rc, 1, out + err)
                self.assertIn(f"'{key}' is negative", out)

    def test_minimum_gain_written_as_a_rate_fails(self):
        """T3: min_quality_gain is a count of correct answers. 0.05
        (meant as five points) let a gain of one answer adopt."""
        rc, out, err = route(record(candidate__correct=172, thresholds__min_quality_gain=0.05))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("ROUTE-04", out)
        self.assertIn("count of correct answers", out)

    def test_adopt_with_no_gain_and_no_saving_fails(self):
        """T4: with min_quality_gain 0, a slower and dearer candidate
        with the same correct count was adopted."""
        rc, out, err = route(record(candidate__correct=171, thresholds__min_quality_gain=0))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("ROUTE-05", out)
        self.assertIn("gains no correct answers", out)

    def test_adopt_with_no_gain_but_cheaper_and_faster_passes(self):
        """Guard: equal quality at lower cost is a reason to adopt."""
        rc, out, err = route(record(candidate__correct=171, candidate__latency_p50_ms=60,
                                    candidate__cost_per_query_usd=0.0002,
                                    thresholds__min_quality_gain=0))
        self.assertEqual(rc, 0, out + err)

    def test_candidate_that_is_the_baseline_pattern_fails(self):
        """T5: both arms named "keyword": nothing was compared."""
        rc, out, err = route(record(candidate__pattern="Keyword", candidate_pattern="keyword"))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("ROUTE-03", out)
        self.assertIn("same pattern", out)

    def test_candidate_pattern_must_match_the_measured_arm(self):
        """T5: the record says the candidate is "graph" but the arm
        that was measured is "hybrid"."""
        rc, out, err = route(record(candidate_pattern="graph"))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("ROUTE-03", out)
        self.assertIn("candidate_pattern is 'graph' but the candidate arm measured 'hybrid'", out)

    def test_record_n_questions_must_be_a_number(self):
        """T6: "n_questions": "240" skipped the count cross-check."""
        rc, out, err = route(record(n_questions="250"))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("ROUTE-03", out)
        self.assertIn("n_questions is not a number", out)

    def test_missing_run_id_or_question_set_warns(self):
        """T7: the run id is what lets anyone re-check the record, and
        the record passed --strict without one."""
        for key in ("run_id", "question_set"):
            with self.subTest(key=key):
                rc, out, err = route(record(**{key: None}), "--strict")
                self.assertEqual(rc, 1, out + err)
                self.assertIn(f"no '{key}'", out)
                rc, out, err = route(record(**{key: None}))
                self.assertEqual(rc, 0, out + err)

    def test_honest_record_and_skill_example_still_pass_strict(self):
        """Guard."""
        rc, out, err = route(RECORD, "--strict")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = run(ROUTE, ["--self-test"])
        self.assertEqual(rc, 0, out + err)

    def test_skill_text_names_the_new_rules(self):
        """T2-T7 (doc): SKILL.md states the rules the script enforces,
        and the reference no longer points "below" at a section above."""
        with open(os.path.join(REPO, "rag-patterns", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        self.assertIn("count of correct answers", skill)
        self.assertIn("negative", skill)
        with open(os.path.join(REPO, "rag-patterns", "references", "structured-retrieval.md"), encoding="utf-8") as f:
            ref = f.read()
        self.assertNotIn("Build the tree below", ref)


# --------------------------------------------------------------------------
# doc-layout-check.py
# --------------------------------------------------------------------------
def block(i, text, x0, y0, x1, y1, type="text", conf=0.96, col=None, with_id=True, **extra):
    b = {"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "type": type}
    if with_id:
        b["id"] = f"b{i}"
    if conf is not None:
        b["confidence"] = conf
    if col is not None:
        b["column"] = col
    b.update(extra)
    return b


def table():
    cells = []
    for r in range(3):
        for c in range(3):
            cells.append({"row": r, "col": c, "x0": 72 + c * 150, "y0": 300 + r * 22,
                          "x1": 72 + (c + 1) * 150, "y1": 300 + (r + 1) * 22,
                          "text": ("Item", "Qty", "Price")[c] if r == 0 else str(r * 10 + c)})
    return {"id": "t1", "x0": 72, "y0": 300, "x1": 522, "y1": 366, "cells": cells}


def page(no=1, with_id=True):
    return {"page": no, "blocks": [
        block(1, "Annual Report 2024", 72, 40, 540, 60, type="header", with_id=with_id),
        block(2, "1. Overview", 72, 80, 540, 100, with_id=with_id),
        block(3, "Revenue grew eight percent on stronger demand in the north.", 72, 110, 540, 150, with_id=with_id),
        block(4, "Costs fell as the Tripoli plant reached full capacity.", 72, 160, 540, 200, with_id=with_id),
        block(5, "", 72, 300, 522, 366, type="table", with_id=with_id),
        block(6, "", 72, 400, 400, 560, type="figure", with_id=with_id),
        block(7, "Figure 1: Revenue by region.", 72, 566, 400, 580, type="caption", with_id=with_id),
        block(8, "Page 1", 280, 760, 330, 775, type="footer", with_id=with_id),
    ], "tables": [table()],
        "figures": [{"id": "f1", "x0": 72, "y0": 400, "x1": 400, "y1": 560}],
        "captions": [{"id": "c1", "text": "Figure 1: Revenue by region.", "x0": 72, "y0": 566, "x1": 400, "y1": 580}]}


def doc(*pages):
    return {"doc_id": "report-2024", "pages": list(pages) or [page()]}


def layout(data, *args):
    return run_file(LAYOUT, "layout.json", data, *args)


class LayoutCheck(unittest.TestCase):
    def assert_refused(self, data, *needles, args=()):
        rc, out, err = layout(data, *args)
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("internal error", err)
        for needle in needles:
            self.assertIn(needle, out)
        return out

    def test_utf8_byte_order_mark_is_read_as_utf8(self):
        """L1: was "FAIL DOC-06 layout file could not be read"."""
        rc, out, err = layout(BOM + json.dumps(doc()).encode())
        self.assertEqual(rc, 0, out + err)
        self.assertIn("DOC-07", out)

    def test_blocks_without_ids_do_not_overlap_by_100_percent(self):
        """L2: geometry was keyed by block id, so every block without
        an id shared one box and an honest page "overlapped by 100%"."""
        rc, out, err = layout(doc(page(with_id=False)))
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("DOC-01", out)

    def test_two_blocks_with_one_id_keep_their_own_boxes(self):
        """L2: a repeated id made the second block's box replace the
        first, which hid a real overlap between the first and a third."""
        p = page()
        p["blocks"][3]["id"] = "b2"            # b4 takes b2's id
        p["blocks"][2].update(y0=90, y1=120)   # b3 now sits on b2
        out = self.assert_refused(doc(p), "DOC-01")
        self.assertIn("text blocks 'b2' and 'b3' on page 1 overlap by 50%", out)
        self.assertNotIn("100%", out)

    def test_overlap_between_blocks_without_ids_is_still_found(self):
        """Guard for L2: a real overlap fails, and the blocks are named
        by position."""
        p = page(with_id=False)
        p["blocks"][2].update(y0=85, y1=99)
        out = self.assert_refused(doc(p), "DOC-01", "block 2", "block 3")

    def test_full_width_heading_between_two_column_bands_is_not_interleaving(self):
        """L3: columns 1, 2, a full-width heading, then columns 1, 2
        again is the correct reading order of a two-band page; it was
        reported as "column 1 reappears after column 2"."""
        p = {"page": 1, "blocks": [
            block(1, "Methods text one.", 72, 72, 290, 300, col=1),
            block(2, "Methods text two.", 310, 72, 540, 300, col=2),
            block(3, "2. Results", 72, 320, 540, 340),
            block(4, "Results text one.", 72, 360, 290, 600, col=1),
            block(5, "Results text two.", 310, 360, 540, 600, col=2),
        ]}
        rc, out, err = layout(doc(p))
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("DOC-02", out)

    def test_interleaved_columns_still_fail(self):
        """Guard for L3: rows read across both columns, with or without
        a narrow block in between, are still interleaved."""
        p = {"page": 1, "blocks": [
            block(1, "Left one.", 72, 72, 290, 180, col=1),
            block(2, "Right one.", 310, 72, 540, 180, col=2),
            block(3, "Note.", 72, 190, 200, 200),
            block(4, "Left two.", 72, 210, 290, 400, col=1),
            block(5, "Right two.", 310, 210, 540, 400, col=2),
        ]}
        self.assert_refused(doc(p), "DOC-02")
        del p["blocks"][2]
        self.assert_refused(doc(p), "DOC-02")

    def test_confidence_on_a_0_to_100_scale_fails(self):
        """L4: "confidence": 97 passed (97 is not below 0.80) and so
        did 12, which on that scale is a block nobody should trust."""
        p = page()
        p["blocks"][2]["confidence"] = 12
        self.assert_refused(doc(p), "DOC-06", "not a number between 0 and 1")

    def test_negative_string_and_boolean_confidence_fail(self):
        """L4: -1 only warned, and "0.97" and true were ignored."""
        for value in (-1, "0.97", True):
            with self.subTest(value=value):
                p = page()
                p["blocks"][2]["confidence"] = value
                self.assert_refused(doc(p), "DOC-06", "not a number between 0 and 1")

    def test_unknown_block_type_fails_instead_of_hiding_text(self):
        """L5: a block typed "paragraph" was exempt from the overlap
        check, so two paragraphs printed on top of each other passed."""
        p = page()
        p["blocks"][2].update(type="paragraph", y0=85, y1=99)
        p["blocks"][1]["type"] = "paragraph"
        self.assert_refused(doc(p), "DOC-06", "unknown block type 'paragraph'")

    def test_table_without_a_box_fails(self):
        """L6: a table with no usable box skipped the "cell outside the
        table" check without a word."""
        p = page()
        for key in ("x0", "y0", "x1", "y1"):
            del p["tables"][0][key]
        self.assert_refused(doc(p), "DOC-03", "has no usable bounding box")

    def test_malformed_parts_are_findings_not_crashes(self):
        """L7: each of these ended with exit 3 "internal error"."""
        def with_block(value):
            p = page()
            p["blocks"].append(value)
            return doc(p)

        def with_page(**changes):
            p = page()
            p.update(changes)
            return doc(p)

        def null_text_overlap():
            p = page()
            p["blocks"][1]["text"] = None
            p["blocks"][2].update(text=None, y0=85, y1=99)
            return doc(p)

        def cell_row_list():
            p = page()
            p["tables"][0]["cells"][0]["row"] = [0]
            return doc(p)

        def block_id_list():
            p = page()
            p["blocks"][1]["id"] = ["b", 2]
            p["blocks"][2].update(y0=85, y1=99)
            return doc(p)

        cases = [
            ("a block that is a string", with_block("stray text"), "DOC-06"),
            ("a block that is null", with_block(None), "DOC-06"),
            ("overlapping blocks with null text", null_text_overlap(), "DOC-01"),
            ("tables is an object", with_page(tables={"t1": {}}), "DOC-03"),
            ("a table that is a string", with_page(tables=["t1"]), "DOC-03"),
            ("a cell that is a string", with_page(tables=[dict(table(), cells=["Item"])]), "DOC-03"),
            ("a cell row that is a list", cell_row_list(), "DOC-03"),
            ("a block id that is a list", block_id_list(), "DOC-01"),
            ("a block id that is a list, no overlap", with_page(blocks=[dict(page()["blocks"][1], id=["b", 2])]), "DOC-06"),
            ("figures is a number", with_page(figures=3), "DOC-06"),
            ("captions is a number", with_page(captions=3), "DOC-06"),
        ]
        for name, data, check in cases:
            with self.subTest(name=name):
                self.assert_refused(data, check)

    def test_low_confidence_block_with_null_text_warns(self):
        """L7: an honest figure block with "text": null and a low
        confidence crashed while the warning was being written."""
        p = page()
        p["blocks"][5].update(text=None, confidence=0.41)
        rc, out, err = layout(doc(p))
        self.assertEqual(rc, 0, out + err)
        self.assertIn("DOC-05", out)

    def test_deeply_nested_file_is_a_finding(self):
        """L8: 100,000 opening brackets ended with exit 3."""
        rc, out, err = layout("[" * 100000)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("DOC-06", out)
        self.assertNotIn("internal error", err)

    def test_page_listed_twice_warns(self):
        """L9: the same page number twice means a page was parsed
        twice (or two pages share a label); --strict let it pass."""
        rc, out, err = layout(doc(page(1), page(1)), "--strict")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("page 1 is listed 2 times", out)
        rc, out, err = layout(doc(page(1), page(2)), "--strict")
        self.assertEqual(rc, 0, out + err)

    def test_floor_or_distance_that_is_not_a_usable_number_is_refused(self):
        """L10: --min-confidence nan silenced every low-confidence
        warning, 80 (for 0.80) warned on every block, and
        --caption-distance inf linked any caption to any figure."""
        p = page()
        p["blocks"][2]["confidence"] = 0.2
        for flag, value in (("--min-confidence", "nan"), ("--min-confidence", "80"),
                            ("--min-confidence", "-1"), ("--caption-distance", "inf"),
                            ("--caption-distance", "nan"), ("--caption-distance", "-5")):
            with self.subTest(flag=flag, value=value):
                rc, out, err = layout(doc(p), flag, value)
                self.assertEqual(rc, 2, out + err)
                self.assertIn("argument " + flag, err)
        rc, out, err = layout(doc(p), "--min-confidence", "0.5", "--caption-distance", "0")
        self.assertIn(rc, (0, 1), out + err)

    def test_honest_page_and_self_test_still_pass(self):
        """Guard."""
        rc, out, err = layout(doc(), "--strict")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = run(LAYOUT, ["--self-test"])
        self.assertEqual(rc, 0, out + err)

    def test_skill_text_names_the_new_rules(self):
        """L4-L6 (doc): SKILL.md says what the script now refuses."""
        with open(os.path.join(REPO, "document-ingestion-and-ocr", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        self.assertIn("between 0 and 1", skill)
        self.assertIn("unknown block type", skill)


# --------------------------------------------------------------------------
# memory-eval.py
# --------------------------------------------------------------------------
def item(q, a, facts=None, docs=None, split=None):
    r = {"question": q, "answer": a}
    if docs is not None:
        r["documents"] = [{"doc": n, "facts": f} for n, f in docs]
    else:
        r["facts"] = facts
    if split:
        r["split"] = split
    return r


def clinic(n=10, split=True):
    drugs = ["Cardionex", "Amoxil", "Zentrol", "Lumavir", "Pradexa"]
    cities = ["Rovaniemi", "Tripoli", "Izmir", "Sfax", "Oulu"]
    out = []
    for i in range(n):
        d, c = drugs[i % 5], cities[i % 5]
        out.append(item(f"Which drug did Dr. Amara-{i} prescribe?", d,
                        [f"Dr. Amara-{i} prescribed {d}.", f"Dr. Amara-{i} works at Clinic {i}.",
                         f"Clinic {i} is in {c}."],
                        split=("held_out" if i % 5 == 4 else "train") if split else None))
    return out


def jsonl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def memory(rows, *args):
    return run_file(MEMORY, "facts.jsonl", rows if isinstance(rows, (bytes, str)) else jsonl(rows), *args)


class MemoryEvalFiles(unittest.TestCase):
    def assert_refused(self, rows, needle, *args, code=1):
        rc, out, err = memory(rows, *args)
        self.assertEqual(rc, code, out + err)
        self.assertNotIn("internal error", err)
        self.assertIn(needle, err)
        self.assertEqual(out, "")

    def test_utf8_byte_order_mark_is_read_as_utf8(self):
        """M1: was "facts.jsonl:1: invalid JSON: Unexpected UTF-8 BOM"."""
        rc, out, err = memory(BOM + jsonl(clinic()).encode())
        self.assertEqual(rc, 0, out + err)
        self.assertIn("held-out questions: 2", out)

    def test_run_that_scores_no_question_is_not_a_pass(self):
        """M2: with every item in the train split, or three items and
        no split, the run printed "n/a (no questions)" and exit 0."""
        self.assert_refused([dict(r, split="train") for r in clinic()], "no held-out questions")
        self.assert_refused(clinic(3, split=False), "no held-out questions")

    def test_unknown_split_value_is_refused(self):
        """M3: "heldout" and "test" were read as train without a word,
        so the questions meant to be scored were not."""
        for value in ("heldout", "test", "Held_Out", 1):
            with self.subTest(value=value):
                rows = clinic()
                rows[4]["split"] = value
                self.assert_refused(rows, "'split' must be \"train\" or \"held_out\"")

    def test_top_k_below_one_is_refused(self):
        """M4: --top-k 0 scored every question against nothing and
        --top-k -1 dropped the last fact; both exited 0."""
        for value in ("0", "-1"):
            with self.subTest(value=value):
                self.assert_refused(clinic(), "must be 1 or more", "--top-k", value, code=2)

    def test_blank_answer_or_question_is_refused(self):
        """M5: an empty answer on a multi-document question, an answer
        of punctuation only and an empty question were all accepted."""
        multi = item("Which drug did Dr. Amara prescribe, and where is it stocked?", "",
                     docs=[("prescriptions", ["Dr. Amara prescribed Cardionex."]),
                           ("clinics", ["Clinic B stocks Cardionex."])], split="held_out")
        self.assert_refused(clinic() + [multi], "'answer' is empty")
        self.assert_refused(clinic() + [dict(multi, answer="?!")], "'answer' is empty")
        self.assert_refused(clinic() + [item("  ", "Cardionex", ["Dr. Amara prescribed Cardionex."])],
                            "'question' is empty")

    def test_one_question_with_two_answers_is_refused(self):
        """M6: the same question twice with different answers cannot
        both be right; the file was scored as given."""
        rows = clinic() + [item("Which drug did Dr. Amara-4 prescribe?", "Zentrol",
                                ["Dr. Amara-4 prescribed Zentrol."], split="held_out")]
        self.assert_refused(rows, "same question as line 5 with a different answer")

    def test_fact_that_denies_the_answer_is_not_its_carrier(self):
        """M7: a single fact "10 mg is not the dose" was accepted as
        the fact carrying the answer "10 mg"."""
        for answer, fact in (("10 mg", "10 mg is not the dose of Cardionex."),
                             ("Tripoli", "Tripoli is not the capital."),
                             ("Cardionex", "Cardionex isn't the drug Dr. Amara prescribed."),
                             ("طرابلس", "طرابلس ليست العاصمة.")):
            with self.subTest(fact=fact):
                self.assert_refused(clinic() + [item("What is it?", answer, [fact], split="held_out")],
                                    "no fact carries the answer")

    def test_compound_unit_is_not_the_plain_unit(self):
        """M8: "10 mg/dL" (a concentration) was credited for "10 mg"
        (a mass)."""
        self.assert_refused(clinic() + [item("What is the dose?", "10 mg",
                                             ["The level was 10 mg/dL."], split="held_out")],
                            "no fact carries the answer")

    def test_deeply_nested_line_is_refused_in_one_line(self):
        """M9: a line of 100,000 brackets ended with exit 3."""
        self.assert_refused("[" * 100000 + "\n", "invalid JSON")

    def test_honest_sets_still_run(self):
        """Guard: explicit split, default split, and the negation in
        the question case all run."""
        rc, out, err = memory(clinic())
        self.assertEqual(rc, 0, out + err)
        rc, out, err = memory(clinic(split=False))
        self.assertEqual(rc, 0, out + err)
        rows = clinic() + [item("Which planet is not a gas giant?", "Mars",
                                ["Mars is not a gas giant."], split="held_out")]
        rc, out, err = memory(rows)
        self.assertEqual(rc, 0, out + err)


class MemoryEvalAnswerRule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load(MEMORY, "memory_eval_max_gc")

    def test_answer_denied_after_it_is_stated_is_not_credited(self):
        """M7: "X is not the ..." denies X as the answer."""
        for output, expected in (
                ("10 mg is not the dose.", "10 mg"),
                ("10 mg was never the dose.", "10 mg"),
                ("Tripoli is not the capital.", "Tripoli"),
                ("Tripoli isn't the capital of Egypt.", "Tripoli"),
                ("Cardionex was not the drug prescribed.", "Cardionex"),
                ("Cardionex is not correct.", "Cardionex"),
                ("10 is not the right number.", "10"),
                ("طرابلس ليست العاصمة.", "طرابلس")):
            with self.subTest(output=output):
                self.assertFalse(self.mod.answer_matches(output, expected))

    def test_compound_unit_is_not_credited_for_its_first_part(self):
        """M8."""
        self.assertFalse(self.mod.answer_matches("The level was 10 mg/dL.", "10 mg"))
        self.assertFalse(self.mod.answer_matches("It moves at 40 km/h.", "40 km"))
        self.assertFalse(self.mod.answer_matches("The level was 10 mg/dL.", "10"))

    def test_statements_that_only_look_alike_are_still_credited(self):
        """Guard: a negation after the answer that is about something
        else, a clean clause beside a denying one, and plain units."""
        for output, expected in (
                ("Cardionex is not recommended with warfarin.", "Cardionex"),
                ("Cardionex has no known interaction with warfarin.", "Cardionex"),
                ("10 mg is not enough for adults; the child dose is 10 mg.", "10 mg"),
                ("The dose is 10 mg. 20 mg is not the dose.", "10 mg"),
                ("Tripoli is the capital, not Benghazi.", "Tripoli"),
                ("The dose is 10 mg daily.", "10 mg"),
                ("The total dose is 10,000 mg.", "10 g"),
                ("The level was 10 mg/dL.", "10 mg/dL")):
            with self.subTest(output=output):
                self.assertTrue(self.mod.answer_matches(output, expected))

    def test_question_with_a_negation_keeps_its_carrier(self):
        """Guard: when the question itself asks for what something is
        not, "Mars is not a gas giant" states the answer."""
        self.assertTrue(self.mod.answer_matches("Mars is not a gas giant.", "Mars",
                                                question="Which planet is not a gas giant?"))
        self.assertFalse(self.mod.answer_matches("Mars is not a gas giant.", "Mars",
                                                 question="Which planet is a gas giant?"))

    def test_docs_state_the_rule(self):
        """M2-M8 (doc): the header and the protocol say what changed."""
        self.assertIn("is not the", self.mod.__doc__)
        self.assertIn("no held-out question", self.mod.__doc__)
        with open(os.path.join(REPO, "memory-vs-rag-research", "references", "eval-protocol.md"), encoding="utf-8") as f:
            protocol = f.read()
        self.assertIn("held_out", protocol)
        self.assertIn("exits 1", protocol)


if __name__ == "__main__":
    unittest.main()
