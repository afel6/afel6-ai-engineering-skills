---
name: agent-harness-audit
description: "Use when auditing how an AI coding agent is set up or built: Claude Code config (CLAUDE.md, rules, skills, commands, subagents, MCP, settings, hooks proven to fire) or your own harness's loop, tools, context, orchestration, safety and extensions, scored minimal/adequate/maximal, plus per-model harness profiles. Not for writing deny hooks (agent-harness-safety) or Claude API settings (claude-api)."
---

# Agent Harness Audit

Audit an agent harness with evidence, through one of two lenses, and fix each gap in the part of the harness where it lives.

## Pick the lens

- Lens A: you configure an existing coding agent (Claude Code or similar). Audit 8 pillars that do 3 jobs. The framework comes from Aidan Murphy's harness videos.
- Lens B: you build or review your own harness. Score 7 subsystems against anchors. The subsystems come from the paper "Harness Engineering: Anatomy, Architecture, and Evolution of Coding Agents" (arXiv:2609.00006).
- Use both when you build your own harness on top of an agent product.

## Rules for both lenses

- Lens A marks each item present, missing or N/A. Lens B scores each subsystem minimal, adequate or maximal. Write the reason beside every mark.
- Mark a control N/A (inapplicable) only with a written reason that names the deliberate design decision behind it. No subagents or no MCP servers can qualify.
- Safety (settings, hooks, the stop-and-record subsystem) is never N/A.
- Score from what you observed, not from what config claims. A hook that never fired is not a control. A subagent never called is not orchestration.
- Fix a gap in the subsystem where it lives, not by patching the prompt. A missing hook is a safety gap, not a wording problem.
- Most projects have one small piece of a harness, usually a context file. Galster et al. (arXiv:2602.14690, 2,853 repos, as cited in the video) found context files the top mechanism at 90.6 percent and every other mechanism under 20 percent (an independent study of public repos, read second hand through the video).

## Lens A: the 8 pillars

| Job | Pillar | What to check |
|---|---|---|
| What the model knows | CLAUDE.md | The project has one and the agent reads it every session. It holds the goal, the rules that must hold and the file names the agent must find. |
| What the model knows | Rules | Rules are checkable, not wishes. A rule the agent cannot test is a suggestion. |
| What the model knows | Skills | Skills are installed and loaded for the task, and the agent knows which one applies. A skill in a folder the agent never reads is not a control. |
| What it can do | Commands | List each command and what it may do. A command that deletes data differs from one that only reads. |
| What it can do | Subagents | List each subagent and what it can touch. Give each only the tools and files its job needs. |
| What it can do | MCP servers | List the connected servers and the tools they expose. Run MCP tools as code and keep private data out of the prompt: see mcp-code-mode. |
| What keeps it in check | Settings | Permissions, model, timeouts and what the agent may do without asking are set. Default permission prompts stay on. Bypass mode runs only inside a container or VM. |
| What keeps it in check | Hooks | Hooks run before and after actions. A hook that blocks a forbidden action is a control. A sentence in a prompt is not. |

Extra audit items:

- Run files: a goal file, a progress file read every session, and a check script that gates human review. harness-prompt shows how to run with them.
- System prompt as code: keep it in a versioned file, review changes, and run evals before every prompt change (evals-and-testing). One struck word such as "Never" can undo a rule while every dashboard check stays green. Input filters do not catch an edit to the prompt itself.
- Least access and human approval for risky actions live in agent-harness-safety.

## Credit a hook only on a recorded denial

