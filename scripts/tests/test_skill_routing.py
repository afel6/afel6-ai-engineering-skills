"""Routing: each skill's description must carry the words a real request for it contains.

Claude picks a skill from its name and description, so a description with no trigger words, or with no
"Not for" line naming the neighbour it could be mistaken for, loads late or loads the wrong skill.
routing_cases.json maps example prompts to the skills they must and must not load. route() below is a
lexical proxy for Claude's own choice: it shows that the trigger words and exclusions are written into
the descriptions, not that a model run picks the same skills.

The LocalConfig tests read ~/.claude (the user's CLAUDE.md and installed skills) and the SectionTeam tests
read the installed section-team plugin and the user's roster; both are skipped where those are absent, as
in CI.
"""
import glob
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
CASES = os.path.join(HERE, "routing_cases.json")
CLAUDE_HOME = os.path.join(os.path.expanduser("~"), ".claude")
DESCRIPTION_RE = re.compile(r'^description: "([^"\n]+)"$', re.M)


def skill_descriptions(repo=REPO):
    """{name: description} for every skill folder at the top of the repo."""
    found = {}
    for name in sorted(os.listdir(repo)):
        path = os.path.join(repo, name, "SKILL.md")
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                match = DESCRIPTION_RE.search(f.read())
            found[name] = match.group(1) if match else ""
    return found


SKILL_POINTER_RE = re.compile(r"\((?:[a-z0-9*-]+:)?[a-z0-9*-]+(?:, [a-z0-9*-]+)*\)")


def split_description(description):
    """(what it is for, what it is not for): the text before and from the first "Not for". A skill
    name in brackets, as in "(rag-quality)", points at a neighbour and is not a topic word: removed."""
    description = SKILL_POINTER_RE.sub("", description)
    at = description.find("Not for")
    return (description, "") if at < 0 else (description[:at], description[at:])


def hits(text, signals):
    """The signals that occur in text as whole words, a plural ending allowed, case ignored."""
    return {s for s in signals
            if re.search(r"(?<!\w)%s(?:s|es)?(?!\w)" % re.escape(s), text, re.I)}


def route(signals, descriptions):
    """Skills whose for-part holds at least two signals, more than their not-for part holds, and more
    than half as many net as the best match. A proxy for Claude's choice, not a model run."""
    net = {}
    for name, description in descriptions.items():
        for_part, not_for = split_description(description)
        positive = len(hits(for_part, signals))
        if positive >= 2:
            net[name] = positive - len(hits(not_for, signals))
    best = max(net.values(), default=0)
    return {name for name, score in net.items() if score >= 1 and 2 * score > best}


def load_cases():
    with open(CASES, "r", encoding="utf-8") as f:
        return json.load(f)["cases"]


class Descriptions(unittest.TestCase):
    def setUp(self):
        self.descriptions = skill_descriptions()

    def test_every_description_opens_with_when_to_use_it(self):
        for name, description in self.descriptions.items():
            self.assertRegex(description, r"^Use (when|before) ", name)

    def test_every_description_says_what_it_is_not_for(self):
        for name, description in self.descriptions.items():
            self.assertIn("Not for ", description, name)

    def test_no_description_is_bound_to_this_repo(self):
        for name, description in self.descriptions.items():
            self.assertNotRegex(description, r"(?i)\bthis repo\b", name)


