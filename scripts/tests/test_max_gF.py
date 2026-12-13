"""Max test, group gF: document facts of eight skills with no checker script.

The eight skills are agent-frameworks, agent-production,
executable-decision-graphs, otel-genai-tracing, product-ai-architecture,
prompt-compilation-and-post-training, unhobbling-agent-harnesses and
workload-authorization-grants. None of them ships a script, so the only
things a test can pin are facts in their text: a hand-off names a skill that
covers the topic, a figure line names its source type, a claim attributed to
a source is one SOURCES.md says was found there, two rules of one skill do
not contradict each other.

These tests add to scripts/tests/test_skill_structure.py (frontmatter, length,
script paths) and scripts/skill-build-check.py (SBC-01 to SBC-13). They do not
repeat them. A class named "...Guards" holds tests that already passed before
the fixes of this round; they are there so the fact stays true.

Standard library only. Run:
    python3 -m unittest scripts.tests.test_max_gF            (from the repo root)
    python3 -m unittest discover -s scripts/tests -p "test_max_gF.py"
"""
import datetime
import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SKILLS = [
    "agent-frameworks",
    "agent-production",
    "executable-decision-graphs",
    "otel-genai-tracing",
    "product-ai-architecture",
    "prompt-compilation-and-post-training",
    "unhobbling-agent-harnesses",
    "workload-authorization-grants",
]

# The source-type labels SBC-03/04 accept (scripts/skill-build-check.py, SOURCE_TYPE_RE).
LABEL = re.compile(
    r"provider self-eval|vendor claim|vendor self-eval|author self-eval|provider pricing|"
    r"\bsimulat(?:ion|ed)\b|own measurement|independent"
)


def read(rel):
    with open(os.path.join(REPO_ROOT, *rel.split("/")), encoding="utf-8") as handle:
        return handle.read()


def lines_of(rel):
    return read(rel).split("\n")


def lines_with(rel, words):
    return [line for line in lines_of(rel) if words in line]


def markdown_files(skill):
    out = []
    for dirpath, _dirs, files in os.walk(os.path.join(REPO_ROOT, skill)):
        for name in sorted(files):
            if name.endswith(".md"):
                out.append(os.path.relpath(os.path.join(dirpath, name), REPO_ROOT).replace(os.sep, "/"))
    return sorted(out)


def description(skill):
    match = re.search(r'^description: "(.*)"$', read(skill + "/SKILL.md"), re.M)
    return match.group(1) if match else ""


def repo_skills():
    return sorted(
        name for name in os.listdir(REPO_ROOT)
        if os.path.isfile(os.path.join(REPO_ROOT, name, "SKILL.md"))
    )


class OneLineMixin(object):
    def one_line(self, rel, words):
        found = lines_with(rel, words)
        self.assertEqual(len(found), 1, "%s: %r must find exactly one line, found %d" % (rel, words, len(found)))
        return found[0]


# --------------------------------------------------------------------------
# Hand-offs
# --------------------------------------------------------------------------

def not_for_handoffs(skill):
    """(topic words, named skill) for each "... (skill-name)" part of the "Not for" sentence."""
    desc = description(skill)
    tail = desc[desc.find("Not for") + len("Not for"):]
    out = []
    for part in re.split(r",| or (?=[a-z])", tail):
        match = re.search(r"^(.*?)\(([a-z0-9:*-]+(?:, [a-z0-9:*-]+)*)\)", part.strip())
        if match:
            for name in match.group(2).split(","):
                out.append((match.group(1).strip(), name.strip()))
    return out


def stems(text):
    words = re.findall(r"[a-z]{4,}", text.lower().replace("-", " "))
    return {re.sub(r"(?:ing|ed|es|s)$", "", word) for word in words}


