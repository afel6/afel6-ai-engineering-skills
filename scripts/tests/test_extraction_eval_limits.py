"""Tests for the size limits of scripts/extraction-eval.py.

Expected behaviour comes from structured-extraction/references/evaluation.md:
a model's output is judged by the checks and never stops the run, and a
prediction nested more than 100 levels deep (the record itself is level 1)
is an EXT-03 finding scored as an empty record. A large enum is read once
per schema, so the work grows with the enum plus the values, not their
product; that is measured as a count of calls, never as a duration.
"""

import json
from unittest import mock

from test_extraction_eval import EXT, Case, gold_row, pred_row

UNTYPED = {"type": "object", "properties": {"v": {}}}
PARSER_DEEP = 1400   # deeper than Python's recursion limit, shallow enough for the JSON parser


def nested(levels):
    return "[" * levels + "]" * levels


class LargeEnums(Case):
    def test_a_large_enum_is_read_once_not_once_per_value(self):
        size = 200
        codes = [f"code{i:04d}" for i in range(size)]
        schema = {"type": "object",
                  "properties": {"codes": {"type": "array", "items": {"type": "string", "enum": codes}}}}
        gold = [gold_row(key, {"codes": codes}) for key in ("a", "b")]
        values = 2 * 2 * size   # every code of both records, in gold and in predictions
        with mock.patch.object(EXT, "canon", wraps=EXT.canon) as counted:
            code, result, err = self.evaluate(gold, [pred_row(r["id"], r["record"]) for r in gold], schema=schema)
        self.assertEqual(code, 0, err)
        self.assertEqual(result["fields"]["codes"]["tp"], 2 * size)
        self.assertLess(counted.call_count, 10 * (size + values))

    def test_each_schema_keeps_its_own_enum(self):
        def schema(codes):
            return {"type": "object", "properties": {"c": {"type": "string", "enum": codes}}}
        gold, pred = [gold_row("a", {"c": "A"})], [pred_row("a", {"c": "A"})]
        code, _, err = self.evaluate(gold, pred, schema=schema(["A", "B"]))
        self.assertEqual(code, 0, err)
        code, result, err = self.evaluate(gold, pred, schema=schema(["B"]))
        self.assertEqual(code, 1, err)
        self.assertIn("EXT-01", self.ids(result, "FAIL"))


class DeepOutput(Case):
    def test_deeply_nested_model_output_is_a_finding_not_a_stopped_run(self):
        gold = [gold_row("a", {"v": "x"}, "x"), gold_row("b", {"v": "x"}, "x")]
        good = json.dumps(pred_row("b", {"v": "x"}))
        cases = {
            "record": ['{"id": "a", "record": {"v": %s}}' % nested(PARSER_DEEP), good],
            "raw": [json.dumps({"id": "a", "raw": '{"v": %s}' % nested(PARSER_DEEP)}), good],
        }
        for label, pred in cases.items():
            with self.subTest(label):
                code, result, err = self.evaluate(gold, pred, schema=UNTYPED)
                self.assertEqual(code, 1, err)
                self.assertIn("EXT-03", self.ids(result, "WARN"))
                self.assertEqual((result["records"], result["valid"]), (2, 1))

    def test_deeply_nested_evidence_is_a_finding_not_a_stopped_run(self):
        gold = [gold_row("a", {"v": "x"}, "x")]
        pred = ['{"id": "a", "record": {"v": "x"}, "evidence": {"v": %s}}' % nested(PARSER_DEEP)]
        code, result, err = self.evaluate(gold, pred, schema=UNTYPED)
        self.assertEqual(code, 0, err)
        self.assertIn("EXT-08", self.ids(result, "WARN"))
        self.assertEqual(result["valid"], 1)

    def test_nesting_limit_is_one_hundred_levels_counting_the_record(self):
        gold = [gold_row("a", {"v": "x"})]
        for lists, valid in ((99, 1), (100, 0)):
            with self.subTest(levels=lists + 1):
                pred = ['{"id": "a", "record": {"v": %s}}' % nested(lists)]
                code, result, err = self.evaluate(gold, pred, "--min-valid", "0", schema=UNTYPED)
                self.assertEqual(code, 0, err)
                self.assertEqual(result["valid"], valid)
                self.assertEqual("EXT-03" in self.ids(result, "WARN"), not valid)
