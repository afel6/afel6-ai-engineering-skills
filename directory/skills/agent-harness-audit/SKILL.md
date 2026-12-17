---
name: agent-harness-audit
description: "Use when auditing how an AI coding agent is set up or built: Claude Code config (CLAUDE.md, rules, skills, commands, subagents, MCP, settings, hooks proven to fire) or your own harness's loop, tools, context, orchestration, safety and extensions, scored minimal/adequate/maximal, plus per-model harness profiles. Not for writing deny hooks (agent-harness-safety) or configuring provider APIs."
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
- Give each hook a distinct ID and have the hook write that ID in every log event. When the platform does not provide an ID field, choose a stable identifier from the handler or command; a generic label such as "hook" is not enough.
- The settings event type, such as `PreToolUse`, can identify an event only when a handler is registered under it. An empty handler list or matcher with no hooks registers nothing. When several hooks share an event type, identify which hook produced the denial before crediting it.
- Keep evidence inside the audited project and distinguish a recorded denial from a registration message, a dry run, a failed test or a test that did not run. Review logs and test results for explicit positive-deny outcomes tied to the hook ID. A settings file does not count as evidence that the hook fired.

## Run a lens-A review

This bundle contains no harness auditor. Inspect the audited project directly and record the evidence for each finding.

- Review project instructions, rules and skills for presence, clarity and actual use. Inventory commands, subagents, MCP servers, settings and hooks, including their permissions and potential side effects.
- Inspect every settings file and confirm permissive bypass modes are absent. A setting that is malformed or unreadable leaves its behavior unknown; do not score it as safe.
- Confirm each hook is registered and has a positive recorded denial tied to its ID. A hook file, a registration message or an unrun test is not evidence that it blocked an action.
- Check that project-owned verification commands perform real checks, and inspect how prompt and rule changes are versioned and reviewed.
- Record each pillar as present, missing or N/A with a reason and evidence. Mark N/A only for a deliberate inapplicable design choice; safety is never N/A.
- Review only evidence from the audited project and its controlling repository. A nested repository cannot vouch for files controlled by a parent repository.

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

Use Listing 3 of the cited paper as an illustrative minimum viable harness, not as bundled code. It has a linear loop, a provider abstraction, four tools (bash, read_file, write_file, search_replace), AGENTS.md context discovery, threshold compaction, a turn cap and a cost cap. Review the paper and its licence before adapting its sample.

- It has no sandbox, no permission check and no approval step. Add safety (the lens B safety row, agent-harness-safety) before you run it on a real codebase.
- Check your copy: `python -m py_compile <your copy>`. Then confirm the four tools, the AGENTS.md discovery, max_turns 50 and max_cost 5.00.
- Grow it only from failures it cannot yet handle.

## When the model changes

Re-run the audit and cut what the new model no longer needs. One harness is not optimal for every model. LangChain reports the same model going from 52.8 to 66.5 percent on Terminal-Bench 2.0 with a better harness (+13.7 points, about 26 percent relative; February 2026). Keep one profile per model family. For Claude-specific settings (thinking, effort, tool choice, model migration), consult the current provider API documentation.

## References

- Read [references/profiles.md](references/profiles.md) when one harness runs under several model families or moves to another model.
- Read [references/paper-findings.md](references/paper-findings.md) when comparing your harness with production harnesses or deciding what to build next.
- Read [references/worked-audit.md](references/worked-audit.md) when you want a completed lens-B audit to copy the format from.
