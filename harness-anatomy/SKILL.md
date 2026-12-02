# Harness Anatomy

Use this skill whenever the user builds, reviews, or audits a coding agent harness, or chooses between existing harnesses. It gives a checklist for what a harness is made of, what production harnesses actually contain, and how to start small instead of importing a framework. It covers the seven subsystems, the findings of a source-code study of production harnesses, how those harnesses converge, and the minimum scaffold to start from.

The source for this skill is a paper called "Harness Engineering: Anatomy, Architecture, and Evolution of Coding Agents", arXiv:2609.00006v1, July 2026, by Paul Barbaste, Tristan Darrigol, Germain Vu and Tom Wiltberger of Inclusive Brains and Wavestone AI Lab. The paper defines an agent as a model plus a harness, the runtime that couples a language model to the world through a loop, tools, context management, safety controls, orchestration and extension surfaces. The paper studies eleven production coding harnesses and describes how they are built, without benchmarking or ranking them.

## Name the systems the paper studies

- Treat the eleven systems as the sample the paper describes, not as a ranking. The paper studies Claude Code, Codex CLI, Gemini CLI, Mistral Vibe, OpenHands, Aider, Mini-SWE-Agent, Hermes, Pi, OpenCode and OpenClaw.
- Treat Omnigent from Databricks as the contrast in the paper, a meta-harness that orchestrates other harnesses rather than a coding harness itself.
- Check any claim about a harness against the code the paper cites, and do not turn a description into a verdict about which system is best.

## Audit with the seven subsystems

- Map the loop first, and ask how the harness runs its turn cycle and when it stops.
- Map the language model integration next, and ask how the harness calls the model and handles its replies.
- Map the tools, and list every tool the harness exposes with what each one can read or change.
- Map context management, and ask how the harness builds the context, what it keeps, and what it drops.
- Map orchestration, and ask how the harness plans, splits work, and coordinates steps or sub-agents.
- Map safety, and ask what stops a bad action before it runs and what records it after.
- Map extensions, and ask how a new skill, command, or integration plugs in without changing the core.
- Score each subsystem as minimal or maximal, and record which parts are hand-rolled and which parts come from a library.
- Use the seven subsystems as the checklist for any harness audit, and write the findings under the same seven headings.

## Learn from what the paper found

- Expect hand-rolled loops, not frameworks. The paper reports that across roughly four million lines of Python, TypeScript and Rust, no agent runtime imports a general-purpose agentic framework such as LangChain, LangGraph or AutoGen.
- Note that even first-party frameworks go unused. The paper reports that Gemini CLI uses neither of Google's own frameworks.
- Expect deterministic retrieval, not vector search for code. The paper reports that no system retrieves code with vector embeddings, and that the field runs on hand-rolled async loops and deterministic retrieval with ripgrep, tree-sitter and glob.
- Compare extension standards by counting systems. The paper reports that SKILL.md skills lead MCP in context files, in 9 of 11 systems against 8 of 11, with ACP in 6 systems.
- Check harness hosting when one harness runs another. The paper reports that harness hosting appeared in six systems, with OpenHands running Claude Code, Codex or Gemini CLI as interchangeable backends.
- Treat every figure in this section as the paper's report on the code it studied, not as a measurement of any system the user builds.

## Watch how harnesses converge

- Re-pin the same harnesses one quarter later and diff the source, because the paper reports that its controlled longitudinal sample does exactly that.
- Watch for imitation in the diff. The paper reports that Codex CLI adopts Claude Code's hook vocabulary verbatim and ships a session importer, while OpenHands reads Claude Code's plugin format.
- Watch behavioural policy move from prompt prose into configuration, because the paper reports that migration across the quarter.
- Treat convergence as evidence that the field copies what works, and check whether the copied piece fits the user's harness before adopting it.

## Start from a small scaffold

- Start from a small scaffold that implements the core, namely the loop, tools, context and safety, instead of importing a framework.
- Add orchestration, model integration extras and extensions only when a real need forces them.
- Follow the paper's closing thread, which describes harnesses completing a turn from tool to platform in the first half of 2026, with importable SDKs, marketplaces, switching-cost tooling, enterprise governance, agents addressable as models behind an OpenAI-compatible API, and a meta-harness orchestrating eleven vendor harnesses behind one API.
- Use the paper's design recommendations as the checklist for the scaffold. The paper closes with 18 design recommendations pinned to the observed code and a 90-line minimum-viable-harness scaffold that implements ten of them.
- Build the scaffold first, run it on a real task, and grow it only from failures the scaffold cannot yet handle.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.