class NotForHandoffTest(unittest.TestCase):
    """A "Not for X (skill)" clause must send the reader to a skill that talks about X."""

    def test_each_not_for_clause_names_a_skill_that_covers_the_topic(self):
        here = set(repo_skills())
        checked = 0
        for skill in SKILLS:
            for topic, target in not_for_handoffs(skill):
                if target not in here:
                    continue            # a skill of another plugin; see NotForGuards
                checked += 1
                with self.subTest(skill=skill, topic=topic, target=target):
                    body = read(target + "/SKILL.md").lower().replace("-", " ")
                    hits = sorted(stem for stem in stems(topic) if stem in body)
                    self.assertTrue(
                        hits,
                        "%s sends %r to %s, but no word of that topic appears in %s/SKILL.md"
                        % (skill, topic, target, target),
                    )
        self.assertGreaterEqual(checked, 10)

    def test_static_workflows_are_not_sent_to_the_json_patch_skill(self):
        text = read("executable-decision-graphs/SKILL.md")
        line = [l for l in text.split("\n") if l.startswith("- Static workflows and state machines")]
        self.assertEqual(len(line), 1)
        self.assertNotIn("deterministic-agent-harness", line[0])
        self.assertIn("agent-production", line[0])
        self.assertIn("agent-frameworks", line[0])
        # the two skills really cover it
        self.assertIn("state machine", read("agent-production/SKILL.md"))
        self.assertIn("A workflow is a predetermined code path", read("agent-frameworks/SKILL.md"))
        # and the description says the same, in both copies
        self.assertNotIn("deterministic-agent-harness", description("executable-decision-graphs"))
        self.assertIn(description("executable-decision-graphs"), read("executable-decision-graphs/skill.yaml"))

    def test_product_architecture_hands_off_every_layer_it_only_sketches(self):
        line = [l for l in lines_of("product-ai-architecture/SKILL.md") if l.startswith("Hand-offs:")]
        self.assertEqual(len(line), 1)
        here = set(repo_skills())
        for target in ("rag-quality", "rag-patterns", "document-ingestion-and-ocr", "agent-production",
                       "agent-harness-safety", "evals-and-testing", "otel-genai-tracing",
                       "token-economics-and-caching"):
            with self.subTest(target=target):
                self.assertIn(target, here)
                self.assertIn("-> " + target, line[0])


# --------------------------------------------------------------------------
# agent-frameworks
# --------------------------------------------------------------------------

FRAMEWORKS = "agent-frameworks/references/frameworks/"

# (file, words the file must no longer say, the SOURCES.md words that say why)
UNSOURCED_ATTRIBUTIONS = [
    (FRAMEWORKS + "langgraph.md", "The docs name Klarna", "the names are in the README, not"),
    (FRAMEWORKS + "autogen-ag2.md", "fork from November 2024", "gives no fork"),
    (FRAMEWORKS + "crewai.md", "which the docs map to a single Flow", "was not found on these pages"),
    (FRAMEWORKS + "llamaindex-workflows.md", "The docs call it a simple and lightweight",
     "a timed-out event on expiry were not found there"),
    (FRAMEWORKS + "llamaindex-workflows.md", "publishes a timed-out event",
     "a timed-out event on expiry were not found there"),
    (FRAMEWORKS + "haystack.md", "because the docs say a fixed pipeline shape",
     "the bounded model calls of a fixed pipeline"),
    (FRAMEWORKS + "haystack.md", "the docs warn that increasing it", "cost warning on raising the step cap"),
]


def squeeze(text):
    return re.sub(r"\s+", " ", text)


