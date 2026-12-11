"""Structure checks over every skill folder in the repo root.

A skill is any top-level folder that holds a SKILL.md; skills are discovered
at run time. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -p "test_skill_structure.py" -v

The "rule N:" labels in failure messages refer to these eight rules:

1. SKILL.md has closed frontmatter.
2. The name equals the folder name and the skill.yaml name (quotes removed).
3. The description equals the skill.yaml description exactly.
4. The description is at most 400 characters.
5. No .md file contains "in any project and any domain".
6. No .md file contains "muse.connector_search".
7. scripts/ and examples/ paths appear only as ${CLAUDE_SKILL_DIR}/...
   (or inside the skill's installed copy, .../skills/<skill>/...).
8. A references/worked-checks.md, the file a trimmed SKILL.md points to with
   "(Full detail in `references/worked-checks.md`.)", has one "## " section
   per SKILL.md section it covers, in SKILL.md's order, so the full text of
   a shortened rule is found under the heading the rule has in SKILL.md.
"""

import os
import re
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
MAX_DESCRIPTION_CHARS = 400
FORBIDDEN_PHRASE = "in any project and any domain"
FORBIDDEN_TOOL = "muse.connector_search"
SKILL_DIR_PREFIX = "${CLAUDE_SKILL_DIR}/"
# scripts/ or examples/ not glued to a preceding name character.
BARE_PATH = re.compile(r"(?<![A-Za-z0-9_-])(?:scripts|examples)/")


def discover_skills(root=REPO_ROOT):
    return sorted(
        d for d in os.listdir(root)
        if os.path.isfile(os.path.join(root, d, "SKILL.md"))
    )


