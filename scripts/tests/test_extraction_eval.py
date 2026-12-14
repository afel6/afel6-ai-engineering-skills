"""Tests for scripts/extraction-eval.py, the structured-extraction checker.

Expected behaviour comes from structured-extraction/references/evaluation.md:
the file formats, the schema subset, the normalisation rules, the scoring
rules (a wrong value is one false positive and one false negative, null and
absent are different states, list fields are multisets) and EXT-01 to EXT-09.
Most cases call main() in-process; the console cases start the script.
"""

import copy
import errno
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.dont_write_bytecode = True
REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPT = os.path.join(REPO_ROOT, "scripts", "extraction-eval.py")
RUN_TIMEOUT_SECONDS = 120
BEYOND_DECIMAL = "1e99999999999999999999"   # an exponent no exact decimal can hold

_SPEC = importlib.util.spec_from_file_location("extraction_eval", SCRIPT)
EXT = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(EXT)

SCHEMA = {
    "type": "object",
    "properties": {
        "vendor": {"type": "string"},
        "total": {"type": "number", "minimum": 0},
        "currency": {"type": "string", "enum": ["EUR", "USD"]},
        "issued": {"type": ["string", "null"], "format": "date"},
        "received": {"type": "string"},
        "amount_text": {"type": "string"},
        "po_number": {"type": ["string", "null"]},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["vendor", "total", "currency", "issued", "received", "amount_text", "tags"],
    "additionalProperties": False,
}

BASE = {
    "vendor": "Acme GmbH", "total": 1200, "currency": "EUR", "issued": "2026-03-05",
    "received": "2026-03-06", "amount_text": "1200.00", "tags": ["urgent", "paid"],
}


def record(**changes):
    """BASE with changes; a change to DROP removes the key."""
    out = copy.deepcopy(BASE)
    for key, value in changes.items():
        if value is DROP:
            out.pop(key, None)
        else:
            out[key] = value
    return out


DROP = object()


def run_main(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = EXT.main(args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def path(self, name):
        return os.path.join(self.dir, name)

    def write_lines(self, name, rows):
        """rows: dicts are written as JSON lines, str as they are, bytes as bytes."""
        if isinstance(rows, bytes):
            data = rows
        else:
            parts = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in rows]
            data = ("\n".join(parts) + "\n").encode("utf-8")
        with open(self.path(name), "wb") as handle:
            handle.write(data)
        return self.path(name)

    def files(self, gold, pred, schema=SCHEMA):
        gold_path = self.write_lines("gold.jsonl", gold)
        pred_path = self.write_lines("pred.jsonl", pred)
        if isinstance(schema, (str, bytes)):
            schema_path = self.write_lines("schema.json", schema if isinstance(schema, bytes)
                                           else schema.encode("utf-8"))
        else:
            with open(self.path("schema.json"), "w", encoding="utf-8") as handle:
                json.dump(schema, handle)
            schema_path = self.path("schema.json")
        return gold_path, pred_path, schema_path

    def evaluate(self, gold, pred, *extra, schema=SCHEMA):
        gold_path, pred_path, schema_path = self.files(gold, pred, schema)
        code, out, err = run_main([gold_path, pred_path, "--schema", schema_path, "--json", *extra])
        result = json.loads(out) if code in (0, 1) else None
        return code, result, err

    def ids(self, result, severity=None):
        return [f["id"] for f in result["findings"] if severity in (None, f["severity"])]

    def assertClean2(self, code, out, err):
        self.assertEqual(code, 2, err)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(len([ln for ln in err.splitlines() if ln.strip()]), 1, err)


def gold_row(id_, rec, source=None):
    row = {"id": id_, "record": rec}
    if source is not None:
        row["source"] = source
    return row


def pred_row(id_, rec, evidence=None):
    row = {"id": id_, "record": rec}
    if evidence is not None:
        row["evidence"] = evidence
    return row


class PassAndGoldChecks(Case):
    def test_identical_predictions_pass_with_perfect_scores(self):
        code, result, _ = self.evaluate([gold_row("a", record())], [pred_row("a", record())])
        self.assertEqual(code, 0)
        self.assertEqual(result["valid_rate"], 1.0)
        self.assertEqual(result["record_accuracy"], 1.0)
        self.assertEqual(result["fields"]["vendor"]["f1"], 1.0)
        self.assertEqual(result["fields"]["tags"]["tp"], 2)

    def test_ext01_gold_record_outside_the_schema_fails(self):
        code, result, _ = self.evaluate([gold_row("a", record(total="1200"))], [pred_row("a", record())])
        self.assertEqual(code, 1)
        self.assertIn("EXT-01", self.ids(result, "FAIL"))

    def test_ext02_missing_prediction_fails_and_extra_prediction_warns(self):
        code, result, _ = self.evaluate([gold_row("a", record()), gold_row("b", record())],
                                        [pred_row("a", record())], "--min-valid", "0")
        self.assertEqual(code, 1)
        self.assertIn("EXT-02", self.ids(result, "FAIL"))
        code, result, _ = self.evaluate([gold_row("a", record())],
                                        [pred_row("a", record()), pred_row("zz", record())])
        self.assertEqual(code, 0)
        self.assertIn("EXT-02", self.ids(result, "WARN"))

    def test_whole_number_and_string_ids_name_one_record(self):
        code, result, _ = self.evaluate([gold_row(41, record())], [pred_row("41", record())])
        self.assertEqual(code, 0)
        self.assertEqual(result["records"], 1)
        for spelling, text_id in (("1e2", "100"), ("41.0", "41"), ("4.1e1", "41"), ("-0", "0"), ("-0.0", "0")):
            with self.subTest(spelling):
                line = json.dumps(gold_row("X", record())).replace('"X"', spelling, 1)
                code, result, err = self.evaluate([line], [pred_row(text_id, record())])
                self.assertEqual(code, 0, err)
                self.assertEqual(result["records"], 1)


class ParseAndSchemaChecks(Case):
    def test_ext03_unparsable_outputs_are_reported_and_count_as_invalid(self):
        raws = ["{not json", '{"vendor": "A", "vendor": "B"}', "NaN", "[1, 2]", "[" * 100000,
                '{"total": %s}' % BEYOND_DECIMAL]
        for raw in raws:
            with self.subTest(raw=raw[:20]):
                code, result, _ = self.evaluate([gold_row("a", record())], [{"id": "a", "raw": raw}])
                self.assertEqual(code, 1)
                self.assertIn("EXT-03", self.ids(result, "WARN"))
                self.assertIn("EXT-05", self.ids(result, "FAIL"))
                self.assertEqual(result["valid_rate"], 0.0)

    def test_ext03_null_record_is_no_output(self):
        code, result, _ = self.evaluate([gold_row("a", record())], [pred_row("a", None)])
        self.assertEqual(code, 1)
        self.assertIn("EXT-03", self.ids(result, "WARN"))

    def test_raw_output_that_parses_is_scored(self):
        code, result, _ = self.evaluate([gold_row("a", record())],
                                        [{"id": "a", "raw": json.dumps(record())}])
        self.assertEqual(code, 0)
        self.assertEqual(result["record_accuracy"], 1.0)

    def test_ext04_each_kind_of_schema_violation_is_found(self):
        bad = {
            "enum": record(currency="eur"),
            "boolean is not a number": record(total=True),
            "extra property": record(note="x"),
            "required missing": record(vendor=DROP),
            "minimum": record(total=-1),
            "calendar date": record(issued="2026-02-30"),
            "item type": record(tags=["a", 3]),
            "null where not allowed": record(vendor=None),
        }
        for label, rec in bad.items():
            with self.subTest(label):
                code, result, _ = self.evaluate([gold_row("a", record())], [pred_row("a", rec)])
                self.assertEqual(code, 1)
                self.assertIn("EXT-04", self.ids(result, "WARN"))
                self.assertEqual(result["valid"], 0)

    def test_ext04_every_other_supported_keyword_is_enforced(self):
        schema = {
            "type": "object",
            "properties": {
                "kind": {"const": "invoice"},
                "pages": {"type": "integer", "maximum": 50},
                "code": {"type": "string", "minLength": 2, "maxLength": 4},
                "lines": {"type": "array", "minItems": 1, "maxItems": 2,
                          "items": {"type": "object", "properties": {"sku": {"type": "string"}},
                                    "required": ["sku"], "additionalProperties": False}},
                "at": {"type": "string", "format": "date-time"},
                "ref": {"anyOf": [{"type": "string"}, {"type": "integer"}]},
            },
            "required": ["kind"],
        }
        good = {"kind": "invoice", "pages": 3, "code": "AB", "lines": [{"sku": "x"}],
                "at": "2026-03-05T10:00:00Z", "ref": 7}
        bad = {
            "const": dict(good, kind="receipt"), "maximum": dict(good, pages=51),
            "integer": dict(good, pages=2.5), "minLength": dict(good, code="A"),
            "maxLength": dict(good, code="ABCDE"), "minItems": dict(good, lines=[]),
            "maxItems": dict(good, lines=[{"sku": "a"}] * 3), "nested required": dict(good, lines=[{}]),
            "nested extra": dict(good, lines=[{"sku": "a", "qty": 1}]),
            "date-time needs an offset": dict(good, at="2026-03-05T10:00:00"),
            "date-time needs T, not a space": dict(good, at="2026-03-05 10:00:00Z"),
            "date-time impossible hour": dict(good, at="2026-03-05T25:00:00Z"),
            "date-time offset hour above 23": dict(good, at="2016-12-31T23:59:59+24:00"),
            "date-time offset minute above 59": dict(good, at="2026-03-05T10:00:00+23:99"),
            "anyOf": dict(good, ref=True),
        }
        code, result, _ = self.evaluate([gold_row("a", good)], [pred_row("a", good)], schema=schema)
        self.assertEqual(code, 0, result["findings"])
        for label, rec in bad.items():
            with self.subTest(label):
                code, result, _ = self.evaluate([gold_row("a", good)], [pred_row("a", rec)], schema=schema)
                self.assertEqual(result["valid"], 0, label)
                self.assertIn("EXT-04", self.ids(result, "WARN"))

    def test_year_0000_is_a_valid_rfc_3339_year(self):
        schema = copy.deepcopy(SCHEMA)
        schema["properties"]["received"] = {"type": "string", "format": "date-time"}
        rec = record(issued="0000-02-29", received="0000-02-29T12:00:00Z")
        code, result, _ = self.evaluate([gold_row("a", rec)], [pred_row("a", rec)], schema=schema)
        self.assertEqual(code, 0, result["findings"])
        code, result, _ = self.evaluate([gold_row("a", record(issued="0001-02-29"))], [pred_row("a", record())])
        self.assertIn("EXT-01", self.ids(result, "FAIL"))

    def test_whole_float_is_a_valid_integer_and_null_is_allowed_by_type_list(self):
        schema = copy.deepcopy(SCHEMA)
        schema["properties"]["total"] = {"type": "integer"}
        code, result, _ = self.evaluate([gold_row("a", record())],
                                        [pred_row("a", record(total=1200.0, issued=None))],
                                        schema=schema)
        self.assertEqual(result["valid"], 1, result["findings"])
        self.assertEqual(result["fields"]["total"]["tp"], 1)

    def test_invalid_prediction_is_scored_as_an_empty_record(self):
        code, result, _ = self.evaluate([gold_row("a", record())],
                                        [pred_row("a", record(currency="eur"))], "--min-valid", "0")
        self.assertEqual(code, 0)
        self.assertEqual(result["fields"]["vendor"]["tp"], 0)
        self.assertEqual(result["fields"]["vendor"]["fn"], 1)

    def test_ext05_min_valid_gate(self):
        gold = [gold_row("a", record()), gold_row("b", record())]
        pred = [pred_row("a", record()), pred_row("b", record(currency="eur"))]
        code, result, _ = self.evaluate(gold, pred)
        self.assertEqual(code, 1)
        self.assertEqual(result["valid_rate"], 0.5)
        self.assertIn("EXT-05", self.ids(result, "FAIL"))
        code, result, _ = self.evaluate(gold, pred, "--min-valid", "0.5")
        self.assertEqual(code, 0)
        code, result, _ = self.evaluate(gold, pred, "--min-valid", "0.5", "--strict")
        self.assertEqual(code, 1)


class FieldScores(Case):
    def test_ext06_wrong_value_is_one_false_positive_and_one_false_negative(self):
        gold = [gold_row(i, record()) for i in "abcd"]
        pred = [pred_row("a", record()), pred_row("b", record()),
                pred_row("c", record(vendor="Other")), pred_row("d", record(vendor=None))]
        schema = copy.deepcopy(SCHEMA)
        schema["properties"]["vendor"] = {"type": ["string", "null"]}
        code, result, _ = self.evaluate(gold, pred, schema=schema)
        vendor = result["fields"]["vendor"]
        self.assertEqual((vendor["tp"], vendor["fp"], vendor["fn"]), (2, 1, 2))
        self.assertAlmostEqual(vendor["precision"], 2 / 3, places=4)
        self.assertAlmostEqual(vendor["recall"], 0.5, places=4)
        self.assertAlmostEqual(vendor["f1"], 4 / 7, places=4)

    def test_ext06_null_and_absent_are_different_states(self):
        code, result, _ = self.evaluate([gold_row("a", record())], [pred_row("a", record(po_number=None))])
        po = result["fields"]["po_number"]
        self.assertEqual((po["tp"], po["fp"], po["fn"]), (0, 0, 0))
        self.assertEqual(po["null_absent_mismatches"], 1)
        self.assertEqual(result["record_accuracy"], 0.0)
        self.assertIn("EXT-06", self.ids(result, "WARN"))

    def test_ext06_min_f1_gate_per_field_and_for_every_field(self):
        gold = [gold_row("a", record(po_number="PO-1")), gold_row("b", record(po_number="PO-2"))]
        pred = [pred_row("a", record(po_number="PO-1")), pred_row("b", record(vendor="X", po_number="PO-2"))]
        code, result, _ = self.evaluate(gold, pred, "--min-f1", "vendor=0.9")
        self.assertEqual(code, 1)
        self.assertIn("EXT-06", self.ids(result, "FAIL"))
        code, _, _ = self.evaluate(gold, pred, "--min-f1", "vendor=0.5", "--min-f1", "total=1")
        self.assertEqual(code, 0)
        code, result, _ = self.evaluate(gold, pred, "--min-f1", "0.4")
        self.assertEqual(code, 0, result["findings"])
        code, _, _ = self.evaluate(gold, pred, "--min-f1", "0.9")
        self.assertEqual(code, 1)
        code, result, _ = self.evaluate(gold, pred, "--min-f1", "0.9", "--min-f1", "vendor=0.5")
        self.assertEqual(code, 0, result["findings"])

    def test_ext06_gate_on_a_field_with_no_value_anywhere_fails(self):
        code, result, _ = self.evaluate([gold_row("a", record())], [pred_row("a", record())],
                                        "--min-f1", "po_number=0.5")
        self.assertEqual(code, 1)
        self.assertIsNone(result["fields"]["po_number"]["f1"])

    def test_list_fields_are_matched_as_multisets(self):
        code, result, _ = self.evaluate([gold_row("a", record(tags=["a", "b", "b"]))],
                                        [pred_row("a", record(tags=["b", "a", "c"]))])
        tags = result["fields"]["tags"]
        self.assertEqual((tags["tp"], tags["fp"], tags["fn"]), (2, 1, 1))
        code, result, _ = self.evaluate([gold_row("a", record(tags=["x", "y"]))],
                                        [pred_row("a", record(tags=["y", "x"]))])
        self.assertEqual(result["fields"]["tags"]["correct"], 1)

    def test_ext07_record_accuracy_gate(self):
        gold = [gold_row("a", record()), gold_row("b", record())]
        pred = [pred_row("a", record()), pred_row("b", record(vendor="X"))]
        code, result, _ = self.evaluate(gold, pred, "--min-record-accuracy", "0.6")
        self.assertEqual(code, 1)
        self.assertEqual(result["record_accuracy"], 0.5)
        self.assertIn("EXT-07", self.ids(result, "FAIL"))
        code, _, _ = self.evaluate(gold, pred, "--min-record-accuracy", "0.5")
        self.assertEqual(code, 0)


class PerRecordFile(Case):
    def test_per_record_lines_mark_valid_and_fully_correct_records(self):
        gold = [gold_row("a", record()), gold_row("b", record()), gold_row(7, record())]
        pred = [pred_row("a", record()), pred_row("b", record(vendor="X")),
                pred_row(7, record(currency="eur"))]
        out = self.path("run.jsonl")
        code, _, err = self.evaluate(gold, pred, "--min-valid", "0", "--per-record", out)
        self.assertEqual(code, 0, err)
        with open(out, encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle]
        self.assertEqual(rows, [{"id": "a", "correct": True}, {"id": "b", "correct": False},
                                {"id": "7", "correct": False}])

    def test_per_record_keeps_an_id_that_utf8_cannot_encode(self):
        lone = chr(0xD800)
        out = self.path("run.jsonl")
        code, _, err = self.evaluate([json.dumps(gold_row(lone, record()))], [json.dumps(pred_row(lone, record()))],
                                     "--per-record", out)
        self.assertEqual(code, 0, err)
        with open(out, encoding="utf-8") as handle:
            self.assertEqual([json.loads(line) for line in handle], [{"id": lone, "correct": True}])

    def test_per_record_into_a_missing_folder_exits_2(self):
        code, _, err = self.evaluate([gold_row("a", record())], [pred_row("a", record())],
                                     "--per-record", self.path(os.path.join("no-such-dir", "run.jsonl")))
        self.assertEqual(code, 2, err)

    def assertRefusedAndUnchanged(self, inputs, target):
        before = [self.read_bytes(p) for p in inputs]
        self.assertClean2(*run_main([inputs[0], inputs[1], "--schema", inputs[2], "--per-record", target]))
        self.assertEqual([self.read_bytes(p) for p in inputs], before)

    def read_bytes(self, path):
        with open(path, "rb") as handle:
            return handle.read()

    def test_per_record_naming_an_input_file_exits_2_and_leaves_it_as_it_was(self):
        os.mkdir(self.path("sub"))
        respelled = os.path.join(self.dir, "sub", "..", "gold.jsonl")
        targets = {"gold": self.path("gold.jsonl"), "predictions": self.path("pred.jsonl"),
                   "schema": self.path("schema.json"), "respelled gold": respelled}
        if os.path.normcase("A") == os.path.normcase("a"):
            targets["gold in upper case"] = self.path("GOLD.JSONL")
        for label, target in targets.items():
            with self.subTest(label):
                inputs = self.files([gold_row("a", record())], [pred_row("a", record())])
                self.assertRefusedAndUnchanged(inputs, target)
        with self.subTest("respelled gold, compared by path alone"), \
                mock.patch.object(EXT.os.path, "samefile", side_effect=OSError("no file identity")):
            inputs = self.files([gold_row("a", record())], [pred_row("a", record())])
            self.assertRefusedAndUnchanged(inputs, respelled)

    def test_per_record_naming_a_hard_link_to_an_input_exits_2(self):
        inputs = self.files([gold_row("a", record())], [pred_row("a", record())])
        link = self.path("gold-link.jsonl")
        try:
            os.link(inputs[0], link)
        except OSError as exc:
            self.skipTest(f"this file system makes no hard links ({exc})")
        self.assertRefusedAndUnchanged(inputs, link)

    def test_per_record_file_is_replaced_whole_or_left_as_it_was(self):
        out = self.write_lines("run.jsonl", b"old\n")
        gold, pred = [gold_row("a", record())], [pred_row("a", record())]
        names = ["gold.jsonl", "pred.jsonl", "run.jsonl", "schema.json"]
        with mock.patch.object(EXT.os, "replace", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            code, _, err = self.evaluate(gold, pred, "--per-record", out)
        self.assertClean2(code, "", err)
        self.assertEqual(self.read_bytes(out), b"old\n")
        self.assertEqual(sorted(os.listdir(self.dir)), names)
        code, _, err = self.evaluate(gold, pred, "--per-record", out)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.read_bytes(out), b'{"id": "a", "correct": true}\n')
        self.assertEqual(sorted(os.listdir(self.dir)), names)

    @unittest.skipUnless(os.name == "posix", "file modes are POSIX permission bits")
    def test_per_record_file_gets_the_mode_a_plain_write_would_give(self):
        gold, pred = [gold_row("a", record())], [pred_row("a", record())]
        out = self.path("run.jsonl")
        self.addCleanup(os.umask, os.umask(0o027))
        with self.subTest("a new file: 0o666 less the umask"):
            code, _, err = self.evaluate(gold, pred, "--per-record", out)
            self.assertEqual(code, 0, err)
            self.assertEqual(oct(stat.S_IMODE(os.stat(out).st_mode)), oct(0o640))
        with self.subTest("an existing file keeps its own mode"):
            os.chmod(out, 0o664)
            code, _, err = self.evaluate(gold, pred, "--per-record", out)
            self.assertEqual(code, 0, err)
            self.assertEqual(oct(stat.S_IMODE(os.stat(out).st_mode)), oct(0o664))


class Normalisation(Case):
    def scores(self, field, gold_value, pred_value, *norm):
        code, result, _ = self.evaluate([gold_row("a", record(**{field: gold_value}))],
                                        [pred_row("a", record(**{field: pred_value}))], *norm)
        return result["fields"][field]["tp"]

    def test_exact_by_default_and_case_space_when_declared(self):
        self.assertEqual(self.scores("vendor", "Acme  GmbH", "acme gmbh"), 0)
        self.assertEqual(self.scores("vendor", "Acme  GmbH", "acme gmbh", "--normalize", "vendor=case,space"), 1)
        self.assertEqual(self.scores("vendor", "Acme GmbH", "acme gmbh", "--normalize", "vendor=space"), 0)

    def test_json_numbers_compare_by_value_and_keep_precision(self):
        self.assertEqual(self.scores("total", 1200, 1200.0), 1)
        big_gold = 123456789012345678901234567890
        self.assertEqual(self.scores("total", big_gold, big_gold + 1), 0)
        self.assertEqual(self.scores("total", big_gold, big_gold), 1)
        line = json.dumps(gold_row("a", record())).replace('"total": 1200', '"total": %s')
        code, result, _ = self.evaluate([line % "1e400"], [line % "1.0E+400"])
        self.assertEqual(result["fields"]["total"]["tp"], 1)
        code, result, _ = self.evaluate([line % "1e400"], [line % "1e401"])
        self.assertEqual(result["fields"]["total"]["tp"], 0)

    def test_number_rule_reads_grouped_strings_but_does_not_guess_decimal_commas(self):
        self.assertEqual(self.scores("amount_text", "1200.50", "1,200.5"), 0)
        self.assertEqual(self.scores("amount_text", "1200.50", "1,200.5", "--normalize", "amount_text=number"), 1)
        self.assertEqual(self.scores("amount_text", "1200.50", "1.200,5", "--normalize", "amount_text=number"), 0)
        self.assertEqual(self.scores("amount_text", "-5", "−5", "--normalize", "amount_text=number"), 1)
        self.assertEqual(self.scores("amount_text", "12,00", "1200", "--normalize", "amount_text=number"), 0)

    def test_date_rule_compares_iso_dates_and_instants(self):
        self.assertEqual(self.scores("received", "2026-03-06", "20260306"), 0)
        self.assertEqual(self.scores("received", "2026-03-06", "20260306", "--normalize", "received=date"), 1)
        self.assertEqual(self.scores("received", "2026-03-05T10:00:00+02:00", "2026-03-05T08:00:00Z",
                                     "--normalize", "received=date"), 1)
        self.assertEqual(self.scores("received", "2026-03-06", "06/03/2026", "--normalize", "received=date"), 0)
        self.assertEqual(self.scores("received", "2026-02-30", "20260230", "--normalize", "received=date"), 0)
        self.assertEqual(self.scores("received", "0000-03-05", "00000305", "--normalize", "received=date"), 1)
        long_fraction = "2026-03-05T10:00:00.1234567+02:00"
        self.assertEqual(self.scores("received", long_fraction, "2026-03-05T08:00:00.12345670Z",
                                     "--normalize", "received=date"), 1)
        self.assertEqual(self.scores("received", long_fraction, "2026-03-05T08:00:00.1234568Z",
                                     "--normalize", "received=date"), 0)
        self.assertEqual(self.scores("received", "2026-03-05T10:00:00+22:99", "2026-03-04T10:21:00Z",
                                     "--normalize", "received=date"), 0)

    def test_unicode_rule_joins_nfc_forms_and_drops_format_characters(self):
        decomposed = unicodedata.normalize("NFD", "Müller AG")
        self.assertEqual(self.scores("vendor", "Müller AG", decomposed), 0)
        self.assertEqual(self.scores("vendor", "Müller AG", decomposed, "--normalize", "vendor=unicode"), 1)
        marked = "شركة النور" + chr(0x200F)
        self.assertEqual(self.scores("vendor", "شركة النور", marked), 0)
        self.assertEqual(self.scores("vendor", "شركة النور", marked, "--normalize", "vendor=unicode"), 1)

    def test_rules_apply_to_list_items(self):
        self.assertEqual(self.scores("tags", ["Paid"], ["paid"], "--normalize", "tags=case"), 1)

    def test_non_ascii_and_rtl_values_match_exactly(self):
        self.assertEqual(self.scores("vendor", "شركة النور", "شركة النور"), 1)
        self.assertEqual(self.scores("vendor", "Müller AG", "Muller AG"), 0)


class Evidence(Case):
    SOURCE = "Invoice from Acme\n  GmbH, total 1200.00 EUR. Tags: urgent, paid."

    def test_ext08_quotes_must_occur_in_the_source(self):
        gold = [gold_row("a", record(), self.SOURCE)]
        ok = pred_row("a", record(), {"vendor": "Acme GmbH", "tags": ["urgent", "paid"]})
        code, result, _ = self.evaluate(gold, [ok])
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual((result["quotes_checked"], result["quotes_grounded"]), (3, 3))
        bad = pred_row("a", record(), {"vendor": "Acme Corp", "total": "1200.00 EUR"})
        code, result, _ = self.evaluate(gold, [bad])
        self.assertEqual(code, 1)
        self.assertIn("EXT-08", self.ids(result, "WARN"))
        self.assertIn("EXT-08", self.ids(result, "FAIL"))
        self.assertEqual(result["grounded_rate"], 0.5)
        code, _, _ = self.evaluate(gold, [bad], "--min-grounded", "0.5")
        self.assertEqual(code, 0)

    def test_ext08_case_is_exact_and_rtl_quotes_work(self):
        code, result, _ = self.evaluate([gold_row("a", record(), self.SOURCE)],
                                        [pred_row("a", record(), {"vendor": "acme gmbh"})])
        self.assertEqual(result["quotes_grounded"], 0)
        source = "فاتورة من شركة النور بتاريخ ٥ مارس"
        code, result, _ = self.evaluate([gold_row("a", record(vendor="شركة النور"), source)],
                                        [pred_row("a", record(vendor="شركة النور"), {"vendor": "شركة النور"})])
        self.assertEqual(code, 0, result["findings"])

    def test_ext08_bad_evidence_shapes_are_findings_not_crashes(self):
        for evidence in ({"vendor": ""}, {"vendor": 3}, ["Acme"], {"nope": "Acme GmbH"}):
            with self.subTest(evidence=evidence):
                code, result, _ = self.evaluate([gold_row("a", record(), self.SOURCE)],
                                                [pred_row("a", record(), evidence)])
                self.assertIn(code, (0, 1))
                self.assertIn("EXT-08", self.ids(result))

    def test_ext08_canonically_equal_quotes_are_grounded(self):
        source = unicodedata.normalize("NFC", "Rechnung der Müller AG, Berlin")
        quote = unicodedata.normalize("NFD", "Müller AG")
        code, result, _ = self.evaluate([gold_row("a", record(vendor="Müller AG"), source)],
                                        [pred_row("a", record(vendor="Müller AG"), {"vendor": quote})])
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["quotes_grounded"], 1)

    def test_an_object_quote_is_shown_with_its_number_type(self):
        code, result, _ = self.evaluate([gold_row("a", record(), self.SOURCE)],
                                        [pred_row("a", record(), {"vendor": {"a": 1}})])
        shown = [f["evidence"] for f in result["findings"] if f["id"] == "EXT-08" and f["evidence"]]
        self.assertEqual(shown, ['{"a": 1}'])

    def test_unreadable_evidence_is_not_called_missing(self):
        code, result, _ = self.evaluate([gold_row("a", record(), self.SOURCE)],
                                        [pred_row("a", record(), ["Acme GmbH"])])
        self.assertIn("EXT-08 grounding: no evidence quote could be read", result["not_checked"])

    def test_ext08_no_source_text_is_skipped_not_passed(self):
        code, result, _ = self.evaluate([gold_row("a", record())],
                                        [pred_row("a", record(), {"vendor": "Acme GmbH"})])
        self.assertEqual(code, 0)
        self.assertIn("EXT-08", self.ids(result, "SKIP"))
        self.assertEqual(result["quotes_checked"], 0)
        code, _, _ = self.evaluate([gold_row("a", record())],
                                   [pred_row("a", record(), {"vendor": "Acme GmbH"})], "--min-grounded", "0.9")
        self.assertEqual(code, 1)

    def test_line_separator_in_a_source_stays_on_its_line_and_counts_as_space(self):
        code, result, _ = self.evaluate([gold_row("a", record(), "Acme\u2028GmbH")],
                                        [pred_row("a", record(), {"vendor": "Acme GmbH"})])
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["quotes_grounded"], 1)

    def test_misspelt_keys_are_named_as_not_read(self):
        code, result, _ = self.evaluate([gold_row("a", record(), self.SOURCE)],
                                        [dict(pred_row("a", record()), evidnce={"vendor": "Acme GmbH"})])
        self.assertTrue(any("evidnce" in note for note in result["not_checked"]), result["not_checked"])

    def test_ext09_require_evidence_for_every_stated_value(self):
        gold = [gold_row("a", record(issued=None), self.SOURCE)]
        evidence = {"vendor": "Acme GmbH", "currency": "EUR", "received": "Invoice",
                    "amount_text": "1200.00", "tags": ["urgent", "paid"]}
        code, result, _ = self.evaluate(gold, [pred_row("a", record(issued=None), evidence)],
                                        "--require-evidence")
        self.assertEqual(code, 1)
        failing = [f for f in result["findings"] if f["id"] == "EXT-09"]
        self.assertEqual(len(failing), 1, failing)
        self.assertIn("total", failing[0]["message"])
        evidence["total"] = "1200.00"
        code, result, _ = self.evaluate(gold, [pred_row("a", record(issued=None), evidence)],
                                        "--require-evidence")
        self.assertEqual(code, 0, result["findings"])


