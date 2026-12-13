"""Max-test round, group gG: the shared documentation against the code.

README.md, scripts/README.md, SOURCES.md and docs/ belong to the lead, so
this group's patch changes none of them. This file holds:

  - guards (green now): links, the skills table, the executable-checks
    table and the agent folders match the code;
  - four tests marked "RED until lead applies shared-file request N".
    Each fails on the documents as they are and passes once the text
    change with that number in findings.md is applied.

Run from the repo root:

    python3 -m unittest scripts/tests/test_max_gG_docs.py -v
"""

import importlib.util
import os
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def read(rel):
    return (REPO / rel).read_text(encoding="utf-8")


def skills():
    return sorted(p.name for p in REPO.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def section(text, heading):
    """The text under a '## heading' up to the next '## '."""
    match = re.search(r"^## " + re.escape(heading) + r"\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match.group(1) if match else ""


def markdown_files():
    for base, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.endswith(".md"):
                yield Path(base) / name


def strip_code(text):
    text = re.sub(r"^(```|~~~).*?^\1[^\n]*$", "", text, flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def anchors(path):
    """GitHub's anchor for every heading of a Markdown file."""
    found, seen = set(), {}
    for line in re.sub(r"^(```|~~~).*?^\1[^\n]*$", "", path.read_text(encoding="utf-8"),
                       flags=re.M | re.S).splitlines():
        match = re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if not match:
            continue
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", match.group(1))
        slug = re.sub(r"[^\w\- ]", "", title.replace("`", "").lower(), flags=re.UNICODE).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        found.add(slug if count == 0 else "%s-%d" % (slug, count))
    return found


def load_installer():
    spec = importlib.util.spec_from_file_location("install_for_max_gG_docs", REPO / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestGuardDocsMatchTheCode(unittest.TestCase):
    """Guards: all green on the documents as they are."""

    def test_guard_every_relative_link_and_anchor_resolves(self):
        broken, checked = [], 0
        for path in markdown_files():
            for target in re.findall(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)",
                                     strip_code(path.read_text(encoding="utf-8"))):
                if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("<"):
                    continue  # http:, mailto: and the like
                checked += 1
                file_part, _, anchor = target.partition("#")
                dest = path if not file_part else (path.parent / file_part).resolve()
                if not dest.exists():
                    broken.append("%s -> %s (no such file)" % (path.relative_to(REPO).as_posix(), target))
                elif anchor and dest.suffix == ".md" and anchor.lower() not in anchors(dest):
                    broken.append("%s -> %s (no such heading)" % (path.relative_to(REPO).as_posix(), target))
        self.assertEqual(broken, [])
        self.assertGreater(checked, 20, "the link pattern found almost nothing; the test is blind")

    def test_guard_the_readme_table_has_one_row_per_skill(self):
        rows = re.findall(r"^\| `([a-z0-9-]+)` \| .* \| [A-Za-z, ]+ \|$", section(read("README.md"), "The skills")
                          or read("README.md"), re.M)
        named = [r for r in rows if r in skills()]
        self.assertEqual(sorted(set(named)), skills())

    def test_guard_every_script_in_the_executable_checks_table_installs_with_its_skill(self):
        installer = load_installer()
        table = re.findall(r"^\| `([a-z0-9-]+)` \| (.*`[^`]+\.(?:py|mjs)`.*) \|$", read("README.md"), re.M)
        self.assertGreater(len(table), 15)
        problems = []
        for skill, cell in table:
            if skill not in skills():
                continue  # a row of another table
            own, bundled = installer.plan_skill(REPO, skill)
            for script in re.findall(r"`([^`]+\.(?:py|mjs))`", cell):
                if not (REPO / script).is_file():
                    problems.append("%s: %s does not exist" % (skill, script))
                elif script not in bundled and script[len(skill) + 1:] not in own:
                    problems.append("%s: %s is not installed with the skill" % (skill, script))
        self.assertEqual(problems, [])

    def test_guard_the_agent_folders_in_the_docs_are_the_installer_s(self):
        installer = load_installer()
        self.assertEqual([name for name, _ in installer.AGENTS], ["claude", "muse", "cursor", "dir"])
        readme = read("README.md")
        for folder in ("~/.claude/skills", ".cursor/skills", "~/workspace/custom-skills"):
            self.assertIn(folder, readme)
        docs = readme + read("docs/agent-adaptation.md") + read("prompts/build-a-system.md")
        self.assertEqual(sorted(set(re.findall(r"--agent (\w+)", docs)) - {"claude", "muse", "cursor", "dir"}), [])

    def test_guard_the_build_prompt_names_only_skills_that_exist_and_names_them_all(self):
        prompt = read("prompts/build-a-system.md")
        missing = [s for s in skills() if not re.search(r"(?<![\w-])" + re.escape(s) + r"(?![\w-])", prompt)]
        self.assertEqual(missing, [])


class TestDocsThatDisagreeWithTheCode(unittest.TestCase):

    # RED until lead applies shared-file request 2
    def test_the_index_counts_every_check_id_a_script_can_print(self):
        """scripts/README.md says ORC-01-ORC-05 (5); harness-orchestrate.py also prints ORC-00."""
        wrong = []
        rows = re.findall(r"^\| `[a-z0-9-]+` \| `([\w-]+\.py)`[^|]*\| ([^|]*) \|", read("scripts/README.md"), re.M)
        for script, checks in rows:
            match = re.search(r"\b([A-Z]+)-\d+–[A-Z]+-\d+.*\((\d+)\)", checks)
            if not match:
                continue
            prefix, stated = match.group(1), int(match.group(2))
            ids = sorted(set(re.findall(r"\b%s-(\d\d)\b" % prefix, read("scripts/" + script))))
            if len(ids) != stated:
                wrong.append("%s: the index says %d %s checks, the script names %d (%s)"
                             % (script, stated, prefix, len(ids), ", ".join(ids)))
        self.assertEqual(wrong, [])
        self.assertGreater(len(rows), 15, "the index pattern found almost nothing; the test is blind")

    # RED until lead applies shared-file request 3
    def test_the_adaptation_guide_names_every_skill_that_mentions_claude_code(self):
        """docs/agent-adaptation.md lists six such folders and two for CLAUDE.md; there are 8 and 3."""
        guide = read("docs/agent-adaptation.md")
        match = re.search(r"skill folders name Claude\s+Code \(([^)]*)\) and \w+ reference\s+`CLAUDE\.md` \(([^)]*)\)",
                          guide)
        self.assertIsNotNone(match, "the sentence that lists the folders has changed; update this test")
        listed_code = sorted(x.strip() for x in match.group(1).replace("\n", " ").split(","))
        listed_md = sorted(x.strip() for x in match.group(2).replace("\n", " ").split(","))

        def folders_with(pattern):
            hits = []
            for skill in skills():
                for base, dirs, files in os.walk(REPO / skill):
                    dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                    if any(re.search(pattern, Path(base, f).read_text(encoding="utf-8", errors="replace"))
                           for f in files if f.endswith((".md", ".yaml"))):
                        hits.append(skill)
                        break
            return sorted(set(hits))

        self.assertEqual(listed_code, folders_with(r"Claude Code"))
        self.assertEqual(listed_md, folders_with(r"CLAUDE\.md"))

    # RED until lead applies shared-file request 4
    def test_the_readme_says_which_targets_inside_the_repo_are_refused(self):
        """install.py now refuses a target inside a folder it copies from; the README must say so."""
        install = section(read("README.md"), "Install")
        self.assertIn("this repo's own source folders", install)
        self.assertRegex(install, r"`--dry-run`[^\n]*exits 1")

    # RED until lead applies shared-file request 5
    def test_every_program_a_skill_tells_the_reader_to_install_is_in_sources(self):
        """mcp-code-mode says: on Linux also install `bubblewrap` and `socat`. SOURCES.md names neither."""
        sources = read("SOURCES.md")
        tools = section(sources, "Tools a skill tells the reader to install")
        missing = []
        for skill in skills():
            for path in (REPO / skill).rglob("*.md"):
                text = path.read_text(encoding="utf-8", errors="replace")
                for found in re.findall(r"\binstall (?:also )?((?:`[A-Za-z0-9@/._-]+`(?:,? and |, )?)+)", text):
                    for name in re.findall(r"`([^`]+)`", found):
                        if name.lower() not in tools.lower():
                            missing.append("%s: %s" % (skill, name))
        self.assertEqual(sorted(set(missing)), [])


if __name__ == "__main__":
    unittest.main()
