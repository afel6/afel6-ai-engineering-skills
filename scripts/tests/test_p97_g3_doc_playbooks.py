"""g3 p97: doc-only playbook gaps (probes OT-C1, PC-C1, PA-B2)."""
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class Playbooks(unittest.TestCase):
    def test_otel_says_to_set_span_status_error(self):
        text = read("otel-genai-tracing", "SKILL.md")
        self.assertRegex(text, r"span status to `?ERROR`?")

    def test_prompt_compilation_climb_needs_paired_significance(self):
        text = read("prompt-compilation-and-post-training", "SKILL.md")
        worked = text.split("## Worked check")[1]
        self.assertRegex(worked, r"McNemar")

    def test_product_retention_figure_is_labelled(self):
        text = read("product-ai-architecture", "SKILL.md")
        self.assertNotIn("(30 days is a workable default)", text)
        self.assertRegex(text, r"30 days[^.]*(judgement|judgment)")


if __name__ == "__main__":
    unittest.main()