class SchemaSubset(Case):
    def test_pydantic_style_defs_ref_and_anyof_null_are_read(self):
        schema = {
            "$defs": {"Currency": {"enum": ["EUR", "USD"], "title": "Currency", "type": "string"}},
            "properties": {
                "currency": {"$ref": "#/$defs/Currency"},
                "po_number": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None},
            },
            "required": ["currency"], "title": "Invoice", "type": "object",
        }
        gold = [gold_row("a", {"currency": "EUR", "po_number": None})]
        code, result, _ = self.evaluate(gold, [pred_row("a", {"currency": "USD", "po_number": 7})],
                                        "--min-valid", "0", schema=schema)
        self.assertEqual(code, 0)
        self.assertEqual(result["valid"], 0)
        self.assertGreaterEqual(len([f for f in result["findings"] if f["id"] == "EXT-04"]), 1)

    def test_branching_anyof_refs_are_validated_once_per_node(self):
        depth = 10
        defs = {f"D{i}": {"anyOf": [{"$ref": f"#/$defs/D{i + 1}"}] * 3} for i in range(depth)}
        defs[f"D{depth}"] = {"type": "string"}
        schema = {"type": "object", "$defs": defs, "properties": {"x": {"$ref": "#/$defs/D0"}}}
        calls = mock.patch.object(EXT, "validate", wraps=EXT.validate)
        with calls as counted:
            code, result, err = self.evaluate([gold_row("a", {"x": 5})], [pred_row("a", {"x": "s"})], schema=schema)
        self.assertEqual(code, 1, err)
        self.assertIn("EXT-01", self.ids(result, "FAIL"))
        self.assertLess(counted.call_count, 1000)

    def test_a_long_ref_chain_is_read_not_taken_for_a_cycle(self):
        depth = 40
        defs = {f"D{i}": {"$ref": f"#/$defs/D{i + 1}"} for i in range(depth)}
        defs[f"D{depth}"] = {"type": "string"}
        schema = {"type": "object", "$defs": defs, "properties": {"x": {"$ref": "#/$defs/D0"}}}
        code, result, err = self.evaluate([gold_row("a", {"x": "s"})], [pred_row("a", {"x": "s"})], schema=schema)
        self.assertEqual(code, 0, err)

    def test_schemas_outside_the_subset_exit_2(self):
        broken = {
            "unknown keyword": dict(SCHEMA, properties=dict(SCHEMA["properties"], vendor={"type": "string", "pattern": "^A"})),
            "root not an object": {"type": "array", "items": {"type": "string"}},
            "missing ref": dict(SCHEMA, properties={"vendor": {"$ref": "#/$defs/Nope"}}, required=[]),
            "ref cycle": {"type": "object", "$defs": {"A": {"$ref": "#/$defs/A"}},
                          "properties": {"vendor": {"$ref": "#/$defs/A"}}},
            "required names no property": dict(SCHEMA, required=["vendor", "ghost"]),
            "empty enum": dict(SCHEMA, properties=dict(SCHEMA["properties"], currency={"enum": []})),
            "not JSON": "{",
            "minimum beyond decimal range": '{"type": "object", "properties": {"total": '
                                            '{"type": "number", "minimum": %s}}}' % BEYOND_DECIMAL,
            "bool": "true",
        }
        for label, schema in broken.items():
            with self.subTest(label):
                schema_text = schema if isinstance(schema, str) else json.dumps(schema)
                gold_path, pred_path, schema_path = self.files([gold_row("a", record())],
                                                               [pred_row("a", record())], schema_text)
                self.assertClean2(*run_main([gold_path, pred_path, "--schema", schema_path]))


