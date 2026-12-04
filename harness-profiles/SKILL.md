# Harness Profiles

Use this skill whenever the same harness runs under more than one model family, or whenever a harness tuned for one model is about to be used with another. It keeps one profile per model family: the tool names, prompt additions, middleware, subagent settings, and reasoning budget each model is trained for. The short version of this rule lives in agent-control; this skill holds the full profiles. Read agent-control for the eight-pillar audit and the stay-malleable rule, and read this skill when you choose or change a profile.

The source for the profiles is LangChain, "Tuning Deep Agents to Work Well with Different Models", April 2026, with the reasoning budgets from LangChain, "Improving Deep Agents with harness engineering", February 2026. Both posts are the primary sources; the numbers below are their measurements, not this skill's.

## Keep one profile per model family

- A harness profile is a declarative override layer for the parts of the harness that vary per model: system prompt prefix and suffix, tool inclusion and naming, middleware selection, subagent configuration, and skills. You register a profile for a model or provider, or load one from YAML, and the harness adapts when you swap the model. Your call site does not change.
- LangChain ships profiles for OpenAI, Anthropic, and Google models out of the box in its Deep Agents harness, and you can override them, layer your own on top, or distribute profiles as plugins.
- Record each profile beside the model name in the harness settings, with four fields: the vendor prompting guide it follows, the tool names it uses, the prompt additions it carries, and the reasoning budget it sets. A profile that does not name its guide is a guess.
- Version the profiles like code, and test the differences between them on the same task set. LangChain's takeaway is that exposing an interface for customizing the harness per model is a helpful primitive for managing profiles per agent, versioning them, and easily testing differences in configurations.

## Use the Codex profile for Codex models

- Follow the OpenAI Codex Prompting Guide as the source for what changes. The guide prescribes specific tool implementations and names that move the needle on Codex models.
- Replace a generic edit_file tool with apply_patch, and alias the execute tool as shell_command. Those are the two tool changes LangChain reports for the Codex profile.
- Add the guide's planning prompt about tool calling and planning: before any tool call, decide all files and resources you will need, and batch reads, searches, and other independent operations into parallel tool calls instead of issuing them one at a time.
- Set the reasoning budget as a sandwich: maximum reasoning effort for planning, lower effort for iterative coding, maximum again for final verification. LangChain's measurement on GPT-5.2-Codex is that running at maximum effort throughout scored 53.9 percent on Terminal-Bench 2.0, against 66.5 percent for the sandwich, because runs at maximum throughout hit timeouts. The sandwich is the Codex profile's budget; do not copy it to another family without measuring it there.

## Use the Opus profile for Claude Opus models

- Follow Anthropic's Claude prompting guidance as the source for what changes. For Opus the changes LangChain reports are all prompting, focused on tool usage and planning — no tool renames.
- Add a tool_result_reflection block: after receiving tool results, carefully reflect on their quality and determine optimal next steps before proceeding, and use thinking to plan and iterate based on this new information, then take the best next action.
- Add a tool_usage block: when a task depends on the state of files, tests, or system output, use tools to observe that state directly rather than reasoning from memory about what it probably contains. Read files before describing them. Run tests before claiming they pass. Search the codebase before asserting a symbol does or does not exist. Active investigation with tools is the default mode of working, not a fallback.
- Use adaptive reasoning for Claude models, where the model decides how much compute to spend on reasoning. LangChain names adaptive reasoning, as seen with Claude and Gemini models, as the natural approach for those families — not the Codex sandwich.

## Never transplant a tuned harness unchanged

- A single harness cannot be optimal for every model. LangChain's February 2026 post reports Claude Opus 4.6 scoring 59.6 percent on a harness version tuned for GPT-5.2-Codex, against 66.5 percent for Codex on the tuned harness, because the improvement loop had not been run for Claude. The same post's fifth takeaway is to tailor harnesses to models: the Codex and Claude prompting guides show that models require different prompting, and many principles generalize, like good context preparation and a focus on verification, but running a few rounds of harness iterations for your task helps maximize agent performance across tasks.
- Run the trace-analyser improvement loop separately for each model you ship, and record the score beside each profile. A profile with no measured score is an untested claim.
- Even within a family, check the migration guide: the April 2026 post notes the Opus 4.6 to 4.7 migration guide flags prompt-level changes worth making. A new model version can need a new profile revision.
- What the source does not publish: the April 2026 post ships a Google profile but does not publish what changed in it, so this skill records no Google profile deltas. Do not invent them, and do not copy the Codex tool names into a Google profile.

## Measure the profile, not the claim

- On a curated subset of tau2-bench, a benchmark of multi-turn tool use and instruction following, LangChain reports the Codex profile lifting GPT 5.3 Codex from 33 percent to 53 percent and the Opus profile lifting Claude Opus 4.7 from 43 percent to 53 percent, a 10 to 20 point jump over the default harness on that subset (LangChain, April 2026).
- Treat those numbers as LangChain's measurement on its own harness and a subset it chose because frontier models had not saturated it. They are evidence that profiles matter, not a promise for your harness. Measure your own profiles on your own task set, with the same tasks for every profile, and keep the scored count beside every verdict.
- Worked check: open the profile registry or the profile YAML files and confirm one profile exists per model family the harness runs, each naming its vendor prompting guide, its tool names, its prompt additions, and its reasoning budget. Swap the model from a Codex model to an Opus model, run the same task, and confirm the applied profile changed: the tool names or the prompt additions must differ between the two runs. If the harness behaves identically under both models, the profiles are decoration, not controls.

- This skill ships with no script. There is no genuine automated check for a per-model profile: a script cannot read a vendor prompting guide or judge whether a profile follows it, and a script that pretended to do those things would be dishonest. The checks in this skill are human checks: read the guide, read the profile, run the same task under both models, and compare.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
