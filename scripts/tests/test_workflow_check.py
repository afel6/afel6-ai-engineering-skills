"""Tests for scripts/workflow-check.py, the agent-workflow-orchestration checker.

Every check WFO-01..WFO-12 gets a planted fault that a plausible wrong
implementation would let through, beside the nearest spec that must pass.
The CLI tests cover exit codes 0, 1 and 2, --json, --strict, --self-test
and hostile input: an empty file, wrong JSON types, non-ASCII and RTL
text, huge numbers and missing fields.
"""

import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHECKER = os.path.join(REPO_ROOT, "scripts", "workflow-check.py")
RUN_TIMEOUT_SECONDS = 120
SIZE_CAP_BYTES = 10 * 1024 * 1024  # workflow-spec.md: a file over 10 MB exits 2
CHAIN_LOOP_STEPS = 30000  # a pass per loop edge over the whole chain would take far longer than the run timeout
LONG_PLACEHOLDER_CHARS = 1_000_000  # a scan that restarts at every letter of the name would take far longer


def loop_chain_spec(count):
    """A start step, `count` loop steps in a row, each with a loop edge back, and a terminal step."""
    steps = [{"id": "s0", "kind": "tool", "timeout_s": 1}]
    edges = []
    for i in range(1, count + 1):
        prev = "s0" if i == 1 else "l%d" % (i - 1)
        steps.append({"id": "l%d" % i, "kind": "loop", "timeout_s": 1, "max_iterations": 2, "stop_when": "ok"})
        edges += [{"from": prev, "to": "l%d" % i}, {"from": "l%d" % i, "to": prev, "loop": True}]
    steps.append({"id": "end", "kind": "tool", "timeout_s": 1, "terminal": True})
    edges.append({"from": "l%d" % count, "to": "end"})
    return {"start": "s0", "dead_letter": "dl", "steps": steps, "edges": edges}


