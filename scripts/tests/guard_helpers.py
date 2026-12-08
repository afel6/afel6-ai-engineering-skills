"""Shared payload builders and the loaded guard module for the pre-tool guard tests."""

import importlib.util
import json
import os
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "pre-tool-guard.py"))

_spec = importlib.util.spec_from_file_location("pre_tool_guard", SCRIPT)
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

ALLOWED = frozenset({"allowed.example"})


def claude(tool_name, tool_input, **extra):
    payload = {"hook_event_name": "PreToolUse", "tool_name": tool_name,
               "tool_input": tool_input, "session_id": "sess-1",
               "tool_use_id": "toolu_1", "cwd": "/tmp/proj"}
    payload.update(extra)
    return payload


def gemini(tool_name, tool_input, **extra):
    payload = {"hook_event_name": "BeforeTool", "tool_name": tool_name,
               "tool_input": tool_input, "session_id": "sess-1",
               "cwd": "/tmp/proj", "timestamp": "2026-12-04T10:00:00Z"}
    payload.update(extra)
    return payload


class DecideCase(unittest.TestCase):
    """decide() asserts. Each deny form is paired with an allow form for the nearest ordinary command."""

    def assert_deny(self, payload, allowed, rule):
        result = guard.decide(payload, allowed)
        self.assertEqual(result["decision"], "deny", payload)
        self.assertEqual(result["rule"], rule, payload)

    def assert_allow(self, payload, allowed, rule):
        result = guard.decide(payload, allowed)
        self.assertEqual(result["decision"], "allow", payload)
        self.assertEqual(result["rule"], rule, payload)

    def deny_forms(self, tool, commands, rule, allowed=ALLOWED, key="command"):
        for command in commands:
            with self.subTest(tool=tool, command=command):
                self.assert_deny(claude(tool, {key: command}), allowed, rule)

    def allow_forms(self, tool, commands, allowed=ALLOWED, key="command"):
        for command in commands:
            with self.subTest(tool=tool, command=command):
                result = guard.decide(claude(tool, {key: command}), allowed)
                self.assertEqual(result["decision"], "allow", (command, result))


def log_text(cwd):
    with open(os.path.join(cwd, ".claude", "hooks.log"), encoding="utf-8") as f:
        return f.read()


def last_event(cwd):
    return json.loads(log_text(cwd).splitlines()[-1])