class RoutingTable(unittest.TestCase):
    def setUp(self):
        self.descriptions = skill_descriptions()
        self.cases = load_cases()

    def test_the_table_names_only_real_skills(self):
        for case in self.cases:
            reject = case["reject"] if case["reject"] != "all" else []
            for name in case["expect"] + reject:
                self.assertIn(name, self.descriptions, case["id"])

    def test_every_skill_has_a_case_that_expects_it(self):
        expected = {name for case in self.cases for name in case["expect"]}
        self.assertEqual(sorted(set(self.descriptions) - expected), [])

    def test_the_named_routing_cases_are_present(self):
        ids = {case["id"] for case in self.cases}
        for wanted in ("react-page", "harness-audit", "harness-hooks", "rag-hybrid", "rag-eval",
                       "graphrag-build", "memory-research", "skill-create", "skill-review",
                       "negative-unit-tests"):
            self.assertIn(wanted, ids)

    def test_signals_come_from_the_prompt(self):
        for case in self.cases:
            for signal in case["signals"]:
                self.assertIn(signal.lower(), case["prompt"].lower(), case["id"])

    def test_expected_skills_route(self):
        for case in self.cases:
            routed = route(case["signals"], self.descriptions)
            for name in case["expect"]:
                self.assertIn(name, routed, "%s: %s did not route; routed %s"
                              % (case["id"], name, sorted(routed)))

    def test_rejected_skills_do_not_route(self):
        for case in self.cases:
            routed = route(case["signals"], self.descriptions)
            reject = set(self.descriptions) if case["reject"] == "all" else set(case["reject"])
            self.assertEqual(sorted(routed & reject), [], case["id"])

    def test_router_guard_one_stray_word_does_not_route(self):
        """Guard: a skill that shares a single word with the prompt is not routed."""
        self.assertEqual(route(["harness"], {"x": "Use when a harness is slow. Not for y."}), set())

    def test_router_guard_a_named_neighbour_is_not_a_topic(self):
        """Guard: "(rag-quality)" in a not-for line points at a skill; it does not count as the word RAG."""
        descriptions = {"x": "Use when RAG uses BM25 ranking. Not for gating a pipeline (rag-quality)."}
        self.assertEqual(route(["RAG", "BM25"], descriptions), {"x"})

    def test_router_guard_not_for_outweighs_a_tie(self):
        """Guard: a skill whose not-for part names as many signals as its for part is not routed."""
        descriptions = {"x": "Use when RAG uses vectors. Not for plain RAG or vector search."}
        self.assertEqual(route(["RAG", "vector"], descriptions), set())


def installed_plugin_roots(home=CLAUDE_HOME):
    """(plugin name, install path) for each installed plugin version installed_plugins.json records.
    Older versions left in the plugin cache are not installed and are not returned."""
    installed = read_json(os.path.join(home, "plugins", "installed_plugins.json")) or {}
    return [(key.split("@", 1)[0], entry["installPath"])
            for key, entries in installed.get("plugins", {}).items()
            for entry in entries if entry.get("installPath")]


def installed_skill(name, home=CLAUDE_HOME):
    """The installed SKILL.md for a skill name, or None. A plugin:skill name is looked up in the installed
    version of that plugin and in synced plugins (folders named by id, so their manifest gives the plugin
    name); a bare name in ~/.claude/skills or in any installed plugin."""
    plugin, skill = name.split(":", 1) if ":" in name else ("*", name)
    if plugin == "*":
        own = os.path.join(home, "skills", skill, "SKILL.md")
        if os.path.isfile(own):
            return own
    found = [path for owner, root in installed_plugin_roots(home) if plugin in ("*", owner)
             for path in [os.path.join(root, "skills", skill, "SKILL.md")] if os.path.isfile(path)]
    plugins = os.path.join(home, "plugins")
    for path in glob.glob(os.path.join(plugins, "synced", "*", "*", "skills", skill, "SKILL.md")):
        root = os.path.dirname(os.path.dirname(os.path.dirname(path)))
        if plugin == "*" or manifest_name(root) == plugin:
            found.append(path)
    return found[0] if found else None


def manifest_name(plugin_root):
    try:
        with open(os.path.join(plugin_root, ".claude-plugin", "plugin.json"), "r", encoding="utf-8") as f:
            return json.load(f).get("name")
    except (OSError, ValueError):
        return None


def claude_md_text(home=CLAUDE_HOME):
    path = os.path.join(home, "CLAUDE.md")
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def afel6_table_names(text):
    """Skill names in the CLAUDE.md table under the afel6-ai-engineering-skills heading."""
    at = text.find("### afel6-ai-engineering-skills")
    if at < 0:
        return None
    names = set()
    for line in text[at:].splitlines()[1:]:
        if line.startswith("#"):
            break
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 2 and cells[0] != "Area" and not set(cells[1]) <= set("-: "):
            names.update(n.strip(" `") for n in cells[1].split(",") if n.strip(" `"))
    return names


@unittest.skipUnless(claude_md_text(), "no ~/.claude/CLAUDE.md here (CI)")
class LocalConfig(unittest.TestCase):
    def setUp(self):
        self.text = claude_md_text() or ""
        self.descriptions = skill_descriptions()

    def test_claude_md_lists_every_skill_and_no_other(self):
        names = afel6_table_names(self.text)
        if names is None:
            self.skipTest("CLAUDE.md has no afel6-ai-engineering-skills table")
        self.assertEqual(sorted(names - set(self.descriptions)), [], "names that are not skills")
        self.assertEqual(sorted(set(self.descriptions) - names), [], "skills CLAUDE.md does not list")

    def test_claude_md_says_matching_skills_load_unprompted_and_are_named(self):
        self.assertIn("load every matching skill", self.text)
        self.assertIn("name the skills you loaded", self.text)

    def test_every_skill_is_installed(self):
        for name in self.descriptions:
            self.assertIsNotNone(installed_skill(name), name)

    def test_routing_targets_are_in_claude_md_and_installed(self):
        for case in load_cases():
            for name in case.get("claude_md", []):
                self.assertIn("`%s`" % name, self.text, "%s: CLAUDE.md does not route to %s" % (case["id"], name))
                self.assertIsNotNone(installed_skill(name), "%s: %s is not installed" % (case["id"], name))