class AgentFrameworksTest(OneLineMixin, unittest.TestCase):

    def test_no_claim_is_attributed_to_docs_where_sources_md_says_it_was_not_found(self):
        sources = squeeze(read("SOURCES.md"))
        for rel, gone, why in UNSOURCED_ATTRIBUTIONS:
            with self.subTest(file=rel, words=gone):
                self.assertIn(why, sources, "SOURCES.md no longer says this; re-read the entry and this test")
                self.assertNotIn(gone, read(rel))

    def test_langgraph_users_are_attributed_to_the_readme(self):
        self.assertIn("README", self.one_line(FRAMEWORKS + "langgraph.md", "Klarna, Replit and Elastic"))

    def test_llamaindex_timeout_names_the_error_and_the_source_code(self):
        line = self.one_line(FRAMEWORKS + "llamaindex-workflows.md", "45 seconds")
        self.assertIn("WorkflowTimeoutError", line)
        self.assertIn("source", line)
        self.assertIn("WorkflowTimeoutError", squeeze(read("SOURCES.md")))

    def test_haystack_sync_component_line_says_it_is_not_confirmed(self):
        line = self.one_line(FRAMEWORKS + "haystack.md", "sync components run offloaded")
        self.assertIn("not confirmed", line.lower())
        self.assertIn("sync-component side effects after cancellation were not confirmed", squeeze(read("SOURCES.md")))

    def test_worked_example_figures_say_they_are_the_projects_own_measurement(self):
        found = lines_with("agent-frameworks/references/worked-example.md", "Recall@5 0.911")
        self.assertEqual(len(found), 2)
        for line in found:
            self.assertIn("own measurement", line)

    def test_two_failure_modes_check_covers_options_that_list_fewer(self):
        skill = read("agent-frameworks/SKILL.md")
        rows = re.findall(r"\]\((references/frameworks/[^)]+)\) \|$", skill, re.M)
        self.assertEqual(len(rows), 16)
        short = []
        for path in rows:
            text = read("agent-frameworks/" + path)
            block = re.search(r"^- Failure modes?[^\n]*:\n((?:  - [^\n]*\n?)+)", text, re.M)
            count = len(re.findall(r"^  - ", block.group(1), re.M)) if block else len(
                re.findall(r"^- Failure mode: ", text, re.M))
            if count < 2:
                short.append(path)
        line = self.one_line("agent-frameworks/SKILL.md", "two most likely failure modes")
        if short:
            self.assertIn("fewer than two", line,
                          "%d option files list fewer than two failure modes (%s) and the check does not say "
                          "what to do then" % (len(short), ", ".join(short)))


# --------------------------------------------------------------------------
# agent-production
# --------------------------------------------------------------------------

class AgentProductionTest(OneLineMixin, unittest.TestCase):
    SKILL = "agent-production/SKILL.md"

    def test_worked_example_latency_says_it_is_the_projects_own_measurement(self):
        line = self.one_line("agent-production/references/worked-example.md", "p50 4172 ms")
        self.assertIn("own measurement", line)

    def test_failure_list_is_kept_by_id_not_by_query_text(self):
        redaction = self.one_line(self.SKILL, "Redact by default.")
        self.assertIn("never full question text", redaction)
        line = self.one_line(self.SKILL, "worst recent failures")
        self.assertNotIn("with their queries", line)
        self.assertIn("trace id", line)

    def test_approval_and_handoff_spans_are_not_promised_from_the_genai_conventions(self):
        catalogue = read("otel-genai-tracing/references/attributes.md")
        table = catalogue[catalogue.index("## Span names and kinds"):catalogue.index("## Attributes")]
        self.assertNotIn("approval", table.lower())
        self.assertNotIn("handoff", table.lower())
        line = self.one_line(self.SKILL, "one span per stage")
        self.assertIn("approval", line)
        self.assertIn("own namespace", line)

    def test_the_skill_says_who_runs_an_approved_draft(self):
        line = self.one_line(self.SKILL, "Let the agent draft the action")
        self.assertIn("harness code", line)
        self.assertIn("approv", line)


# --------------------------------------------------------------------------
# executable-decision-graphs
# --------------------------------------------------------------------------

class ExecutableDecisionGraphsTest(OneLineMixin, unittest.TestCase):
    SKILL = "executable-decision-graphs/SKILL.md"
    EVIDENCE = "executable-decision-graphs/references/evidence.md"

    def test_smoke_test_names_the_examples_it_means(self):
        line = self.one_line(self.SKILL, "Smoke test the reference")
        self.assertNotIn("two examples above", line)
        self.assertIn("`guarded_reuse.mjs`", line)
        self.assertIn("`harness_boundaries.py`", line)
        # the section above calls harness_boundaries.py "not a callback demo"
        self.assertIn("not a callback demo", self.one_line(self.SKILL, "- `harness_boundaries.py` in the same folder"))

    def test_fail_closed_step_covers_a_selector_that_abstains(self):
        self.assertIn("abstain", self.one_line(self.SKILL, "3. Dispatch by the eligibility rule"))
        self.assertIn("abstain", self.one_line(self.SKILL, "5. Fail closed."))

    def test_a_node_is_dispatched_at_most_once(self):
        text = read(self.SKILL)
        build = text[text.index("## Build it fail closed"):text.index("## Count the whole task")]
        self.assertIn("at most once", build)

    def test_every_figure_line_in_the_evidence_file_names_its_source_type(self):
        lines = lines_of(self.EVIDENCE)
        start = [i for i, line in enumerate(lines) if line.startswith("Sources:")][0]
        missing = [
            "%d: %s" % (i + 1, line[:70])
            for i, line in enumerate(lines)
            if i > start and not line.startswith("#")
            and re.search(r"\d\.\d", line) and "author self-eval" not in line
        ]
        self.assertEqual(missing, [], "figure lines with no source-type label:\n" + "\n".join(missing))


