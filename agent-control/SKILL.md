# Agent Control

Use this skill whenever an agent builds for you and you want it to stay inside the lines — what it may read, what it may do, and what must stop it. The model is the least of it. Control lives in what you build around the model, not in what you type into it.

The framework below comes from Aidan Murphy's harness videos, and the prompt-as-code lesson comes from Mohamed Nabil's video about building a company AI product. This skill does not repeat agent-harness-safety — use that one for deny hooks, per-agent identities, human approval and the audit log — and it does not repeat harness-prompt — use that one for the plan, context, tools, checks and rules inside one long task, and for keeping CLAUDE.md current.

## Audit the harness: 8 pillars, 3 jobs

A good harness has eight pillars that do three jobs, from Aidan Murphy's video. Audit them before a build and after every change: list the eight, mark each one present, missing, or not applicable with a reason, and build only the missing ones. A control that genuinely does not apply to this project — no subagents run here, no MCP servers are connected — is marked N/A with the reason written down, not forced into a pass or a fail. Safety controls are never N/A: settings and hooks apply to every project. Most projects have only one tiny piece of a proper harness — usually just a context file. A study of 2,853 open-source GitHub repos found exactly that, with context files the top mechanism at 90.6 percent and the others under 20 percent (Galster et al., "Harness Engineering for Agentic AI Coding Tools", arXiv:2602.14690, as cited in the video).

What the model knows:

- CLAUDE.md — does the project have one, and does the agent actually read it every session? Put the goal, the rules that must hold, and the file names it must find there.
- Rules — are the rules written as checkable rules, not wishes? A rule the agent cannot test is a suggestion, not a control.
- Skills — are the skills installed and loaded for this task, and does the agent know which one applies? A skill sitting in a folder the agent never reads is not a control.

What it can do:

- Commands — which commands exist, and what is each one allowed to do? A command that can delete data is not the same as a command that can only read.
- Subagents — which subagents run, and what can each one touch? Split the work across subagents, and give each one only the tools and files its job needs.
- MCP servers — which servers are connected, and what tools do they expose? Run MCP tools as code, and keep private data out of the prompt — see mcp-code-mode.

What keeps it in check:

- Settings — are the settings set: permissions, model, timeouts, and what the agent may do without asking? Default permission prompts stay on; bypass mode runs only inside a container or a virtual machine.
- Hooks — are hooks in place that run before and after actions? A hook that blocks a forbidden action is a control; a sentence in a prompt is not. See agent-harness-safety for deny hooks.
- Credit a hook only on a recorded denial tied to that hook, never on a file that merely exists. A hook counts as present when it is registered in the settings or config and there is a recorded denial behind it: a log event showing the hook denied an action — the registered hook's ID and an explicit outcome in that same event, a decision the hook made about an action — or a test result in which one test case and its result name the test ID, the hook ID, and the outcome together. Match the hook ID, test ID, and outcome in one event or one case — a denial about one hook and a pass about another prove nothing about either, and a log where the hook ID sits on one line and the word "denied" on another proves nothing either, because the two lines may describe two different actions. A startup record earns no credit: a log line such as "hook deny-write-prod registered" names the hook and contains the word "deny" inside its name, but no denial ever happened, so it is not evidence. Read the recorded decision value, not just the word: a line recording "denied=false" contains the word "denied" but the value says the action was not denied, so it is not evidence that the action was blocked — only an explicit positive decision counts. A bare test file with no evidence it ran does not count, and a log that never shows a denial proves nothing. Give each hook a distinct ID so the match is meaningful — the bare word 'hook' is not an ID. A hook file sitting in a directory with no registration and no run behind it gets no credit — it is a draft, not a control.

## Unify the two maps: 8 pillars vs 7 subsystems

This repo has two maps of the same thing, and reading both without a bridge is confusing. harness-anatomy maps a harness by its architecture — seven subsystems, from the Inclusive Brains paper. This skill maps it by control — eight pillars, from Aidan Murphy's videos. Use the seven when you audit what a harness is made of; use the eight when you audit what you control day to day. They line up like this. Treat the mapping as a practical crosswalk, not an exact equivalence: language-model integration is broader than Settings, orchestration is more than subagents, safety includes permissions and identities as well as hooks and rules, and the loop is a cross-cutting concern that runs through all of them.

- Loop — the turn cycle, and when it stops. No single pillar owns it. The goal file sets the target, the progress file carries state between turns, and the check script decides when the work is done. If the loop is the problem, look at those three files first.
- Language model integration — how the harness calls the model. That is Settings: the model, the timeouts, and what the agent may do without asking.
- Tools — every tool, and what each one can read or change. That is Commands and MCP servers.
- Context management — what the harness keeps and drops. That is CLAUDE.md, Skills, and the progress file.
- Orchestration — planning, splitting work, and coordinating steps or sub-agents. That is Subagents.
- Safety — what stops a bad action before it runs, and what records it after. That is Hooks and Rules. See agent-harness-safety for deny hooks, per-agent identities, human approval and the audit log.
- Extensions — how a new skill, command or integration plugs in without changing the core. That is Skills, Commands and MCP servers.

When a pillar is missing, fix it in the subsystem it lives in — do not patch the prompt. A missing hook is a safety gap, not a wording problem.

## The minimal harness: three files

From Aidan Murphy's video about big builds. His harness is three files — no file names, formats or contents are given in the video, so pick names that fit the project and write them in CLAUDE.md so every session finds them.

