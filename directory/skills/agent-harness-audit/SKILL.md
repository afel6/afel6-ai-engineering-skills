---
name: agent-harness-audit
description: "Use when auditing how an AI coding agent is set up or built: an agent product's configuration (project instructions file, rules, skills, commands, delegates, MCP servers, permissions, guards proven to block) or your own harness's loop, tools, context, orchestration, safety and extensions, scored minimal/adequate/maximal, plus per-model harness profiles. Not for writing blocking guards (agent-harness-safety) or configuring provider APIs."
---

# Agent Harness Audit

Audit an agent harness with evidence, through one of two lenses, and fix each gap in the part of the harness where it lives.

## Pick the lens

- Lens A: you configure an existing coding agent (a commercial or open-source agent product). Audit 8 pillars that do 3 jobs. The framework comes from Aidan Murphy's harness videos.
- Lens B: you build or review your own harness. Score 7 subsystems against anchors. The subsystems come from the paper "Harness Engineering: Anatomy, Architecture, and Evolution of Coding Agents" (arXiv:2609.00006).
- Use both when you build your own harness on top of an agent product.

## Rules for both lenses

- Lens A marks each item present, missing or N/A. Lens B scores each subsystem minimal, adequate or maximal. Write the reason beside every mark.
- Mark a control N/A (inapplicable) only with a written reason that names the deliberate design decision behind it. No delegates or no MCP servers can qualify.
- Safety (configuration, guards, the stop-and-record subsystem) is never N/A.
- Score from what you observed, not from what config claims. A guard that never blocked anything is not a control. A delegate never called is not orchestration.
- Fix a gap in the subsystem where it lives, not by patching the prompt. A missing guard is a safety gap, not a wording problem.
- Most projects have one small piece of a harness, usually a context file. Galster et al. (arXiv:2602.14690, 2,853 repos, as cited in the video) found context files the top mechanism at 90.6 percent and every other mechanism under 20 percent (an independent study of public repos, read second hand through the video).

## Lens A: the 8 pillars

| Job | Pillar | What to check |
|---|---|---|
| What the model knows | Project instructions file | The project has one and the agent reads it every session. It holds the goal, the rules that must hold and the file names the agent must find. |
| What the model knows | Rules | Rules are checkable, not wishes. A rule the agent cannot test is a suggestion. |
| What the model knows | Skills | Skills are present and loaded for the task, and the agent knows which one applies. A skill in a folder the agent never reads is not a control. |
| What it can do | Commands | List each command and what it may do. A command that deletes data differs from one that only reads. |
| What it can do | Delegates | List each delegate agent and what it can touch. Give each only the tools and files its job needs. |
| What it can do | MCP servers | List the connected servers and the tools they expose. Run MCP tools as code and keep private data out of the prompt: see mcp-code-mode. |
| What keeps it in check | Configuration | Permissions, model, timeouts and what the agent may do without asking are set. Default approval prompts stay on. A mode that skips every approval prompt runs only inside a container or VM. |
| What keeps it in check | Guards | Guards are handlers the agent product runs before and after actions, outside the model. A guard that blocks a forbidden action is a control. A sentence in a prompt is not. |

Extra audit items:

- Run files: a goal file, a progress file read every session, and a check script that gates human review. harness-prompt shows how to run with them.
- System prompt as code: keep it in a versioned file, review changes, and run evals before every prompt change (evals-and-testing). One struck word such as "Never" can undo a rule while every dashboard check stays green. Input filters do not catch an edit to the prompt itself.
- Least access and human approval for risky actions live in agent-harness-safety.

## Credit a guard only on a recorded denial

- The guard must be registered in the agent's configuration AND have a recorded denial behind it.
- A denial is one log event that names that guard's ID with an explicit positive deny outcome, or one test case that names the test ID, the guard ID and the outcome together.
- No credit for a startup record such as "guard deny-write-prod registered", for "denied=false", for an event whose decision lets the action run (an allow or approve decision) whatever its reason says, or for an ID and the word "denied" on separate lines.
- No credit for a bare test file with no evidence it ran, or for a guard file that is not registered. That file is a draft, not a control.
- Give each guard a distinct ID and have the guard write that ID in every log event. When the platform does not provide an ID field, choose a stable identifier from the handler or command; a generic label such as "guard" is not enough.
- The configured event type, such as the before-action event, can identify an event only when a handler is registered under it. An empty handler list, or a matcher with no handler, registers nothing. When several guards share an event type, identify which guard produced the denial before crediting it.
- Keep evidence inside the audited project and distinguish a recorded denial from a registration message, a dry run, a failed test or a test that did not run. Review logs and test results for explicit positive-deny outcomes tied to the guard ID. A configuration file does not count as evidence that the guard fired.

## Run a lens-A review

This bundle contains no harness auditor. Inspect the audited project directly and record the evidence for each finding.

- Review project instructions, rules and skills for presence, clarity and actual use. Inventory commands, delegates, MCP servers, permissions and guards, including their permissions and potential side effects.
- Inspect every permission configuration and confirm that no mode skipping every approval prompt is on. A configuration entry that is malformed or unreadable leaves its behavior unknown; do not score it as safe.
- Confirm each guard is registered and has a positive recorded denial tied to its ID. A guard file, a registration message or an unrun test is not evidence that it blocked an action.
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
| Orchestration | Work is split into steps or delegates with a named owner for each. | A plan is written before work starts and checked after each step. | The plan is rewritten when a step fails, and the failure goes to a human with the plan attached. |
| Safety | Something stops a bad action before it runs and something records it after. | The stop is enforced outside the model, in a guard or permission check. The record is append-only. | Enforcement is tested with an observed denial. Each approval names the exact actor, target and action. |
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
| Language model integration | Configuration |
| Tools | Commands, MCP servers |
| Context management | Project instructions file, Skills, progress file |
| Orchestration | Delegates |
| Safety | Guards, Rules |
| Extensions | Skills, Commands, MCP servers |

## Start your own harness from a small scaffold

Use Listing 3 of the cited paper as an illustrative minimum viable harness, not as bundled code. It has a linear loop, a provider abstraction, four tools (command execution, file read, file write, search-and-replace), discovery of a project instructions file, threshold compaction, a turn cap and a cost cap. Review the paper and its licence before adapting its sample.

- It has no sandbox, no permission check and no approval step. Add safety (the lens B safety row, agent-harness-safety) before you run it on a real codebase.
- Check that your copy compiles with Python's py_compile module. Then confirm the four tools, the instructions-file discovery, max_turns 50 and max_cost 5.00.
- Grow it only from failures it cannot yet handle.

## When the model changes

Re-run the audit and cut what the new model no longer needs. One harness is not optimal for every model. LangChain reports the same model going from 52.8 to 66.5 percent on Terminal-Bench 2.0 with a better harness (+13.7 points, about 26 percent relative; February 2026). Keep one profile per model family. For provider-specific options (thinking, effort, tool choice, model migration), consult the current provider API documentation.
