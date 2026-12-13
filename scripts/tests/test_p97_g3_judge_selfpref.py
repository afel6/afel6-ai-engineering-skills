"""g3 p97: JUDGE-04 must fail a judge that favours its own model (probe JU-B9)."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "judge-eval.py")


def rows(bias_on_rival_wins, swap_models=False):
    """200 pairwise items, humans prefer the judge's own model on 100.
    On `bias_on_rival_wins` of the other 100 the judge still picks its
    own model's answer."""
    out = []
    for k in range(200):
        own_is_a = k % 2 == 0
        own, other = ("a", "b") if own_is_a else ("b", "a")
        human = own if k < 100 else other
        judge = own if k < 100 + bias_on_rival_wins else other
        a_model, b_model = ("judge-m", "rival-m") if own_is_a else ("rival-m", "judge-m")
        if swap_models:
            a_model, b_model = b_model, a_model
        out.append({"id": f"sp-{k:03d}", "human": human, "judge": judge,
                    "judge_swapped": {"a": "b", "b": "a"}[judge],
                    "judge_model": "judge-m", "a_model": a_model, "b_model": b_model})
    return out


def run(data):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "calibration.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in data))
        p = subprocess.run([sys.executable, SCRIPT, path, "--json"],
                           capture_output=True, text=True, encoding="utf-8")
        return p.returncode, json.loads(p.stdout)


class SelfPreference(unittest.TestCase):
    def test_self_favouring_judge_fails_judge_04(self):
        rc, data = run(rows(25))
        fails = [f["id"] for f in data["findings"] if f["severity"] == "FAIL"]
        self.assertIn("JUDGE-04", fails)
        self.assertEqual(rc, 1)

    def test_rival_favouring_judge_is_not_called_self_enhancing(self):
        rc, data = run(rows(25, swap_models=True))
        fails = [f["id"] for f in data["findings"] if f["severity"] == "FAIL"]
        self.assertNotIn("JUDGE-04", fails)

    def test_gap_is_positive_for_self_preference(self):
        spec = importlib.util.spec_from_file_location("judge_eval_p97", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        gap = mod.self_enhancement_gap(rows(25))[0]
        self.assertAlmostEqual(gap, 0.2)


if __name__ == "__main__":
    unittest.main()