- The hook must be registered in settings or config AND have a recorded denial behind it.
- A denial is one log event that names that hook's ID with an explicit positive deny outcome, or one test case that names the test ID, the hook ID and the outcome together.
- No credit for a startup record such as "hook deny-write-prod registered", for "denied=false", for an event whose decision lets the action run (`"permissionDecision": "allow"`, `decision=approve`) whatever its reason says, or for an ID and the word "denied" on separate lines.
- No credit for a bare test file with no evidence it ran, or for a hook file that is not registered. That file is a draft, not a control.
- Give each hook a distinct ID and have the hook write that ID in every log event. Claude Code hook handlers have no ID field, so the script takes the ID from the handler's command. It uses the script's file name without its extension (`pre-tool-guard` from `python3 .claude/hooks/pre-tool-guard.py`), or a bare command's own name. The bare word "hook" is not an ID.
- The script also accepts the settings event type, such as `PreToolUse`, as an ID, but only when a handler is registered under it: an event with an empty list, or a matcher with no hooks, registers nothing. Every hook on that event shares it, so a line such as `PreToolUse Bash denied` earns HAR-08 without saying which hook denied. When the evidence names only the event type, check by hand which registered hook wrote it before you credit that hook.
- Keep the evidence inside the audited project, at most four folders below its root. Use either a hooks log ending in .log, .txt or .json (for example .claude/hooks.log), or a test-result file ending in .log, .txt, .xml, .json, .out or .tap with test, result or output in its file name. The settings file never counts as its own evidence. A line that says nothing was denied earns no credit (`not denied`, `wasn't blocked`, `0 denied`, `would deny` in a dry run), and neither does a test case that failed or did not run: `FAILED`, a TAP `not ok` line, a TAP `# SKIP` or `# TODO` directive, a JUnit `<failure>`, `<error>` or `<skipped>` element. A JUnit `<testcase>` with none of those children is a passing case, and it counts when the case itself (its classname and name, and what it printed) names the hook ID and the denial. Every registered hook named in an evidence file is checked on its own, so a denial recorded by the second registered hook counts as much as one by the first. Of an evidence file over 1,000,000 characters the script reads the first 1,000,000 characters and the last 1,000,000 bytes, so keep the denial near the start or the end of a very large log. Folders named `.git`, `node_modules`, `.venv`, `venv` and `__pycache__` are not searched.

## Run the lens-A presence check

`python "${CLAUDE_SKILL_DIR}/scripts/harness-audit.py" <project-dir>`

- The script only reads the audited tree. For HAR-12, git, taken only from an absolute PATH folder and never from the current one, only reads the index, HEAD, ignore rules and `core.filemode`, and the script hashes each prompt file itself, so no filter, diff driver, pager, fsmonitor, hook or fetch set in that tree's git config runs. The repo that holds the audited folder judges every prompt file in it by that repo's own index and HEAD, so a repo planted in a subfolder cannot vouch for one. HAR-12 reads CRLF line ends where git stored LF (and no other change) as clean, a prompt file that git ignores as clean too (`git status` lists nothing for it) unless HEAD still holds it (after `git rm --cached`, which reads as a staged deletion, `D`), one that sits in a submodule as untracked, and one that a filter rewrites (Git LFS, for one) as changed. When git is missing or cannot read the folder as a work tree (a bad config line, an unknown repository extension, `core.bare`, a `core.worktree` elsewhere, or an owner check passed only by a system-level `safe.directory`), no prompt file passes: each warns that its status is unknown, or, with no `.git` folder at or up to two levels above the audited folder, that it is not under version control.
- Add `--json` for machine output. Add `--strict` to fail on warnings. Add `--crosswalk` to print the 8-pillar to 7-subsystem map.
- Exit 0 means no failing check. Exit 1 means at least one check failed (with `--strict`, a warning too). Exit 2 means the audit could not run: the path is missing or not a folder, or an argument is wrong. HAR-07 (settings) and HAR-08 (hooks) fail when missing. Other checks warn.
- HAR-07 reads every settings file it finds (`.claude/settings.json`, `.claude/settings.local.json`, `settings.json`): `bypassPermissions` in any one fails, and when there are two or more settings files, so does any one of them that is not a readable JSON object (first or second), because the audit cannot tell what it switches off.
- A file counts as present only when it is UTF-8 text with something in it (a byte-order mark is fine). A file of blank lines counts as missing. A file that is not UTF-8 (UTF-16, binary) is not read, counts as missing, and is named in the report (`unreadable` in `--json`). Hook evidence logs are the one exception: bytes that do not decode are replaced, and the line must still name the hook and the denial.
- HAR-11 counts a script named `check` or `checks`, alone or followed by `-`, `_` or `.` (`check.sh`, `check-types.ts`, `check_all.py`), a real `test` or `check` command in `package.json` (not the `no test specified` placeholder, and not a command that only echoes or runs `true` or `exit 0`), or a `check:`/`test:` Makefile target. `checkbox.ts` and `checkout.js` are not check scripts.
- A test case that failed is never a recorded denial, whatever the file is called.
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- Mark a control N/A in a `harness-audit.json` at the project root, for example `{"not_applicable": {"HAR-05": "no subagents in this project"}}`. Safety pillars cannot be marked.
- The script audits presence and recorded denials, not quality. Read what it finds.

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