def read_text(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def frontmatter_lines(text):
    """Lines between the opening and closing '---', or None if absent."""
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return None
    for i in range(1, len(lines)):
        if lines[i] == "---":
            return lines[1:i]
    return None


def top_level_value(lines, key):
    """Raw value of a top-level 'key: value' line, or None."""
    prefix = key + ":"
    for line in lines:
        if line.startswith(prefix):
            return line[len(prefix):].lstrip()
    return None


def unquote(value):
    """Remove one pair of surrounding double or single quotes, nothing else."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def md_files(skill_dir):
    for base, _dirs, files in os.walk(skill_dir):
        for name in sorted(files):
            if name.endswith(".md"):
                yield os.path.join(base, name)


def unanchored_paths(line, skill=None):
    """scripts/ or examples/ hits not written as ${CLAUDE_SKILL_DIR}/...

    A path inside this skill's installed copy (.../skills/<skill>/scripts/...)
    is allowed too: a hook in settings.json cannot expand ${CLAUDE_SKILL_DIR},
    so the skill names the installed file by its absolute location.
    """
    allowed = [SKILL_DIR_PREFIX] + (["skills/%s/" % skill] if skill else [])
    return [
        line[m.start():m.start() + 40]
        for m in BARE_PATH.finditer(line)
        if not any(line[:m.start()].endswith(prefix) for prefix in allowed)
    ]


class SkillStructureTest(unittest.TestCase):
    def skills(self):
        found = discover_skills()
        self.assertTrue(found, "no skill folder with SKILL.md under " + REPO_ROOT)
        return found

    def load_meta(self, skill):
        """Return (frontmatter lines, skill.yaml lines) or fail the rule."""
        skill_dir = os.path.join(REPO_ROOT, skill)
        fm = frontmatter_lines(read_text(os.path.join(skill_dir, "SKILL.md")))
        self.assertIsNotNone(fm, "rule 1: SKILL.md lacks closed '---' frontmatter")
        yaml_path = os.path.join(skill_dir, "skill.yaml")
        self.assertTrue(os.path.isfile(yaml_path), "rule 2: skill.yaml is missing")
        return fm, read_text(yaml_path).splitlines()

    def test_frontmatter_present(self):
        for skill in self.skills():
            with self.subTest(skill=skill):
                text = read_text(os.path.join(REPO_ROOT, skill, "SKILL.md"))
                self.assertIsNotNone(
                    frontmatter_lines(text),
                    "rule 1: no closed frontmatter; first line is %r"
                    % (text.splitlines() or [""])[0])

    def test_name_matches_folder_and_yaml(self):
        for skill in self.skills():
            with self.subTest(skill=skill):
                fm, yaml = self.load_meta(skill)
                fm_name = top_level_value(fm, "name")
                yaml_name = top_level_value(yaml, "name")
                self.assertTrue(name_matches_folder(fm_name, skill),
                                 "rule 2: frontmatter name %r != folder" % fm_name)
                self.assertTrue(name_matches_folder(yaml_name, skill),
                                 "rule 2: skill.yaml name %r != folder" % yaml_name)

    def test_description_matches_yaml(self):
        for skill in self.skills():
            with self.subTest(skill=skill):
                fm, yaml = self.load_meta(skill)
                a = top_level_value(fm, "description")
                b = top_level_value(yaml, "description")
                self.assertIsNotNone(a, "rule 3: frontmatter has no description")
                self.assertIsNotNone(b, "rule 3: skill.yaml has no description")
                self.assertTrue(descriptions_equal(a, b),
                                "rule 3: frontmatter %r != skill.yaml %r" % (a, b))

    def test_description_length(self):
        for skill in self.skills():
            with self.subTest(skill=skill):
                fm, _yaml = self.load_meta(skill)
                desc = top_level_value(fm, "description")
                self.assertIsNotNone(desc, "rule 4: no description")
                length = len(unquote(desc))
                self.assertLessEqual(
                    length, MAX_DESCRIPTION_CHARS,
                    "rule 4: description is %d chars: %r" % (length, desc[:60]))

    def check_md_lines(self, skill, predicate, rule):
        """Fail listing every 'file:line: text' where predicate(line) is true."""
        skill_dir = os.path.join(REPO_ROOT, skill)
        hits = []
        for path in md_files(skill_dir):
            rel = os.path.relpath(path, REPO_ROOT)
            for n, line in enumerate(read_text(path).splitlines(), 1):
                hits.extend("%s:%d: %s" % (rel, n, h) for h in predicate(line))
        self.assertEqual(hits, [], rule + ": " + "; ".join(hits))

    def test_no_generic_scope_phrase(self):
        for skill in self.skills():
            with self.subTest(skill=skill):
                self.check_md_lines(
                    skill,
                    lambda line: [line.strip()] if FORBIDDEN_PHRASE in line else [],
                    "rule 5: contains %r" % FORBIDDEN_PHRASE)

    def test_no_connector_search_reference(self):
        for skill in self.skills():
            with self.subTest(skill=skill):
                self.check_md_lines(
                    skill,
                    lambda line: [line.strip()] if FORBIDDEN_TOOL in line else [],
                    "rule 6: contains %r" % FORBIDDEN_TOOL)

    def test_script_and_example_paths_use_skill_dir(self):
        for skill in self.skills():
            with self.subTest(skill=skill):
                self.check_md_lines(
                    skill, lambda line, s=skill: unanchored_paths(line, s),
                    "rule 7: path not under ${CLAUDE_SKILL_DIR}/")

    def test_worked_checks_sections_follow_skill_md(self):
        checked = 0
        for skill in self.skills():
            path = os.path.join(REPO_ROOT, skill, "references", "worked-checks.md")
            if not os.path.isfile(path):
                continue
            checked += 1
            with self.subTest(skill=skill):
                heading = re.compile(r"^## (.+)$", re.MULTILINE)
                own = heading.findall(read_text(path))
                in_skill = heading.findall(read_text(os.path.join(REPO_ROOT, skill, "SKILL.md")))
                self.assertEqual(sorted(set(own)), sorted(own), "rule 8: a section heading is repeated")
                self.assertEqual([h for h in own if h not in in_skill], [], "rule 8: heading not in SKILL.md")
                self.assertEqual(own, [h for h in in_skill if h in own], "rule 8: sections not in SKILL.md order")
        self.assertGreaterEqual(checked, 6, "expected the six trimmed skills to carry references/worked-checks.md")

    def test_path_matcher_on_literals(self):
        ok = ['python "${CLAUDE_SKILL_DIR}/scripts/x.py"', "transcripts/",
              "${CLAUDE_SKILL_DIR}/examples/a/b.py"]
        hit = ["python scripts/x.py", "see rag-quality/scripts/x.py", "examples/a"]
        for text in ok:
            self.assertEqual(unanchored_paths(text), [], text)
        for text in hit:
            self.assertEqual(len(unanchored_paths(text)), 1, text)
        installed = 'python "$HOME/.claude/skills/agent-harness-safety/scripts/pre-tool-guard.py"'
        self.assertEqual(unanchored_paths(installed, "agent-harness-safety"), [])
        self.assertEqual(len(unanchored_paths(installed, "rag-quality")), 1)
        self.assertEqual(len(unanchored_paths("see rag-quality/scripts/x.py", "rag-quality")), 1)

    def test_description_unquoting_on_literals(self):
        self.assertTrue(descriptions_equal('"abc"', "abc"))
        self.assertTrue(descriptions_equal("'abc'", '"abc"'))
        self.assertFalse(descriptions_equal('"abc "', "abc"))

    def test_quoted_name_on_literals(self):
        self.assertTrue(name_matches_folder('"abc"', "abc"))
        self.assertFalse(name_matches_folder('"abd"', "abc"))


def name_matches_folder(value, folder):
    return value is not None and unquote(value) == folder


def descriptions_equal(a, b):
    return unquote(a) == unquote(b)


if __name__ == "__main__":
    unittest.main()