BUILDERS = ("frontend", "backend", "database", "testing", "security", "devops", "uiux", "docs", "ai-llm", "mobile")
GOTO_RE = re.compile(r"Go-to skills, only when the job needs one its list lacks: ([^.\n]*)\.")
PRELOAD_RE = re.compile(r"^skills:\n((?:  - \S+\n?)+)", re.M)
HIDDEN_RE = re.compile(r"""^disable-model-invocation:\s*["']?true["']?\s*$""", re.M)


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def section_team_root(home=CLAUDE_HOME):
    """The installed section-team plugin folder, as installed_plugins.json records it, or None."""
    installed = read_json(os.path.join(home, "plugins", "installed_plugins.json")) or {}
    for entry in installed.get("plugins", {}).get("section-team@section-team", []):
        path = entry.get("installPath")
        if path and os.path.isdir(path):
            return path
    return None


def section_skills(root, section):
    """The skills a section's installed agent file preloads or lists as go-to skills."""
    text = read_text(os.path.join(root, "agents", section + ".md"))
    front = text.split("---")[1] + "\n"
    preload = PRELOAD_RE.search(front)
    goto = GOTO_RE.search(text)
    names = re.findall(r"^  - (\S+)$", preload.group(1), re.M) if preload else []
    return set(names) | set(goto.group(1).split(", ") if goto else [])


def model_hidden(skill_md):
    """True when the skill's frontmatter stops the model, and so a section, from loading it."""
    return HIDDEN_RE.search(read_text(skill_md).split("---")[1]) is not None


@unittest.skipUnless(section_team_root(), "section-team is not installed here (CI)")
class SectionTeam(unittest.TestCase):
    """The supervisor path: section-team is on, every skill has a builder section, and the section the
    supervisor wakes for a named case lists that case's skills."""

    def setUp(self):
        self.root = section_team_root() or ""
        self.descriptions = skill_descriptions()
        self.roster = read_json(os.path.join(CLAUDE_HOME, "section-team", "roster-extra.json")) or {}

    def test_section_team_is_on_by_default(self):
        settings = read_json(os.path.join(CLAUDE_HOME, "settings.json")) or {}
        self.assertIs(settings.get("enabledPlugins", {}).get("section-team@section-team"), True)
        self.assertIn("DEFAULT_MODE = 'balanced'", read_text(os.path.join(self.root, "hooks", "lib", "mode.mjs")))

    def test_the_brief_has_the_supervisor_name_skills_per_job(self):
        self.assertIn("Skills for this job:", read_text(os.path.join(self.root, "brief", "core.md")))

    def test_every_roster_entry_is_installed_and_loadable(self):
        for section, names in self.roster.items():
            for name in names:
                path = installed_skill(name)
                self.assertIsNotNone(path, "%s: %s is not installed" % (section, name))
                self.assertFalse(model_hidden(path), "%s: %s cannot be loaded by a section" % (section, name))

    def test_every_loadable_skill_has_a_builder_section(self):
        assigned = {name for section in BUILDERS for name in self.roster.get(section, [])}
        for name in sorted(self.descriptions):
            hidden = model_hidden(os.path.join(REPO, name, "SKILL.md"))
            self.assertEqual(name in assigned, not hidden, "%s (hidden: %s)" % (name, hidden))

    def test_installed_agents_carry_the_roster(self):
        for section, names in self.roster.items():
            missing = set(names) - section_skills(self.root, section)
            self.assertEqual(sorted(missing), [], "%s: run assign-skill.mjs --reapply" % section)

    def test_named_cases_route_through_their_section(self):
        cases = [case for case in load_cases() if "section" in case]
        named = {"react-page", "harness-audit", "rag-hybrid", "graphrag-build", "skill-create"}
        self.assertTrue(named <= {case["id"] for case in cases}, "named cases need a section")
        for case in cases:
            wanted = set(case.get("section_skills", case["expect"]))
            missing = wanted - section_skills(self.root, case["section"])
            self.assertEqual(sorted(missing), [], "%s: %s does not list them" % (case["id"], case["section"]))


if __name__ == "__main__":
    unittest.main()