## Lens B: the 7 subsystems and their anchors

Minimal means it exists and works. Adequate means it handles the failure you would actually meet. Maximal means it handles that failure and proves it.

| Subsystem | Minimal | Adequate | Maximal |
|---|---|---|---|
| Loop | Runs a turn cycle and stops on a turn cap or a done signal. | Also stops on a cost cap and on a stall rule for turns with no progress. | Also restarts a failed turn from a checkpoint, not from scratch. |
| Language model integration | Calls one model and handles a reply. | Retries transient errors and falls back to a second model. | Also streams, caps tokens per turn and records the model version with each turn. |
| Tools | Every tool is listed with what it can read or change. | Every tool also declares its failure modes and is tested against them. | Tools also support a dry run and report what they would change first. |
| Context management | Builds context from a stated set of sources and drops something when it gets too long. | The task and standing instructions are pinned and never dropped. Dropped material is logged. | Compaction keeps a summary of what was dropped, and the summary is itself checked. |
| Orchestration | Work is split into steps or subagents with a named owner for each. | A plan is written before work starts and checked after each step. | The plan is rewritten when a step fails, and the failure goes to a human with the plan attached. |
| Safety | Something stops a bad action before it runs and something records it after. | The stop is enforced outside the model, in a hook or permission check. The record is append-only. | Enforcement is tested with an observed denial. Each approval names the exact actor, target and action. |
| Extensions | A new skill, command or integration can be added without editing the core. | Added pieces load on demand and can be removed without breaking the harness. | Added pieces are versioned and the harness reports which versions it loaded. |

- Record which parts are hand-rolled and which come from a library.
- An inapplicable capability is excluded from that subsystem's denominator, not scored as a failure. Its justification stays in the record.
- Write findings under the seven headings.
- Lens B is scored by a person. No script can decide minimal, adequate or maximal.

## Crosswalk

This is a practical crosswalk, not an exact equivalence. The loop is cross-cutting: the goal file sets the target, the progress file carries state between turns, and the check script decides when work is done.

| Subsystem | Pillars |
|---|---|
| Loop | Goal file, progress file, check script |
| Language model integration | Settings |
| Tools | Commands, MCP servers |
| Context management | CLAUDE.md, Skills, progress file |
| Orchestration | Subagents |
| Safety | Hooks, Rules |
| Extensions | Skills, Commands, MCP servers |

## Start your own harness from a small scaffold

Copy the paper's ~90-line minimum viable harness: `${CLAUDE_SKILL_DIR}/examples/harness-anatomy/minimum_viable_harness.py` (Listing 3 of the paper, attribution in its header). It has a linear loop, a provider abstraction, four tools (bash, read_file, write_file, search_replace), AGENTS.md context discovery, threshold compaction, a turn cap and a cost cap.

- It has no sandbox, no permission check and no approval step. Add safety (the lens B safety row, agent-harness-safety) before you run it on a real codebase.
- Check your copy: `python -m py_compile <your copy>`. Then confirm the four tools, the AGENTS.md discovery, max_turns 50 and max_cost 5.00.
- Grow it only from failures it cannot yet handle.

## When the model changes

Re-run the audit and cut what the new model no longer needs. One harness is not optimal for every model. LangChain reports the same model going from 52.8 to 66.5 percent on Terminal-Bench 2.0 with a better harness (+13.7 points, about 26 percent relative; February 2026). Keep one profile per model family. For Claude-specific settings (thinking, effort, tool choice, model migration), use the claude-api skill.

## References

- Read [references/profiles.md](references/profiles.md) when one harness runs under several model families or moves to another model.
- Read [references/paper-findings.md](references/paper-findings.md) when comparing your harness with production harnesses or deciding what to build next.
- Read [references/worked-audit.md](references/worked-audit.md) when you want a completed lens-B audit to copy the format from.