# --------------------------------------------------------------------------
# otel-genai-tracing
# --------------------------------------------------------------------------

class OtelGenaiTracingTest(OneLineMixin, unittest.TestCase):
    SKILL = "otel-genai-tracing/SKILL.md"
    CATALOGUE = "otel-genai-tracing/references/attributes.md"

    def test_the_agent_id_the_allow_list_keeps_has_an_attribute_name(self):
        allow = self.one_line(self.SKILL, "- Allow only:")
        self.assertIn("agent name and id", allow)
        line = self.one_line(self.CATALOGUE, "- Agents:")
        self.assertIn("`gen_ai.agent.id`", line)
        # SOURCES.md: v0.1.0 took the id and the version off the in-process agent span
        self.assertIn("gen_ai.agent.id and gen_ai.agent.version removed from the internal agent span",
                      squeeze(read("SOURCES.md")))
        self.assertIn("in-process agent span", line)


# --------------------------------------------------------------------------
# product-ai-architecture
# --------------------------------------------------------------------------

class ProductAiArchitectureTest(OneLineMixin, unittest.TestCase):
    SKILL = "product-ai-architecture/SKILL.md"

    def test_cache_rule_says_what_role_filtered_retrieval_means_for_it(self):
        self.assertIn("as a filter", self.one_line(self.SKILL, "Pass the user's roles or groups into retrieval"))
        line = self.one_line(self.SKILL, "Never cache an answer that depends on the user or tenant")
        self.assertIn("restricted passage", line)


# --------------------------------------------------------------------------
# prompt-compilation-and-post-training
# --------------------------------------------------------------------------

class PromptCompilationTest(OneLineMixin, unittest.TestCase):
    SKILL = "prompt-compilation-and-post-training/SKILL.md"
    EVIDENCE = "prompt-compilation-and-post-training/references/evidence.md"

    def test_the_target_the_loop_stops_on_is_written_down_before_round_one(self):
        self.assertIn("the target", self.one_line(self.SKILL, "6. Stop on the patience limit"))
        self.assertIn("Set the target before the loop",
                      read("prompt-compilation-and-post-training/references/loop.md"))
        self.assertIn("target", self.one_line(self.SKILL, "2. Before round one, write down"))

    def test_dspy_walkthrough_and_lora_figures_name_their_source_type(self):
        for words in ("78.1 percent", "10,000 times"):
            with self.subTest(line=words):
                self.assertRegex(self.one_line(self.EVIDENCE, words), LABEL)

    def test_a_second_climb_does_not_reuse_the_final_set(self):
        loop = read("prompt-compilation-and-post-training/references/loop.md")
        self.assertIn("run it once, at the end", loop)
        line = self.one_line(self.SKILL, "- Each climb (LoRA, GRPO) must beat the rung below")
        self.assertIn("fresh", line)


# --------------------------------------------------------------------------
# unhobbling-agent-harnesses
# --------------------------------------------------------------------------

