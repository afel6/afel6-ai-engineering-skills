# Harness Profiles

Caveat: the numbers here are LangChain's measurements on its own harness, on GPT-5.2/5.3-Codex and Claude Opus 4.6/4.7, as of February and April 2026. Newer models may behave differently. Re-measure before you rely on them.

Sources: LangChain, "Tuning Deep Agents to Work Well with Different Models" (April 2026), and LangChain, "Improving Deep Agents with harness engineering" (February 2026). Both posts are the primary sources. The numbers are theirs.

## Keep one profile per model family

- A harness profile is a declarative override layer for the parts of the harness that vary per model: system prompt prefix and suffix, tool inclusion and naming, middleware selection, subagent configuration and skills. The harness adapts when you swap the model. Your call site does not change.
- LangChain ships profiles for OpenAI, Anthropic and Google models in its Deep Agents harness. You can override them, layer your own on top, or distribute them as plugins.
- Record each profile beside the model name, wherever the harness stores per-model settings.
  - Required fields: the vendor prompting guide it follows, the tool names it uses, the prompt additions it carries, the reasoning budget it sets, and the measured score with the task count.
  - Optional overrides, when the harness supports them: middleware, subagents, skills.
  - A profile that does not name its guide is a guess. A profile with no measured score is an untested claim.
- Version profiles like code and test the differences between them on the same task set.

## Codex profile

- Follow the OpenAI Codex Prompting Guide. It prescribes tool implementations and names that move the needle on Codex models.
- Replace a generic edit_file tool with apply_patch. Alias the execute tool as shell_command. These are the two tool changes LangChain reports.
- Add the guide's planning prompt: before any tool call, decide all files and resources you need, and batch reads, searches and other independent operations into parallel tool calls.
- Set the reasoning budget as a sandwich: maximum effort for planning, lower effort for iterative coding, maximum again for final verification. On GPT-5.2-Codex, maximum effort throughout scored 53.9 percent on Terminal-Bench 2.0, against 66.5 percent for the sandwich, because runs at maximum throughout hit timeouts.
- Do not copy the sandwich to another family without measuring it there.

## Opus profile

- For Opus, the changes LangChain reports are all prompting, focused on tool usage and planning. No tool renames.
- Add a tool_result_reflection block: after receiving tool results, carefully reflect on their quality and determine optimal next steps before proceeding. Use thinking to plan and iterate on this new information, then take the best next action.
- Add a tool_usage block: when a task depends on the state of files, tests or system output, use tools to observe that state directly rather than reasoning from memory. Read files before describing them. Run tests before claiming they pass. Search the codebase before asserting a symbol does or does not exist. Active investigation with tools is the default mode of working.
- For thinking and effort settings on current Claude models, use the claude-api skill (its thinking and effort reference and its model migration guide). When a model version changes, read the vendor's migration guide.

## Never transplant a tuned harness

- A single harness cannot be optimal for every model. LangChain's February 2026 post reports Claude Opus 4.6 scoring 59.6 percent on a harness version tuned for GPT-5.2-Codex, against 66.5 percent for Codex on the tuned harness, because the improvement loop had not been run for Claude.
- The same post's takeaway: models need different prompting. Many principles generalize, such as good context preparation and a focus on verification. A few rounds of harness iteration for your task still help.
- Run the trace-analyser improvement loop separately for each model you ship. Record the score beside each profile.
- The same Terminal-Bench gain, stated both ways: 52.8 to 66.5 percent, +13.7 points, about 26 percent relative.
- The April 2026 post ships a Google profile but does not publish what changed in it. This skill records no Google deltas. Do not invent them, and do not copy the Codex tool names into a Google profile.

## Measure the profile, not the claim

- On a curated subset of tau2-bench (multi-turn tool use and instruction following), LangChain reports the Codex profile lifting GPT 5.3 Codex from 33 to 53 percent and the Opus profile lifting Claude Opus 4.7 from 43 to 53 percent, a 10 to 20 point jump over the default harness on that subset (April 2026).
- That is LangChain's measurement on its own harness and on a subset it chose because frontier models had not saturated it. It is evidence that profiles matter, not a promise for your harness.
- Measure your own profiles on your own task set. Use the same tasks for every profile and keep the scored count beside each verdict.

## Worked check

Open the harness settings and confirm one profile exists per model family the harness runs. Each names its vendor prompting guide, tool names, prompt additions, reasoning budget and measured score. Swap the model to a second family and run the same task. Confirm the applied profile changed the tool names or prompt additions it declares. If the harness behaves identically under both models, the profiles are decoration, not controls.

There is no script for this. A script cannot read a vendor guide or judge whether a profile follows it. Read the guide, read the profile, run the same task under both models and compare.