class InputErrors(Case):
    def run_files(self, gold, pred, *extra):
        gold_path, pred_path, schema_path = self.files(gold, pred)
        return run_main([gold_path, pred_path, "--schema", schema_path, *extra])

    def test_unusable_gold_or_prediction_files_exit_2_with_one_line(self):
        good_gold, good_pred = [gold_row("a", record())], [pred_row("a", record())]
        cases = {
            "empty gold": ([], good_pred),
            "blank lines only": (["", "   "], good_pred),
            "not UTF-8": (b"\xff\xfe\x00\x81 garbage", good_pred),
            "line not JSON": (["{oops"], good_pred),
            "line is a list": (["[1]"], good_pred),
            "missing id": ([{"record": record()}], good_pred),
            "boolean id": ([{"id": True, "record": record()}], good_pred),
            "empty id": ([{"id": "", "record": record()}], good_pred),
            "duplicate id": ([gold_row("a", record()), gold_row("a", record())], good_pred),
            "gold record not an object": ([{"id": "a", "record": [1]}], good_pred),
            "source not text": ([{"id": "a", "record": record(), "source": 5}], good_pred),
            "NaN in gold": (['{"id": "a", "record": {"total": NaN}}'], good_pred),
            "duplicate key in a line": (['{"id": "a", "id": "b", "record": {}}'], good_pred),
            "deep nesting": (['{"id": "a", "record": ' + "[" * 100000 + "]" * 100000 + "}"], good_pred),
            "record and raw": (good_gold, [{"id": "a", "record": record(), "raw": "{}"}]),
            "neither record nor raw": (good_gold, [{"id": "a"}]),
            "raw not text": (good_gold, [{"id": "a", "raw": 5}]),
            "empty predictions": (good_gold, []),
            "gold number beyond decimal range": (['{"id": "a", "record": {"total": %s}}' % BEYOND_DECIMAL], good_pred),
            "id beyond decimal range": (['{"id": %s, "record": {}}' % BEYOND_DECIMAL], good_pred),
            "id too long to write out": (['{"id": 1e999999999999999, "record": {}}'], good_pred),
            "prediction number beyond decimal range": (good_gold, ['{"id": "a", "record": {"total": %s}}' % BEYOND_DECIMAL]),
            "NaN in a prediction line": (good_gold, ['{"id": "a", "record": {"total": NaN}}']),
            "prediction line deeper than the reader": (good_gold, ['{"id": "a", "record": ' + "[" * 100000 + "]" * 100000 + "}"]),
        }
        for label, (gold, pred) in cases.items():
            with self.subTest(label):
                self.assertClean2(*self.run_files(gold, pred))

    def test_missing_path_folder_and_bad_options_exit_2(self):
        gold_path, pred_path, schema_path = self.files([gold_row("a", record())], [pred_row("a", record())])
        bad_runs = {
            "missing gold": [self.path("nope.jsonl"), pred_path, "--schema", schema_path],
            "folder as gold": [self.dir, pred_path, "--schema", schema_path],
            "missing schema": [gold_path, pred_path, "--schema", self.path("nope.json")],
            "unknown field in --min-f1": [gold_path, pred_path, "--schema", schema_path, "--min-f1", "ghost=0.5"],
            "rate above 1": [gold_path, pred_path, "--schema", schema_path, "--min-f1", "1.5"],
            "rate NaN": [gold_path, pred_path, "--schema", schema_path, "--min-valid", "nan"],
            "unknown normalize field": [gold_path, pred_path, "--schema", schema_path, "--normalize", "ghost=case"],
            "unknown normalize rule": [gold_path, pred_path, "--schema", schema_path, "--normalize", "vendor=stem"],
        }
        for label, args in bad_runs.items():
            with self.subTest(label):
                code, out, err = run_main(args)
                self.assertEqual(code, 2, err)
                self.assertNotIn("Traceback", out + err)

    def test_byte_order_mark_and_huge_integers_are_accepted(self):
        bom = b"\xef\xbb\xbf" + (json.dumps(gold_row("a", record())) + "\n").encode("utf-8")
        code, out, err = self.run_files(bom, [pred_row("a", record())])
        self.assertEqual(code, 0, err)
        huge = "9" * 5000
        line = '{"id": "a", "record": %s}' % json.dumps(record()).replace('"total": 1200', '"total": ' + huge)
        code, out, err = self.run_files([line], [line])
        self.assertEqual(code, 0, err)