class UnhobblingTest(OneLineMixin, unittest.TestCase):
    SKILL = "unhobbling-agent-harnesses/SKILL.md"

    def test_every_cost_or_percent_line_names_its_source_type(self):
        missing = []
        for rel in markdown_files("unhobbling-agent-harnesses"):
            for number, line in enumerate(lines_of(rel), 1):
                if re.search(r"\d¢|\d\s?%", line) and "provider self-eval" not in line:
                    missing.append("%s:%d: %s" % (rel, number, line[:60].encode("ascii", "replace").decode()))
        self.assertEqual(missing, [], "figure lines with no source-type label:\n" + "\n".join(missing))

    def test_keep_or_revert_rule_does_not_revert_a_raised_budget(self):
        step5 = self.one_line(self.SKILL, "5. For budgets, read the traces")
        self.assertIn("raise the working budget", step5)
        step4 = self.one_line(self.SKILL, "4. Keep the cut only if")
        self.assertIn("budget", step4)
        check = self.one_line(self.SKILL, "- Paired A/B:")
        self.assertIn("budget", check)


# --------------------------------------------------------------------------
# workload-authorization-grants
# --------------------------------------------------------------------------

class WorkloadAuthorizationGrantsTest(OneLineMixin, unittest.TestCase):
    SKILL = "workload-authorization-grants/SKILL.md"

    def test_negative_grants_exercise_each_of_the_ten_checks(self):
        text = read(self.SKILL)
        checks = re.findall(r"^   (\d+)\. (\w[\w ]*):", text, re.M)
        self.assertEqual([number for number, _name in checks], [str(n) for n in range(1, 11)])
        line = self.one_line(self.SKILL, "- Negative grants:")
        needs = {
            "1 Issuer": "`iss`",
            "2 Signature": "`alg`",
            "3 Type": "`typ`",
            "4 Audience": "`aud`",
            "5 Time (exp)": "`exp`",
            "5 Time (nbf)": "`nbf`",
            "6 Resource": "`resource`",
            "7 Your identifier": "`aud_tenant`",
            "8 Caller": "`workspace`",
            "9 Scope": "scope",
            "10 Replay": "`jti`",
        }
        missing = sorted(name for name, word in needs.items() if word not in line)
        self.assertEqual(missing, [], "the negative-grant list has no case for: " + ", ".join(missing))


# --------------------------------------------------------------------------
# Guards: true before this round's fixes, pinned so they stay true
# --------------------------------------------------------------------------

EXTERNAL_SKILLS = {"claude-api", "langfuse", "dspy", "fine-tuning-with-trl", "grpo-rl-training"}


class PointerGuards(unittest.TestCase):

    def test_every_references_pointer_resolves_and_no_reference_file_is_orphaned(self):
        for skill in SKILLS:
            with self.subTest(skill=skill):
                texts = {rel: read(rel) for rel in markdown_files(skill)}
                everything = "\n".join(texts.values())
                for target in sorted(set(re.findall(r"references/[A-Za-z0-9_./-]+\.md", everything))):
                    self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, skill, *target.split("/"))),
                                    "%s points at %s, which does not exist" % (skill, target))
                for rel in texts:
                    if "/references/" not in rel:
                        continue
                    name = rel.split("/references/", 1)[1]
                    others = "\n".join(text for other, text in texts.items() if other != rel)
                    self.assertIn(name, others, "%s is never pointed at" % rel)

    def test_not_for_names_a_repo_skill_or_a_known_skill_of_another_plugin(self):
        here = set(repo_skills())
        adaptation = read("docs/agent-adaptation.md")
        self.assertIn("claude-api", adaptation)        # the convention is documented there
        for skill in SKILLS:
            for _topic, target in not_for_handoffs(skill):
                with self.subTest(skill=skill, target=target):
                    self.assertTrue(target in here or target in EXTERNAL_SKILLS, target)

    def test_sibling_skills_named_in_where_this_skill_stops_exist(self):
        here = set(repo_skills())
        for skill in SKILLS:
            text = read(skill + "/SKILL.md")
            if "## Where this skill stops" not in text:
                continue
            section = text[text.index("## Where this skill stops"):]
            section = section[:section.index("\n## ", 3)] if "\n## " in section[3:] else section
            for name in re.findall(r"\b[a-z]+(?:-[a-z]+)+\b", section):
                if name.endswith(("-harness", "-caching", "-testing", "-prompt", "-audit", "-safety",
                                  "-calibration", "-mode", "-checklist", "-security", "-training",
                                  "-harnesses", "-production", "-frameworks")):
                    with self.subTest(skill=skill, named=name):
                        self.assertIn(name, here)