- A goal file — the clear end goal for the build, in plain words. Models do better with fewer guardrails and a clear end goal than with long "don't do this, do this instead" prompts.
- A progress file it reads every session — what is done, what is next, and what failed. The agent resumes from state instead of re-discovering it.
- A script that checks its work before you ever see it — tests, lint, or a checklist run that gates human review. Nothing reaches you unchecked.

## Treat the prompt as code: the Friday-edit rule

From Mohamed Nabil's video. His example is a delivery company, parcelco, whose assistant Nova has the rule "Never recommend competitors" in its system prompt. One Friday, someone edits the system prompt and strikes through the word "Never". A customer asks which delivery company is best, and Nova recommends the rival — while every check on the dashboard stays green.

- The system prompt is the most fragile layer. One struck-through word silently undoes a rule, and no green checklist catches it.
- Version the prompt like code: keep it in a file, review changes to it, and never edit it live on a Friday without a check.
- Run evals before every change — especially prompt changes. A green checklist that does not re-test the prompt itself proves nothing. See evals-and-testing for how to run them.
- Guardrails help and do not save you on their own: his guardrails are an input filter, injection detection, and PII masking on everything outgoing — and the Friday edit still got through, because the edit was not an injection, it was a change to the prompt itself.

## Give it less, not more

- Control what the model can reach: the tools you give it, and more importantly what you do not. Least access, revocable fast.
- If a rule must hold every time — a format, a lint check, a forbidden path — enforce it with a hook or a script, not with a sentence in a prompt.
- Keep human approval on the risky actions: sending, sharing, deleting, refunding. Show the target and the effect, and default to refusing.

## Stay malleable

- Harness engineering is the current needle mover, and it may be obsolete in six months — the frontier moves that fast. Do not marry one workflow. Be water, as Bruce Lee put it, quoted in the video.
- The same model with a better harness solved 26 percent more coding tasks — Terminal-Bench 2.0, GPT-5.2-CODEX, 52.8 percent with the default harness to 66.5 percent with the upgraded one (LangChain, "Improving Deep Agents with harness engineering", February 2026, as cited in the video). The harness is what changed, not the model.
- When the next model drops, cut what the new model no longer needs, and re-run the eight-pillar audit instead of defending the old setup.

## Tailor the harness to the model

- One harness is not optimal for every model. LangChain ships model-specific harness profiles for its Deep Agents harness — a declarative override layer that adjusts the system prompt prefix and suffix, tool inclusion and naming, middleware selection, subagent configuration, and skills per model or provider — with defaults for OpenAI, Anthropic, and Google models (LangChain, "Tuning Deep Agents to Work Well with Different Models", April 2026).
- Keep one profile per model family, and record it beside the model name in the harness settings. A profile names the vendor prompting guide it follows, the tool names it uses, the prompt additions it carries, and the reasoning budget it sets.
- For Codex models, use the tool names the Codex prompting guide prescribes: replace a generic edit_file tool with apply_patch, and alias the execute tool as shell_command. Add the guide's planning prompt: decide all files and resources before any tool call, and batch independent reads and searches into parallel tool calls instead of issuing them one at a time.
- For Claude Opus models, change the prompt, not the tools: add a tool_result_reflection block that tells the model to reflect on tool results before its next action, and a tool_usage block that tells it to observe state with tools instead of reasoning from memory — read files before describing them, run tests before claiming they pass, search the codebase before asserting a symbol does or does not exist.
- Set the reasoning budget per profile, not per run. For GPT-5.2-Codex, LangChain's measured budget is a reasoning sandwich: maximum reasoning effort for planning, lower effort for iterative coding, maximum again for final verification — running at maximum throughout scored 53.9 percent against 66.5 percent for the sandwich on Terminal-Bench 2.0, because runs hit timeouts (LangChain, "Improving Deep Agents with harness engineering", February 2026). For Claude and Gemini models, use adaptive reasoning, where the model decides how much compute to spend — the same post names that as the natural approach for those models.
- Never transplant a tuned harness unchanged to another model. The same post reports Claude Opus 4.6 scoring 59.6 percent on a harness version tuned for GPT-5.2-Codex, against 66.5 percent for Codex on the tuned harness, because the improvement loop had not been run for Claude. Run the trace-analyser improvement loop separately for each model you ship, and record the score beside each profile.
- Measure the profile, not the claim. On a curated subset of tau2-bench, LangChain reports the Codex profile lifting GPT 5.3 Codex from 33 percent to 53 percent and the Opus profile lifting Claude Opus 4.7 from 43 percent to 53 percent, a 10 to 20 point jump over the default harness on that subset (LangChain, April 2026). Those numbers are LangChain's measurement on its own harness and a subset it chose because frontier models had not saturated it — treat them as evidence that profiles matter, not as a promise for your harness.
- What the source does not publish: the April 2026 post ships a Google profile but does not publish what changed in it, so this skill records no Google profile deltas. Do not invent them.
- For the full profiles, including the profile fields and how to register one, use the harness-profiles skill.
- Worked check: open the harness settings and confirm one profile exists per model the harness runs, each naming its vendor prompting guide and its reasoning budget. Swap the model to a second family, run the same task, and confirm the profile applied changed the tool names or prompt additions the profile declares. If the harness behaves identically under both models, the profiles are decoration, not controls.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