def load_checker():
    spec = importlib.util.spec_from_file_location("workflow_check", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def good_spec():
    """A support-triage workflow that uses every step kind and passes every check."""
    backoff = {"max_attempts": 3, "initial_s": 1, "backoff": "exponential", "max_s": 20, "jitter": "full"}
    return {
        "workflow": "support-triage",
        "start": "classify",
        "dead_letter": "support-triage-dead-letter",
        "steps": [
            {"id": "classify", "kind": "llm", "timeout_s": 30, "retry": dict(backoff),
             "output_schema": {"type": "object", "required": ["intent"]}, "on_invalid": "approval"},
            {"id": "research", "kind": "fan_out", "timeout_s": 300, "max_concurrency": 5, "retry": dict(backoff)},
            {"id": "draft", "kind": "llm", "timeout_s": 60, "output_schema": "reply.v1", "retry": {"max_attempts": 1}},
            {"id": "judge", "kind": "llm", "timeout_s": 30, "retry": dict(backoff),
             "output_schema": {"type": "object", "required": ["score"]}},
            {"id": "refine", "kind": "loop", "timeout_s": 600, "max_iterations": 3,
             "stop_when": "judge.score >= 0.8"},
            {"id": "approval", "kind": "human", "timeout_s": 86400, "on_timeout": "escalate"},
            {"id": "refund", "kind": "tool", "timeout_s": 30, "side_effect": True,
             "idempotency_key": "{workflow_id}:refund", "compensation": "reverse_refund",
             "retry": {"max_attempts": 5, "initial_s": 2, "backoff": "exponential", "max_s": 60, "jitter": "full"}},
            {"id": "send_reply", "kind": "tool", "timeout_s": 30, "side_effect": True,
             "retry": {"max_attempts": 1}, "terminal": True},
            {"id": "escalate", "kind": "tool", "timeout_s": 30, "side_effect": True,
             "idempotency_key": "{workflow_id}:escalate", "retry": dict(backoff), "terminal": True},
            {"id": "reverse_refund", "kind": "tool", "timeout_s": 30, "side_effect": True,
             "idempotency_key": "{workflow_id}:reverse-refund",
             "retry": {"max_attempts": 10, "initial_s": 5, "backoff": "exponential", "max_s": 300, "jitter": "full"}},
        ],
        "edges": [
            {"from": "classify", "to": "research"},
            {"from": "research", "to": "draft"},
            {"from": "draft", "to": "judge"},
            {"from": "judge", "to": "refine"},
            {"from": "refine", "to": "draft", "loop": True},
            {"from": "refine", "to": "approval"},
            {"from": "approval", "to": "refund", "when": "approved"},
            {"from": "approval", "to": "send_reply", "when": "rejected"},
            {"from": "refund", "to": "send_reply"},
        ],
    }


def step(spec, sid):
    return next(s for s in spec["steps"] if isinstance(s, dict) and s.get("id") == sid)


def run_cli(args, env=None):
    full_env = dict(os.environ)
    full_env.update(env or {})
    return subprocess.run([sys.executable, "-B", CHECKER] + args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=RUN_TIMEOUT_SECONDS,
                          cwd=tempfile.gettempdir(), env=full_env)


class CheckerUnitBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wc = load_checker()

    def findings(self, spec):
        return self.wc.check_spec(spec, "spec.json")

    def failing(self, spec):
        return {f["id"] for f in self.findings(spec) if f["severity"] == "FAIL"}

    def warning(self, spec):
        return {f["id"] for f in self.findings(spec) if f["severity"] == "WARN"}

    def assertFails(self, spec, cid):
        self.assertIn(cid, self.failing(spec), self.findings(spec))

    def assertPasses(self, spec, cid):
        self.assertNotIn(cid, self.failing(spec), self.findings(spec))


class GoodSpecTest(CheckerUnitBase):
    def test_good_spec_has_no_finding_at_all(self):
        self.assertEqual(self.findings(good_spec()), [])

    def test_documented_example_has_no_finding_at_all(self):
        doc = os.path.join(REPO_ROOT, "agent-workflow-orchestration", "references", "workflow-spec.md")
        with open(doc, encoding="utf-8") as f:
            example = f.read().split("```json\n", 1)[1].split("```", 1)[0]
        self.assertEqual(self.findings(json.loads(example)), [])

    def test_every_finding_has_the_shared_fields(self):
        spec = good_spec()
        del step(spec, "draft")["timeout_s"]
        for f in self.findings(spec):
            self.assertEqual(set(f), {"id", "severity", "file", "line", "message", "evidence", "remediation"})
            self.assertEqual(f["file"], "spec.json")


class Wfo01StructureTest(CheckerUnitBase):
    def test_duplicate_step_id_fails(self):
        spec = good_spec()
        spec["steps"].append(dict(step(spec, "draft")))
        self.assertFails(spec, "WFO-01")

    def test_unknown_kind_fails(self):
        spec = good_spec()
        step(spec, "draft")["kind"] = "agent"
        self.assertFails(spec, "WFO-01")

    def test_edge_to_a_missing_step_fails_without_a_crash(self):
        spec = good_spec()
        spec["edges"].append({"from": "draft", "to": "no_such_step"})
        self.assertFails(spec, "WFO-01")

    def test_side_effect_written_as_a_string_fails(self):
        spec = good_spec()
        step(spec, "send_reply")["side_effect"] = "true"
        self.assertFails(spec, "WFO-01")

    def test_misspelled_field_fails_instead_of_skipping_its_check(self):
        for good, bad in (("side_effect", "sideEffect"), ("idempotency_key", "idempotencyKey"),
                          ("timeout_s", "timeoutS"), ("compensation", "Compensation")):
            with self.subTest(key=bad):
                spec = good_spec()
                refund = step(spec, "refund")
                refund[bad] = refund.pop(good)
                self.assertFails(spec, "WFO-01")

    def test_side_effect_misspelled_with_retries_and_no_key_fails(self):
        for bad in ("sideEffect", "side_effects", "has_side_effect", "isSideEffect", "Side-Effect", "side\teffect"):
            with self.subTest(key=bad):
                spec = good_spec()
                send = step(spec, "send_reply")
                del send["side_effect"]
                send.update({bad: True, "retry": dict(step(spec, "refund")["retry"])})
                self.assertFails(spec, "WFO-01")

    def test_free_note_fields_on_a_step_pass(self):
        spec = good_spec()
        step(spec, "refund").update({"description": "refund the order", "owner": "billing", "side.effect": "ledger",
                                     "side/effect": "ledger", "Kind:": "payment", "\u0130d": "R-1"})
        self.assertEqual(self.findings(spec), [])

    def test_missing_or_unknown_start_fails(self):
        for start in (None, "nowhere", 7):
            with self.subTest(start=start):
                spec = good_spec()
                if start is None:
                    del spec["start"]
                else:
                    spec["start"] = start
                self.assertFails(spec, "WFO-01")

    def test_wrong_json_types_for_a_step_or_edges_fail_without_a_crash(self):
        for mutate in (lambda s: s["steps"].append("draft"),
                       lambda s: s["steps"].append({"kind": "llm"}),
                       lambda s: s.update(edges={"from": "a"}),
                       lambda s: s["edges"].append(["classify", "draft"]),
                       lambda s: s["edges"].append({"from": "classify", "to": "draft", "loop": "yes"})):
            spec = good_spec()
            mutate(spec)
            with self.subTest(spec=spec.get("edges")):
                self.assertFails(spec, "WFO-01")


class Wfo02GraphShapeTest(CheckerUnitBase):
    def test_cycle_without_a_declared_loop_fails_and_names_its_steps(self):
        spec = good_spec()
        del spec["edges"][4]["loop"]
        found = [f for f in self.findings(spec) if f["id"] == "WFO-02" and f["severity"] == "FAIL"]
        self.assertTrue(found, self.findings(spec))
        for name in ("draft", "judge", "refine"):
            self.assertIn(name, found[0]["evidence"])
        self.assertNotIn("classify", found[0]["evidence"])

    def test_self_edge_without_loop_fails(self):
        spec = good_spec()
        spec["edges"].append({"from": "draft", "to": "draft"})
        self.assertFails(spec, "WFO-02")

    def test_loop_edge_from_a_step_that_is_not_a_loop_step_fails(self):
        spec = good_spec()
        spec["edges"][4] = {"from": "judge", "to": "draft", "loop": True}
        self.assertFails(spec, "WFO-02")

    def test_terminal_step_with_an_outgoing_edge_fails(self):
        spec = good_spec()
        spec["edges"].append({"from": "send_reply", "to": "escalate"})
        self.assertFails(spec, "WFO-02")

    def test_terminal_step_with_a_failure_route_passes(self):
        spec = good_spec()
        step(spec, "send_reply").update(kind="llm", output_schema="reply.v1", on_invalid="escalate")
        self.assertPasses(spec, "WFO-02")

    def test_cycle_through_an_on_invalid_route_fails(self):
        spec = good_spec()
        step(spec, "judge")["on_invalid"] = "draft"
        self.assertFails(spec, "WFO-02")

    def test_loop_edge_that_closes_no_cycle_is_a_warning_only(self):
        spec = good_spec()
        spec["edges"].append({"from": "refine", "to": "send_reply", "loop": True})
        self.assertNotIn("WFO-02", self.failing(spec))
        self.assertIn("WFO-02", self.warning(spec))

    def test_loop_edge_on_a_cycle_through_another_loop_edge_is_no_warning(self):
        spec = good_spec()
        spec["steps"].append({"id": "check", "kind": "loop", "timeout_s": 60, "max_iterations": 2,
                              "stop_when": "draft.ok"})
        spec["edges"][2] = {"from": "draft", "to": "check"}
        spec["edges"] += [{"from": "check", "to": "judge"}, {"from": "check", "to": "refine", "loop": True}]
        self.assertEqual(self.findings(spec), [])


class Wfo03ReachabilityTest(CheckerUnitBase):
    def test_unreachable_step_fails(self):
        spec = good_spec()
        spec["steps"].append({"id": "orphan", "kind": "tool", "timeout_s": 5, "terminal": True})
        found = [f for f in self.findings(spec) if f["id"] == "WFO-03"]
        self.assertTrue(any("orphan" in f["evidence"] for f in found), found)

    def test_non_terminal_dead_end_fails(self):
        spec = good_spec()
        step(spec, "send_reply")["terminal"] = False
        self.assertFails(spec, "WFO-03")

    def test_spec_with_no_terminal_step_fails(self):
        spec = good_spec()
        for s in spec["steps"]:
            s.pop("terminal", None)
        self.assertFails(spec, "WFO-03")

    def test_loop_with_no_exit_fails(self):
        spec = good_spec()
        spec["edges"] = [e for e in spec["edges"] if not (e["from"] == "refine" and e["to"] == "approval")]
        self.assertFails(spec, "WFO-03")

    def test_compensation_step_outside_the_main_path_is_not_unreachable(self):
        self.assertPasses(good_spec(), "WFO-03")


class Wfo04TimeoutTest(CheckerUnitBase):
    def test_missing_timeout_fails_on_every_kind(self):
        for sid in ("classify", "research", "refine", "approval", "refund"):
            with self.subTest(step=sid):
                spec = good_spec()
                del step(spec, sid)["timeout_s"]
                self.assertFails(spec, "WFO-04")

    def test_bad_timeout_values_fail(self):
        for value in (0, -5, True, "30", None, float("inf"), float("nan"), [30]):
            with self.subTest(value=value):
                spec = good_spec()
                step(spec, "approval")["timeout_s"] = value
                self.assertFails(spec, "WFO-04")

    def test_huge_finite_timeout_passes_without_a_crash(self):
        spec = good_spec()
        step(spec, "approval")["timeout_s"] = 10 ** 30
        self.assertPasses(spec, "WFO-04")


class Wfo05SideEffectTest(CheckerUnitBase):
    def test_side_effect_without_a_stated_retry_policy_fails(self):
        spec = good_spec()
        del step(spec, "send_reply")["retry"]
        self.assertFails(spec, "WFO-05")

    def test_retried_side_effect_without_a_key_fails_even_with_compensation(self):
        spec = good_spec()
        del step(spec, "refund")["idempotency_key"]
        self.assertFails(spec, "WFO-05")

    def test_explicit_no_retry_without_a_key_passes(self):
        self.assertPasses(good_spec(), "WFO-05")

    def test_key_that_changes_per_attempt_or_per_call_fails(self):
        for key in ("{workflow_id}:{attempt}", "refund-{now}", "${uuid4()}", "{ctx.attempt_number}", "{random}"):
            with self.subTest(key=key):
                spec = good_spec()
                step(spec, "refund")["idempotency_key"] = key
                self.assertFails(spec, "WFO-05")

    def test_key_from_a_call_or_a_camel_case_attempt_name_fails(self):
        for key in ("{uuid.uuid4().hex}", "${crypto.randomUUID()}", "{run_id}:{attemptNumber}",
                    "{run_id}:{retryCount}", "{random.randint(1,9)}",
                    "{secrets.token_hex(8)}",
                    "{datetime.now().isoformat()}", "{ulid()}", "{uuidv4()}", "{nanoid()}", "{time.time_ns()}",
                    "{time.monotonic()}", "{new Date().toISOString()}", "{crypto.randomBytes(8).toString('hex')}",
                    "{uuid.v4()}", "{get_random_id()}", "{ workflow.now()}", "{\tworkflow.uuid4()}"):
            with self.subTest(key=key):
                spec = good_spec()
                step(spec, "refund")["idempotency_key"] = key
                self.assertFails(spec, "WFO-05")

    def test_key_from_a_deterministic_workflow_helper_passes(self):
        for key in ("{workflow.uuid4()}", "{run_id}:{workflow.now().isoformat()}", "{Workflow.randomUUID()}"):
            with self.subTest(key=key):
                spec = good_spec()
                step(spec, "refund")["idempotency_key"] = key
                self.assertPasses(spec, "WFO-05")
                self.assertNotIn("WFO-05", self.warning(spec))

    def test_attempt_number_read_from_the_workflow_helper_still_fails(self):
        spec = good_spec()
        step(spec, "refund")["idempotency_key"] = "{run_id}:{workflow.info().attempt}"
        self.assertFails(spec, "WFO-05")

    def test_date_built_from_a_recorded_value_passes(self):
        spec = good_spec()
        step(spec, "refund")["idempotency_key"] = "{run_id}:{new Date(input.createdAt).getTime()}"
        self.assertPasses(spec, "WFO-05")

    def test_key_from_a_recorded_input_value_passes(self):
        for key in ("{event.timestamp}:{input.order_uuid}", "{event.createdAt}:{input.orderUuid}",
                    "{run_id}:{input.order_date}"):
            with self.subTest(key=key):
                spec = good_spec()
                step(spec, "refund")["idempotency_key"] = key
                self.assertPasses(spec, "WFO-05")
                self.assertNotIn("WFO-05", self.warning(spec))

    def test_key_template_shared_by_two_steps_is_a_warning(self):
        spec = good_spec()
        step(spec, "escalate")["idempotency_key"] = step(spec, "refund")["idempotency_key"]
        self.assertPasses(spec, "WFO-05")
        self.assertIn("WFO-05", self.warning(spec))

    def test_constant_key_is_a_warning_only(self):
        spec = good_spec()
        step(spec, "refund")["idempotency_key"] = "refund"
        self.assertPasses(spec, "WFO-05")
        self.assertIn("WFO-05", self.warning(spec))

    def test_key_that_is_not_a_non_empty_string_fails(self):
        for key in ("", "   ", 42, ["a"]):
            with self.subTest(key=key):
                spec = good_spec()
                step(spec, "refund")["idempotency_key"] = key
                self.assertFails(spec, "WFO-05")


class Wfo06RetryPolicyTest(CheckerUnitBase):
    def test_unbounded_or_ambiguous_max_attempts_fails(self):
        for value in (0, None, True, 2.5, "3", -1):
            with self.subTest(value=value):
                spec = good_spec()
                step(spec, "refund")["retry"]["max_attempts"] = value
                self.assertFails(spec, "WFO-06")

    def test_missing_max_attempts_fails(self):
        spec = good_spec()
        del step(spec, "refund")["retry"]["max_attempts"]
        self.assertFails(spec, "WFO-06")

    def test_retry_on_a_step_without_side_effects_is_checked_too(self):
        spec = good_spec()
        step(spec, "classify")["retry"] = {"max_attempts": 0}
        self.assertFails(spec, "WFO-06")

    def test_retry_that_is_not_an_object_fails(self):
        spec = good_spec()
        step(spec, "classify")["retry"] = 3
        self.assertFails(spec, "WFO-06")

    def test_retries_without_a_backoff_interval_fail(self):
        for mutate in (lambda r: r.pop("initial_s"), lambda r: r.update(initial_s=0),
                       lambda r: r.update(backoff="linear"), lambda r: r.pop("backoff"),
                       lambda r: r.update(max_s=1), lambda r: r.update(jitter="sometimes")):
            spec = good_spec()
            mutate(step(spec, "refund")["retry"])
            with self.subTest(retry=step(spec, "refund")["retry"]):
                self.assertFails(spec, "WFO-06")

    def test_max_s_equal_to_initial_s_passes(self):
        spec = good_spec()
        step(spec, "refund")["retry"].update(initial_s=2, max_s=2)
        self.assertPasses(spec, "WFO-06")

    def test_no_jitter_is_a_warning_that_strict_mode_fails(self):
        for mutate in (lambda r: r.update(jitter="none"), lambda r: r.pop("jitter")):
            spec = good_spec()
            mutate(step(spec, "refund")["retry"])
            with self.subTest(retry=step(spec, "refund")["retry"]):
                self.assertNotIn("WFO-06", self.failing(spec))
                self.assertIn("WFO-06", self.warning(spec))

    def test_llm_or_fan_out_step_with_no_stated_retry_is_a_warning(self):
        for sid in ("judge", "research"):
            with self.subTest(step=sid):
                spec = good_spec()
                del step(spec, sid)["retry"]
                self.assertNotIn("WFO-06", self.failing(spec))
                self.assertIn("WFO-06", self.warning(spec))

    def test_whole_number_written_as_a_float_passes(self):
        spec = good_spec()
        step(spec, "refund")["retry"]["max_attempts"] = 5.0
        step(spec, "research")["max_concurrency"] = 4.0
        step(spec, "refine")["max_iterations"] = 3.0
        self.assertEqual(self.findings(spec), [])

    def test_single_attempt_needs_no_backoff(self):
        spec = good_spec()
        self.assertEqual(step(spec, "send_reply")["retry"], {"max_attempts": 1})
        self.assertPasses(spec, "WFO-06")


class Wfo07CompensationTest(CheckerUnitBase):
    def test_compensation_naming_a_missing_step_or_itself_fails(self):
        for target in ("no_such_step", "refund", "", 5):
            with self.subTest(target=target):
                spec = good_spec()
                step(spec, "refund")["compensation"] = target
                self.assertFails(spec, "WFO-07")

    def test_compensation_step_without_a_key_fails(self):
        spec = good_spec()
        del step(spec, "reverse_refund")["idempotency_key"]
        self.assertFails(spec, "WFO-07")

    def test_compensation_step_that_is_never_retried_fails(self):
        spec = good_spec()
        step(spec, "reverse_refund")["retry"] = {"max_attempts": 1}
        self.assertFails(spec, "WFO-07")


class Wfo08HumanStepTest(CheckerUnitBase):
    def test_human_step_without_a_timeout_route_fails(self):
        for value in (None, "nowhere", "approval", ""):
            with self.subTest(on_timeout=value):
                spec = good_spec()
                if value is None:
                    del step(spec, "approval")["on_timeout"]
                else:
                    step(spec, "approval")["on_timeout"] = value
                self.assertFails(spec, "WFO-08")


class Wfo09FanOutTest(CheckerUnitBase):
    def test_fan_out_without_a_concurrency_cap_fails(self):
        for value in (None, 0, "5", True, 1.5):
            with self.subTest(value=value):
                spec = good_spec()
                if value is None:
                    del step(spec, "research")["max_concurrency"]
                else:
                    step(spec, "research")["max_concurrency"] = value
                self.assertFails(spec, "WFO-09")


class Wfo10LlmOutputTest(CheckerUnitBase):
    def test_llm_step_with_neither_schema_nor_fallback_fails(self):
        spec = good_spec()
        del step(spec, "draft")["output_schema"]
        self.assertFails(spec, "WFO-10")

    def test_empty_or_wrongly_typed_schema_fails(self):
        for value in ({}, "", None, 3, []):
            with self.subTest(value=value):
                spec = good_spec()
                step(spec, "draft")["output_schema"] = value
                self.assertFails(spec, "WFO-10")

    def test_fallback_route_alone_passes(self):
        spec = good_spec()
        del step(spec, "classify")["output_schema"]
        self.assertPasses(spec, "WFO-10")

    def test_fallback_route_to_a_missing_step_fails(self):
        spec = good_spec()
        step(spec, "classify")["on_invalid"] = "nowhere"
        self.assertFails(spec, "WFO-10")


class Wfo11LoopCapTest(CheckerUnitBase):
    def test_loop_without_a_cap_or_stop_criterion_fails(self):
        for field, value in (("max_iterations", None), ("max_iterations", 0), ("max_iterations", True),
                             ("max_iterations", "3"), ("stop_when", None), ("stop_when", "  "),
                             ("stop_when", 1)):
            with self.subTest(field=field, value=value):
                spec = good_spec()
                if value is None:
                    del step(spec, "refine")[field]
                else:
                    step(spec, "refine")[field] = value
                self.assertFails(spec, "WFO-11")


class Wfo12DeadLetterTest(CheckerUnitBase):
    def test_missing_or_blank_dead_letter_fails(self):
        for value in (None, "", " ", 0):
            with self.subTest(value=value):
                spec = good_spec()
                if value is None:
                    del spec["dead_letter"]
                else:
                    spec["dead_letter"] = value
                self.assertFails(spec, "WFO-12")


class HostileValuesUnitTest(CheckerUnitBase):
    def test_non_ascii_and_rtl_step_ids_are_handled(self):
        spec = good_spec()
        text = json.dumps(spec).replace("approval", "مراجعة")
        self.assertEqual(self.findings(json.loads(text)), [])

    def test_rtl_override_in_an_id_is_escaped_in_the_finding(self):
        spec = good_spec()
        spec["steps"].append({"id": "evil\u202etxt", "kind": "tool", "timeout_s": 5, "terminal": True})
        found = [f for f in self.findings(spec) if f["id"] == "WFO-03"]
        self.assertTrue(found)
        self.assertNotIn("\u202e", json.dumps(found, ensure_ascii=False))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, content):
        path = os.path.join(self.tmp.name, name)
        mode = "wb" if isinstance(content, bytes) else "w"
        with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as f:
            f.write(content)
        return path

    def assertCleanError(self, proc):
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len([ln for ln in proc.stderr.splitlines() if ln.strip()]), 1, proc.stderr)

    def test_good_spec_exits_0(self):
        proc = run_cli([self.write("good.json", json.dumps(good_spec()))])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OK", proc.stdout)

    def test_failing_spec_exits_1_and_json_lists_findings(self):
        spec = good_spec()
        del spec["dead_letter"]
        proc = run_cli([self.write("bad.json", json.dumps(spec)), "--json"])
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["failed"], 1)
        self.assertEqual([f["id"] for f in report["findings"]], ["WFO-12"])

    def test_strict_fails_on_a_warning(self):
        spec = good_spec()
        step(spec, "refund")["retry"]["jitter"] = "none"
        path = self.write("warn.json", json.dumps(spec))
        self.assertEqual(run_cli([path]).returncode, 0)
        self.assertEqual(run_cli([path, "--strict"]).returncode, 1)

    def test_self_test_passes_and_collapses_to_one_line(self):
        proc = run_cli(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, proc.stdout)
        count = int(lines[0].split("/")[0].split()[-1])
        self.assertGreaterEqual(count, 10)

    def test_bad_input_exits_2_with_one_clean_line(self):
        cases = {
            "empty": b"",
            "spaces": b"   \n",
            "not_utf8": b"\xff\xfe\x00{",
            "not_json": b"{steps: [}",
            "root_list": b"[]",
            "steps_missing": b'{"start": "a"}',
            "steps_not_list": b'{"steps": "a"}',
            "steps_empty": b'{"steps": []}',
            "duplicate_key": b'{"steps": [{"id": "a", "id": "b"}]}',
            "nan": b'{"steps": [{"id": "a", "timeout_s": NaN}]}',
            "huge_digits": ('{"steps": [{"id": "a", "timeout_s": %s}]}' % ("9" * 5000)).encode("ascii"),
            "deep": ("[" * 100000 + "]" * 100000).encode("ascii"),
        }
        for name, content in cases.items():
            with self.subTest(case=name):
                self.assertCleanError(run_cli([self.write(name + ".json", content)]))

    def test_missing_path_folder_and_no_argument_exit_2(self):
        for args in ([os.path.join(self.tmp.name, "absent.json")], [self.tmp.name], []):
            with self.subTest(args=args):
                self.assertCleanError(run_cli(args))

    def test_long_chain_of_loop_steps_is_checked_without_a_hang(self):
        proc = run_cli([self.write("chain.json", json.dumps(loop_chain_spec(CHAIN_LOOP_STEPS)))])
        self.assertEqual(proc.returncode, 0, proc.stdout[-500:] + proc.stderr)
        self.assertIn("%d steps" % (CHAIN_LOOP_STEPS + 2), proc.stdout)

    def test_long_key_placeholder_is_checked_without_a_hang(self):
        spec = good_spec()
        step(spec, "refund")["idempotency_key"] = "{" + "a" * LONG_PLACEHOLDER_CHARS + "}"
        proc = run_cli([self.write("long_key.json", json.dumps(spec))])
        self.assertEqual(proc.returncode, 0, proc.stdout[-500:] + proc.stderr)

    def test_file_over_the_size_cap_exits_2_and_one_at_the_cap_is_read(self):
        text = json.dumps(good_spec())
        at_cap = self.write("at_cap.json", text + " " * (SIZE_CAP_BYTES - len(text)))
        over_cap = self.write("over_cap.json", text + " " * (SIZE_CAP_BYTES - len(text) + 1))
        self.assertEqual(run_cli([at_cap]).returncode, 0)
        proc = run_cli([over_cap])
        self.assertCleanError(proc)
        self.assertIn("too large", proc.stderr)

    def test_bom_is_accepted(self):
        path = self.write("bom.json", b"\xef\xbb\xbf" + json.dumps(good_spec()).encode("utf-8"))
        self.assertEqual(run_cli([path]).returncode, 0)

    def test_non_ascii_file_name_and_ids_on_a_cp1252_console(self):
        spec = good_spec()
        text = json.dumps(spec, ensure_ascii=False).replace("approval", "בדיקה")
        spec = json.loads(text)
        del spec["dead_letter"]
        del step(spec, "בדיקה")["on_timeout"]
        path = self.write("مواصفة_测试.json", json.dumps(spec, ensure_ascii=False))
        proc = run_cli([path], env={"PYTHONIOENCODING": "cp1252"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("WFO-08", proc.stdout)

    def test_direction_override_in_the_file_name_is_escaped_everywhere(self):
        spec = good_spec()
        del spec["dead_letter"]
        path = self.write("evil\u202enosj.json", json.dumps(spec))
        text, as_json = run_cli([path]), run_cli([path, "--json"])
        missing = run_cli([os.path.join(self.tmp.name, "absent\u202e.json")])
        self.assertEqual((text.returncode, as_json.returncode), (1, 1), text.stdout + text.stderr)
        report = json.loads(as_json.stdout)
        self.assertIn("\\u202e", report["spec"])
        for out in (text.stdout, as_json.stdout, report["spec"], report["findings"][0]["file"], missing.stderr):
            self.assertNotIn("\u202e", out)
        self.assertCleanError(missing)


if __name__ == "__main__":
    unittest.main()