class FigureGuards(unittest.TestCase):

    def test_the_150000_to_2000_example_is_not_quoted_in_these_skills(self):
        for skill in SKILLS:
            for rel in markdown_files(skill):
                with self.subTest(file=rel):
                    self.assertNotRegex(read(rel), r"98\.7|150,000|150k")

    def test_unhobbling_table_changes_follow_from_its_own_baselines(self):
        rows = [line for line in lines_of("unhobbling-agent-harnesses/references/evidence.md")
                if re.match(r"\| [A-Z][^|]+\| [^|]+\| \d\.\d\d¢", line)]
        self.assertEqual(len(rows), 4)
        for row in rows:
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            without = float(re.search(r"(\d\.\d\d)¢", cells[2]).group(1))
            with_it = float(re.search(r"(\d\.\d\d)¢", cells[3]).group(1))
            stated = int(re.search(r"\+(\d+)%", cells[4]).group(1))
            with self.subTest(row=cells[0]):
                self.assertEqual(round((with_it - without) / without * 100), stated)
        budget = [line for line in lines_of("unhobbling-agent-harnesses/references/evidence.md")
                  if line.startswith("| Undersized token budgets")][0]
        self.assertIn("37 of 90 (41%)", budget)
        self.assertEqual(round(37 / 90 * 100), 41)

    def test_edg_savings_follow_from_the_token_figures_beside_them(self):
        text = read("executable-decision-graphs/SKILL.md")
        for before, after, saving in ((66.72, 47.02, 29.54), (96.28, 11.62, 87.93), (74.31, 55.27, 25.63)):
            with self.subTest(saving=saving):
                self.assertIn("%.2fk to %.2fk" % (before, after), text)
                self.assertIn("%.2f%%" % saving, text)
                self.assertAlmostEqual((before - after) / before * 100, saving, delta=0.02)

    def test_wag_draft_expiry_is_185_days_after_its_date(self):
        line = [l for l in lines_of("workload-authorization-grants/SKILL.md") if "Cite revision -02" in l]
        self.assertEqual(len(line), 1)
        self.assertIn("dated 2 November 2026, which expires 6 May 2027", line[0])
        self.assertEqual(datetime.date(2026, 11, 2) + datetime.timedelta(days=185), datetime.date(2027, 5, 6))


class OtelGuards(unittest.TestCase):

    def test_every_gen_ai_name_in_the_skill_is_in_the_catalogue(self):
        skill = read("otel-genai-tracing/SKILL.md")
        catalogue = read("otel-genai-tracing/references/attributes.md")
        for name in sorted(set(re.findall(r"`(gen_ai\.[a-z_.]+)`", skill))):
            with self.subTest(name=name):
                self.assertIn(name.rstrip("."), catalogue)


class WindowsSafetyGuards(unittest.TestCase):
    """Code reading only. Nothing here was run on Windows or macOS."""

    def test_no_crlf_no_bom_and_a_final_newline(self):
        for skill in SKILLS:
            for dirpath, _dirs, files in os.walk(os.path.join(REPO_ROOT, skill)):
                for name in files:
                    path = os.path.join(dirpath, name)
                    with open(path, "rb") as handle:
                        data = handle.read()
                    with self.subTest(file=os.path.relpath(path, REPO_ROOT)):
                        self.assertNotIn(b"\r", data)
                        self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
                        self.assertTrue(data.endswith(b"\n"))

    def test_no_shell_only_command_and_no_backslash_path(self):
        shell_only = re.compile(r"\bexport [A-Z_]+=|^source |&& |\| grep|\bchmod |\brm -rf|~/")
        for skill in SKILLS:
            for rel in markdown_files(skill):
                text = read(rel)
                with self.subTest(file=rel):
                    self.assertNotIn("```", text, "a fenced block appeared: check it runs in PowerShell and cmd too")
                    for span in re.findall(r"`([^`\n]+)`", text):
                        self.assertIsNone(shell_only.search(span), span)
                    self.assertIsNone(re.search(r"[A-Za-z0-9_]\\[A-Za-z0-9_]+\\", text))


if __name__ == "__main__":
    unittest.main()
