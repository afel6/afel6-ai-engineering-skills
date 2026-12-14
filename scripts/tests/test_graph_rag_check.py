"""Tests for scripts/graph-rag-check.py, one class per check GRG-01..GRG-11.

Each case runs the checker's main() in process on a small export written to
a temp folder and reads its --json report. The command line, hostile input
and the skill folder are covered in test_graph_rag_check_cli.py.
"""

import contextlib
import copy
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHECKER = os.path.join(REPO_ROOT, "scripts", "graph-rag-check.py")
_MODULE = []


def checker():
    """Load the checker once; a missing script fails the test, never errors it."""
    if not _MODULE:
        if not os.path.isfile(CHECKER):
            raise AssertionError("scripts/graph-rag-check.py does not exist yet")
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("graph_rag_check", CHECKER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULE.append(module)
    return _MODULE[0]


def write_file(folder, name, payload):
    path = os.path.join(folder, name)
    if isinstance(payload, bytes):
        data = payload
    elif isinstance(payload, str):
        data = payload.encode("utf-8")
    elif name.endswith(".jsonl"):
        data = "\n".join(json.dumps(row, ensure_ascii=False) for row in payload).encode("utf-8")
    else:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    with open(path, "wb") as f:
        f.write(data)
    return path


def run(export, eval_rows=None, args=(), export_name="export.json", eval_name="eval.json"):
    """Return (exit code, parsed --json report or None, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as folder:
        argv = [write_file(folder, export_name, export), "--json", *args]
        if eval_rows is not None:
            argv += ["--eval", write_file(folder, eval_name, eval_rows)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = checker().main(argv)
    text = out.getvalue()
    report = json.loads(text) if text.strip() else None
    return code, report, text, err.getvalue()


def ids(report, severity="FAIL"):
    return {f["id"] for f in report["findings"] if f["severity"] == severity}


def messages(report, check_id):
    return " | ".join(f["message"] for f in report["findings"] if f["id"] == check_id)


def good_export():
    """A clean two-level graph: every check passes on it."""
    return {
        "graph_version": 2,
        "chunks": [
            {"id": "c1", "document": "d1"}, {"id": "c2", "document": "d1"},
            {"id": "c3", "document": "d2"}, {"id": "c4", "document": "d2"},
        ],
        "entities": [
            {"id": "e1", "name": "Acme Corp", "type": "organization", "source_chunks": ["c1"], "updated_at": 1},
            {"id": "e2", "name": "Jane Doe", "type": "person", "source_chunks": ["c1", "c2"], "updated_at": 1},
            {"id": "e3", "name": "Berlin", "type": "geo", "source_chunks": ["c3"], "updated_at": 2},
            {"id": "e4", "name": "Globex", "type": "organization", "source_chunks": ["c3", "c4"], "updated_at": 2},
        ],
        "relations": [
            {"id": "r1", "source": "e2", "target": "e1", "type": "works_for", "source_chunks": ["c1"]},
            {"id": "r2", "source": "e1", "target": "e3", "type": "located_in", "source_chunks": ["c3"]},
            {"id": "r3", "source": "e4", "target": "e3", "type": "located_in", "source_chunks": ["c4"]},
        ],
        "communities": [
            {"id": "k0", "level": 0, "parent": None, "members": ["e1", "e2", "e3", "e4"], "updated_at": 2},
            {"id": "k1", "level": 1, "parent": "k0", "members": ["e1", "e2"], "updated_at": 1},
            {"id": "k2", "level": 1, "parent": "k0", "members": ["e3", "e4"], "updated_at": 2},
        ],
        "summaries": [
            {"id": "s0", "community": "k0", "entities": ["e1", "e4"], "source_chunks": ["c1", "c3"], "built_at": 2},
            {"id": "s1", "community": "k1", "entities": ["e1", "e2"], "source_chunks": ["c1", "c2"], "built_at": 2},
            {"id": "s2", "community": "k2", "entities": ["e3", "e4"], "source_chunks": ["c3", "c4"], "built_at": 2},
        ],
    }


def good_eval():
    return [
        {"id": "q1", "scope": "local", "question": "Who does Jane Doe work for?",
         "answers": {"graphrag": {"text": "Acme Corp.", "cited_chunks": ["c1"]},
                     "vector-rag": {"text": "Acme Corp.", "cited_chunks": ["c1"]}}},
        {"id": "q2", "scope": "global", "question": "What are the main themes?",
         "answers": {"graphrag": {"text": "Firms in Berlin.", "cited_summaries": ["s0"]},
                     "vector-rag": {"text": "Globex.", "cited_chunks": ["c3"]}}},
    ]


def mutated(change):
    export = copy.deepcopy(good_export())
    change(export)
    return export


def find(export, section, record_id):
    return next(r for r in export[section] if r["id"] == record_id)


def jsonl_rows(export):
    """The export as JSON Lines rows: a meta line, then one row per record."""
    rows = [{"kind": "meta", "graph_version": export["graph_version"]}]
    for section, kind in (("chunks", "chunk"), ("entities", "entity"), ("relations", "relation"),
                          ("communities", "community"), ("summaries", "summary")):
        rows += [dict(r, kind=kind) for r in export[section]]
    return rows


class GoodExportTest(unittest.TestCase):
    def test_clean_export_and_eval_pass_with_no_finding(self):
        code, report, _, err = run(good_export(), good_eval())
        self.assertEqual(code, 0, err)
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["not_checked"], [])

    def test_jsonl_export_with_meta_line_passes(self):
        code, report, _, err = run(jsonl_rows(good_export()), export_name="export.jsonl")
        self.assertEqual(code, 0, err)
        self.assertEqual(report["failed"], 0)


class Grg01StructureTest(unittest.TestCase):
    def test_entity_without_name_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "entities", "e3").pop("name")))
        self.assertEqual(code, 1)
        self.assertIn("GRG-01", ids(report))

    def test_duplicate_entity_id_fails(self):
        def dup(e):
            e["entities"].append(dict(find(e, "entities", "e1"), name="Other"))
        code, report, _, _ = run(mutated(dup))
        self.assertEqual(code, 1)
        self.assertIn("GRG-01", ids(report))

    def test_boolean_level_is_not_an_integer(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k0").update(level=False)))
        self.assertEqual(code, 1)
        self.assertIn("GRG-01", ids(report))

    def test_float_level_is_not_an_integer(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k1").update(level=1.0)))
        self.assertIn("GRG-01", ids(report))

    def test_record_that_is_not_an_object_fails_without_a_crash(self):
        code, report, _, _ = run(mutated(lambda e: e["entities"].append("e9")))
        self.assertEqual(code, 1)
        self.assertIn("GRG-01", ids(report))

    def test_integer_id_and_its_string_name_one_chunk(self):
        def int_ids(e):
            e["chunks"].append({"id": 41, "document": "d3"})
            find(e, "entities", "e4")["source_chunks"].append("41")
            find(e, "relations", "r3")["source_chunks"].append(41)
        code, report, _, err = run(mutated(int_ids))
        self.assertEqual(code, 0, err + json.dumps(report))

    def test_unknown_top_level_key_is_a_warning_that_strict_fails(self):
        export = mutated(lambda e: e.update(relationships=e.pop("relations")))
        code, report, _, _ = run(export)
        self.assertEqual(code, 0)
        self.assertIn("GRG-01", ids(report, "WARN"))
        self.assertIn("relationships", messages(report, "GRG-01"))
        code, _, _, _ = run(export, args=("--strict",))
        self.assertEqual(code, 1)

    def test_jsonl_unknown_kind_fails_with_its_line_number(self):
        rows = [{"kind": "chunk", "id": "c1"},
                {"kind": "entity", "id": "e1", "name": "A", "type": "t", "source_chunks": ["c1"]},
                {"kind": "edge", "id": "x"}]
        code, report, _, _ = run(rows, export_name="export.jsonl")
        self.assertEqual(code, 1)
        lines = {f["line"] for f in report["findings"] if f["id"] == "GRG-01"}
        self.assertIn(3, lines)

    def test_jsonl_second_meta_line_fails_with_its_line_number(self):
        rows = jsonl_rows(good_export()) + [{"kind": "meta", "graph_version": 2}]
        code, report, _, _ = run(rows, export_name="export.jsonl")
        self.assertEqual(code, 1)
        self.assertIn(len(rows), {f["line"] for f in report["findings"] if f["id"] == "GRG-01"})

    def test_jsonl_meta_line_with_a_text_graph_version_fails(self):
        rows = jsonl_rows(good_export())
        rows[0]["graph_version"] = "two"
        code, report, _, _ = run(rows, export_name="export.jsonl")
        self.assertEqual(code, 1)
        self.assertIn(1, {f["line"] for f in report["findings"] if f["id"] == "GRG-01"})

    def test_boolean_entity_id_is_not_an_id(self):
        def change(e):
            e["entities"].append({"id": True, "name": "Initech", "type": "organization", "source_chunks": ["c1"]})
        code, report, _, _ = run(mutated(change))
        self.assertEqual(code, 1)
        self.assertIn("GRG-01", ids(report))

    def test_empty_chunk_id_is_not_an_id(self):
        code, report, _, _ = run(mutated(lambda e: e["chunks"].append({"id": "", "document": "d3"})))
        self.assertEqual(code, 1)
        self.assertIn("GRG-01", ids(report))

    def test_one_id_in_two_sections_passes(self):
        code, report, _, err = run(mutated(lambda e: e["chunks"].append({"id": "e1", "document": "d3"})))
        self.assertEqual(code, 0, err + json.dumps(report))

    def test_jsonl_line_that_is_not_an_object_fails_with_its_line_number(self):
        rows = jsonl_rows(good_export())
        rows.insert(3, 5)
        code, report, _, err = run(rows, export_name="export.jsonl")
        self.assertEqual(code, 1, err)
        self.assertIn(4, {f["line"] for f in report["findings"] if f["id"] == "GRG-01"})


class Grg02ProvenanceTest(unittest.TestCase):
    def test_entity_with_no_source_chunk_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "entities", "e2").update(source_chunks=[])))
        self.assertEqual(code, 1)
        self.assertIn("GRG-02", ids(report))

    def test_relation_citing_a_missing_chunk_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "relations", "r2").update(source_chunks=["c9"])))
        self.assertIn("GRG-02", ids(report))
        self.assertIn("c9", messages(report, "GRG-02"))

    def test_entity_citing_a_deleted_chunk_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "chunks", "c2").update(deleted=True)))
        self.assertEqual(code, 1)
        self.assertIn("GRG-02", ids(report))
        self.assertIn("e2", messages(report, "GRG-02"))


class Grg03DanglingTest(unittest.TestCase):
    def test_relation_to_a_missing_target_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "relations", "r1").update(target="e9")))
        self.assertEqual(code, 1)
        self.assertIn("GRG-03", ids(report))

    def test_relation_from_a_missing_source_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "relations", "r3").update(source="e9")))
        self.assertIn("GRG-03", ids(report))


class Grg04DuplicateTest(unittest.TestCase):
    def add_entity(self, name, entity_type="organization"):
        def change(e):
            e["entities"].append({"id": "e9", "name": name, "type": entity_type, "source_chunks": ["c1"]})
        return mutated(change)

    def test_case_spacing_and_punctuation_variant_is_a_warning(self):
        code, report, _, _ = run(self.add_entity("ACME  corp."))
        self.assertEqual(code, 0)
        self.assertIn("GRG-04", ids(report, "WARN"))
        code, _, _, _ = run(self.add_entity("ACME  corp."), args=("--strict",))
        self.assertEqual(code, 1)

    def test_accent_variant_is_a_warning(self):
        def change(e):
            find(e, "entities", "e2")["name"] = "José Díaz"
            e["entities"].append({"id": "e9", "name": "Jose Diaz", "type": "Person", "source_chunks": ["c2"]})
        code, report, _, _ = run(mutated(change))
        self.assertIn("GRG-04", ids(report, "WARN"))

    def test_arabic_name_with_and_without_vowel_marks_is_a_warning(self):
        def change(e):
            find(e, "entities", "e2")["name"] = "مُحَمَّد"
            e["entities"].append({"id": "e9", "name": "محمد", "type": "person",
                                  "source_chunks": ["c2"]})
        code, report, _, err = run(mutated(change))
        self.assertEqual(code, 0, err)
        self.assertIn("GRG-04", ids(report, "WARN"))

    def assert_duplicate_people(self, name, other):
        def change(e):
            find(e, "entities", "e2")["name"] = name
            e["entities"].append({"id": "e9", "name": other, "type": "person", "source_chunks": ["c2"]})
        code, report, _, err = run(mutated(change))
        self.assertEqual(code, 0, err)
        self.assertIn("GRG-04", ids(report, "WARN"), json.dumps(report))

    def test_names_equal_after_case_folding_are_a_warning(self):
        self.assert_duplicate_people("Straße", "STRASSE")

    def test_arabic_name_with_and_without_tatweel_is_a_warning(self):
        self.assert_duplicate_people("محمد", "مـحـمـد")

    def test_cyrillic_short_i_and_plain_i_are_a_warning(self):
        self.assert_duplicate_people("Мой Банк", "Мои Банк")

    def test_greek_name_with_and_without_its_accent_is_a_warning(self):
        self.assert_duplicate_people("Αθήνα", "Αθηνα")

    def test_hebrew_name_with_and_without_vowel_points_is_a_warning(self):
        self.assert_duplicate_people("שָׁלוֹם", "שלום")

    def test_indic_and_thai_names_that_differ_in_vowel_signs_are_not_duplicates(self):
        def change(e):
            find(e, "entities", "e2")["name"] = "जैन"
            e["entities"] += [{"id": f"e{n}", "name": name, "type": "person", "source_chunks": ["c2"]}
                              for n, name in ((7, "जून"), (8, "जान"),
                                              (9, "กิน"), (10, "กุน"))]
        code, report, _, err = run(mutated(change))
        self.assertEqual(code, 0, err)
        self.assertNotIn("GRG-04", ids(report, "WARN"), messages(report, "GRG-04"))

    def test_indic_name_and_its_punctuated_variant_are_duplicates(self):
        def change(e):
            find(e, "entities", "e2")["name"] = "जैन"
            e["entities"].append({"id": "e9", "name": "जैन.", "type": "person", "source_chunks": ["c2"]})
        code, report, _, _ = run(mutated(change))
        self.assertIn("GRG-04", ids(report, "WARN"))

    def mutually_distinct(self, count):
        """count entities with one name, each marking every other as distinct_from."""
        names = [f"d{i}" for i in range(count)]
        return mutated(lambda e: e["entities"].extend(
            {"id": i, "name": "Initech", "type": "organization", "source_chunks": ["c1"],
             "distinct_from": [j for j in names if j != i]} for i in names))

    def test_group_of_more_than_fifty_is_reported_whole_without_the_pair_test(self):
        code, report, _, _ = run(self.mutually_distinct(51))
        self.assertIn("GRG-04", ids(report, "WARN"))
        code, report, _, _ = run(self.mutually_distinct(50))
        self.assertNotIn("GRG-04", ids(report, "WARN"))

    def test_pair_marked_distinct_on_one_side_is_not_a_duplicate(self):
        export = self.add_entity("acme corp")
        find(export, "entities", "e9")["distinct_from"] = ["e1"]
        find(export, "communities", "k0")["members"].append("e9")
        code, report, _, _ = run(export, args=("--strict",))
        self.assertEqual(code, 0, json.dumps(report))

    def test_pair_marked_distinct_on_the_earlier_side_only_is_not_a_duplicate(self):
        export = self.add_entity("acme corp")
        find(export, "entities", "e1")["distinct_from"] = ["e9"]
        find(export, "communities", "k0")["members"].append("e9")
        code, report, _, _ = run(export, args=("--strict",))
        self.assertEqual(code, 0, json.dumps(report))

    def test_distinct_from_one_entity_does_not_cover_a_third(self):
        export = self.add_entity("acme corp")
        find(export, "entities", "e9")["distinct_from"] = ["e1"]
        export["entities"].append({"id": "e10", "name": "ACME Corp", "type": "organization", "source_chunks": ["c1"]})
        code, report, _, _ = run(export)
        self.assertIn("GRG-04", ids(report, "WARN"))
        self.assertIn("e10", messages(report, "GRG-04"))

    def test_same_name_with_another_type_is_not_a_duplicate(self):
        code, report, _, _ = run(self.add_entity("Berlin", "organization"))
        self.assertNotIn("GRG-04", ids(report, "WARN"))

    def test_neighbouring_identifiers_are_not_duplicates(self):
        def change(e):
            find(e, "entities", "e4")["name"] = "X117"
            e["entities"].append({"id": "e9", "name": "X118", "type": "organization", "source_chunks": ["c4"]})
        code, report, _, _ = run(mutated(change))
        self.assertNotIn("GRG-04", ids(report, "WARN"))


class Grg05MembershipTest(unittest.TestCase):
    def test_member_that_is_not_an_entity_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k2")["members"].append("e9")))
        self.assertEqual(code, 1)
        self.assertIn("GRG-05", ids(report))

    def test_entity_in_two_communities_of_one_level_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k2")["members"].append("e1")))
        self.assertIn("GRG-05", ids(report))
        self.assertIn("e1", messages(report, "GRG-05"))

    def test_community_with_no_member_fails(self):
        def change(e):
            e["communities"].append({"id": "k3", "level": 1, "parent": "k0", "members": []})
        code, report, _, _ = run(mutated(change))
        self.assertIn("GRG-05", ids(report))

    def test_member_listed_twice_in_one_community_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k1")["members"].append("e1")))
        self.assertEqual(code, 1)
        self.assertIn("GRG-05", ids(report))
        self.assertIn("e1", messages(report, "GRG-05"))

    def test_entity_in_no_level_zero_community_is_a_warning(self):
        def change(e):
            e["entities"].append({"id": "e9", "name": "Initech", "type": "organization", "source_chunks": ["c1"]})
        code, report, _, _ = run(mutated(change))
        self.assertEqual(code, 0)
        self.assertIn("GRG-05", ids(report, "WARN"))
        self.assertIn("e9", messages(report, "GRG-05"))
        code, _, _, _ = run(mutated(change), args=("--strict",))
        self.assertEqual(code, 1)


class Grg06HierarchyTest(unittest.TestCase):
    def test_missing_parent_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k1").update(parent="k7")))
        self.assertEqual(code, 1)
        self.assertIn("GRG-06", ids(report))

    def test_child_two_levels_below_its_parent_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k2").update(level=2)))
        self.assertIn("GRG-06", ids(report))

    def test_top_level_community_with_a_parent_fails(self):
        def change(e):
            e["communities"].append({"id": "k9", "level": 0, "parent": "k0", "members": ["e9"]})
            e["entities"].append({"id": "e9", "name": "Initech", "type": "organization", "source_chunks": ["c4"]})
        code, report, _, _ = run(mutated(change))
        self.assertIn("GRG-06", ids(report))

    def test_lower_level_community_with_no_parent_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "communities", "k1").update(parent=None)))
        self.assertIn("GRG-06", ids(report))

    def test_child_member_outside_its_parent_fails(self):
        def change(e):
            find(e, "communities", "k0")["members"].remove("e4")
        code, report, _, _ = run(mutated(change))
        self.assertIn("GRG-06", ids(report))
        self.assertIn("e4", messages(report, "GRG-06"))


class Grg07SummaryTest(unittest.TestCase):
    def test_summary_of_an_unknown_community_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s2").update(community="k7")))
        self.assertEqual(code, 1)
        self.assertIn("GRG-07", ids(report))

    def test_summary_naming_a_non_member_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s1").update(entities=["e1", "e4"])))
        self.assertIn("GRG-07", ids(report))

    def test_summary_citing_a_chunk_outside_its_community_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s1").update(source_chunks=["c1", "c4"])))
        self.assertIn("GRG-07", ids(report))
        self.assertIn("c4", messages(report, "GRG-07"))

    def test_summary_with_no_source_chunk_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s0").update(source_chunks=[])))
        self.assertIn("GRG-07", ids(report))

    def test_summary_naming_no_entity_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s1").update(entities=[])))
        self.assertEqual(code, 1)
        self.assertIn("GRG-07", ids(report))

    def test_summary_citing_a_deleted_chunk_fails(self):
        def change(e):
            find(e, "chunks", "c2").update(deleted=True)
            find(e, "entities", "e2").update(source_chunks=["c1"])
        code, report, _, _ = run(mutated(change))
        self.assertIn("GRG-07", ids(report))
        self.assertNotIn("GRG-02", ids(report))

    def test_chunk_cited_by_a_relation_between_two_members_is_evidence(self):
        def change(e):
            e["chunks"].append({"id": "c5", "document": "d1"})
            e["relations"].append({"id": "r4", "source": "e2", "target": "e1", "type": "knows",
                                   "source_chunks": ["c5"]})
            find(e, "summaries", "s1").update(source_chunks=["c1", "c5"])
        code, report, _, err = run(mutated(change))
        self.assertEqual(code, 0, err + json.dumps(report))
        self.assertNotIn("GRG-07", ids(report))

    def test_chunk_cited_by_a_relation_with_one_end_outside_is_not_evidence(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s1").update(source_chunks=["c1", "c3"])))
        self.assertEqual(code, 1)
        self.assertIn("GRG-07", ids(report))
        self.assertIn("c3", messages(report, "GRG-07"))

    def test_community_without_a_summary_is_a_warning(self):
        code, report, _, _ = run(mutated(lambda e: e["summaries"].pop()))
        self.assertEqual(code, 0)
        self.assertIn("GRG-07", ids(report, "WARN"))


class Grg08StalenessTest(unittest.TestCase):
    def test_summary_older_than_its_community_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s2").update(built_at=1)))
        self.assertEqual(code, 1)
        self.assertIn("GRG-08", ids(report))

    def test_summary_older_than_a_member_entity_fails(self):
        def change(e):
            find(e, "entities", "e2").update(updated_at=2)
            find(e, "summaries", "s1").update(built_at=1)
        code, report, _, _ = run(mutated(change))
        self.assertIn("GRG-08", ids(report))
        self.assertIn("e2", messages(report, "GRG-08"))

    def test_summary_built_at_the_same_version_passes(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s1").update(built_at=1)))
        self.assertEqual(code, 0, json.dumps(report))

    def test_summary_from_a_later_version_than_the_graph_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s0").update(built_at=3)))
        self.assertIn("GRG-08", ids(report))

    def test_chunk_updated_after_the_graph_version_fails(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "chunks", "c1").update(updated_at=3)))
        self.assertEqual(code, 1)
        self.assertIn("GRG-08", ids(report))
        self.assertIn("c1", messages(report, "GRG-08"))

    def test_export_without_versions_names_the_check_as_not_run(self):
        def strip(e):
            e.pop("graph_version")
            for section in ("entities", "communities", "summaries"):
                for record in e[section]:
                    record.pop("updated_at", None)
                    record.pop("built_at", None)
        code, report, _, _ = run(mutated(strip))
        self.assertEqual(code, 0)
        self.assertIn("GRG-08", report["not_checked"])

    def test_summary_without_built_at_in_a_versioned_graph_is_a_warning(self):
        code, report, _, _ = run(mutated(lambda e: find(e, "summaries", "s2").pop("built_at")))
        self.assertEqual(code, 0)
        self.assertIn("GRG-08", ids(report, "WARN"))
        self.assertNotIn("GRG-08", report["not_checked"])


class Grg09EvalCoverageTest(unittest.TestCase):
    def test_local_questions_only_fails(self):
        code, report, _, _ = run(good_export(), [good_eval()[0]])
        self.assertEqual(code, 1)
        self.assertIn("GRG-09", ids(report))
        self.assertIn("global", messages(report, "GRG-09"))

    def test_global_questions_only_fails(self):
        code, report, _, _ = run(good_export(), [good_eval()[1]])
        self.assertIn("GRG-09", ids(report))

    def test_scope_outside_local_and_global_fails(self):
        rows = good_eval()
        rows[1]["scope"] = "Global"
        code, report, _, _ = run(good_export(), rows)
        self.assertIn("GRG-09", ids(report))

    def test_duplicate_question_id_fails(self):
        rows = good_eval()
        rows[1]["id"] = "q1"
        code, report, _, _ = run(good_export(), rows)
        self.assertIn("GRG-09", ids(report))

    def test_blank_question_text_fails(self):
        rows = good_eval()
        rows[0]["question"] = "  "
        code, report, _, _ = run(good_export(), rows)
        self.assertEqual(code, 1)
        self.assertIn("GRG-09", ids(report))
        self.assertIn("no question text", messages(report, "GRG-09"))

    def test_question_without_an_id_fails(self):
        rows = good_eval()
        extra = copy.deepcopy(rows[0])
        extra.pop("id")
        rows.append(extra)
        code, report, _, _ = run(good_export(), rows)
        self.assertEqual(code, 1)
        self.assertIn("GRG-09", ids(report))
        self.assertIn("questions[2]", messages(report, "GRG-09"))

    def test_eval_as_object_with_questions_and_as_jsonl_both_pass(self):
        code, _, _, err = run(good_export(), {"questions": good_eval()})
        self.assertEqual(code, 0, err)
        code, _, _, err = run(good_export(), good_eval(), eval_name="eval.jsonl")
        self.assertEqual(code, 0, err)

    def test_without_eval_the_eval_checks_are_named_as_not_run(self):
        code, report, _, _ = run(good_export())
        self.assertEqual(code, 0)
        self.assertTrue({"GRG-09", "GRG-10", "GRG-11"} <= set(report["not_checked"]))


class Grg10EvalCitationTest(unittest.TestCase):
    def cite(self, system, **answer):
        rows = good_eval()
        rows[0]["answers"][system] = dict({"text": "Acme Corp."}, **answer)
        return rows

    def test_answer_citing_a_missing_chunk_fails(self):
        code, report, _, _ = run(good_export(), self.cite("graphrag", cited_chunks=["c9"]))
        self.assertEqual(code, 1)
        self.assertIn("GRG-10", ids(report))

    def test_answer_citing_a_deleted_chunk_fails(self):
        def change(e):
            find(e, "chunks", "c2").update(deleted=True)
            find(e, "entities", "e2").update(source_chunks=["c1"])
            find(e, "summaries", "s1").update(source_chunks=["c1"])
        code, report, _, _ = run(mutated(change), self.cite("graphrag", cited_chunks=["c2"]))
        self.assertEqual(ids(report), {"GRG-10"})

    def test_answer_citing_an_unknown_summary_fails(self):
        code, report, _, _ = run(good_export(), self.cite("graphrag", cited_summaries=["s9"]))
        self.assertIn("GRG-10", ids(report))

    def test_answer_with_no_citation_fails(self):
        code, report, _, _ = run(good_export(), self.cite("vector-rag"))
        self.assertIn("GRG-10", ids(report))
        self.assertIn("vector-rag", messages(report, "GRG-10"))

    def test_answer_with_empty_text_fails(self):
        code, report, _, _ = run(good_export(), self.cite("vector-rag", text="", cited_chunks=["c1"]))
        self.assertEqual(code, 1)
        self.assertEqual(ids(report), {"GRG-10"})
        self.assertIn("vector-rag", messages(report, "GRG-10"))

    def test_cited_chunks_that_is_not_a_list_fails(self):
        code, report, _, _ = run(good_export(), self.cite("graphrag", cited_chunks="c1"))
        self.assertEqual(code, 1)
        self.assertIn("GRG-10", ids(report))
        self.assertIn("must be a list of ids", messages(report, "GRG-10"))


class Grg11BaselineTest(unittest.TestCase):
    def test_one_system_only_is_a_warning(self):
        rows = good_eval()
        for row in rows:
            row["answers"].pop("vector-rag")
        code, report, _, _ = run(good_export(), rows)
        self.assertEqual(code, 0)
        self.assertIn("GRG-11", ids(report, "WARN"))

    def test_question_missing_one_system_answer_fails(self):
        rows = good_eval()
        rows[1]["answers"].pop("vector-rag")
        code, report, _, _ = run(good_export(), rows)
        self.assertEqual(code, 1)
        self.assertIn("GRG-11", ids(report))
        self.assertIn("q2", messages(report, "GRG-11"))

    def test_one_system_that_skips_a_question_fails(self):
        rows = good_eval()
        for row in rows:
            row["answers"].pop("vector-rag")
        rows[1].pop("answers")
        code, report, _, _ = run(good_export(), rows)
        self.assertEqual(code, 1)
        self.assertIn("GRG-11", ids(report))
        self.assertIn("q2", messages(report, "GRG-11"))

    def test_questions_with_no_answers_leave_the_comparison_not_run(self):
        rows = good_eval()
        for row in rows:
            row.pop("answers")
        code, report, _, _ = run(good_export(), rows)
        self.assertEqual(code, 0)
        self.assertIn("GRG-11", report["not_checked"])


if __name__ == "__main__":
    unittest.main()