class OutputAndSelfTest(Case):
    def test_text_output_has_the_field_table_and_totals(self):
        gold_path, pred_path, schema_path = self.files([gold_row("a", record())],
                                                       [pred_row("a", record(vendor="X"))])
        code, out, _ = run_main([gold_path, pred_path, "--schema", schema_path])
        self.assertEqual(code, 0)
        self.assertRegex(out, r"vendor\s+0\s+1\s+1")
        self.assertRegex(out, r"0 failed, \d+ warnings?")

    def test_redact_shows_type_and_length_instead_of_values_and_quotes(self):
        gold = [gold_row("a", record(currency="jane@x.com"), "Invoice from Acme GmbH")]
        pred = [pred_row("a", record(total=-5), {"vendor": "Jane Doe, 12 Elm St"})]
        gold_path, pred_path, schema_path = self.files(gold, pred)
        args = [gold_path, pred_path, "--schema", schema_path, "--min-valid", "0"]
        code, out, err = run_main(args)
        self.assertEqual(code, 1, err)
        self.assertIn("jane@x.com", out)
        for extra in ([], ["--json"]):
            with self.subTest(extra=extra):
                code, out, err = run_main(args + ["--redact"] + extra)
                self.assertEqual(code, 1, err)
                for secret in ("jane@x.com", "Jane Doe", "Elm St", "-5"):
                    self.assertNotIn(secret, out + err)
                for shown in ("<string, 10 chars>", "<string, 19 chars>", "<number>"):
                    self.assertIn(shown, out)

    def test_self_test_passes_and_prints_a_count(self):
        code, out, _ = run_main(["--self-test"])
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(\d+) of \1 self-test cases passed")
        self.assertLess(len(out.splitlines()), 10)

    def test_non_ascii_names_on_a_cp1252_console(self):
        folder = os.path.join(self.dir, "اختبار-测试-é")
        os.mkdir(folder)
        rows = [gold_row("é-1", record(vendor="شركة النور"), "شركة النور")]
        gold = os.path.join(folder, "gold.jsonl")
        with open(gold, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(rows[0], ensure_ascii=False) + "\n")
        pred = os.path.join(folder, "pred.jsonl")
        with open(pred, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(pred_row("é-1", record(vendor="شركة"), {"vendor": "النور x"}),
                                    ensure_ascii=False) + "\n")
        schema = os.path.join(folder, "schema.json")
        with open(schema, "w", encoding="utf-8") as handle:
            json.dump(SCHEMA, handle)
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        proc = subprocess.run([sys.executable, "-B", SCRIPT, gold, pred, "--schema", schema],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=env, timeout=RUN_TIMEOUT_SECONDS)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)

    def test_unusable_input_from_the_command_line_is_one_clean_line(self):
        empty = self.write_lines("empty.jsonl", b"")
        proc = subprocess.run([sys.executable, "-B", SCRIPT, empty, empty, "--schema", empty],
                              capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len([ln for ln in proc.stderr.splitlines() if ln.strip()]), 1, proc.stderr)


if __name__ == "__main__":
    unittest.main()
