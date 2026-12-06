# Paper Findings

Source: "Harness Engineering: Anatomy, Architecture, and Evolution of Coding Agents", arXiv:2609.00006v1, 2026, by Paul Barbaste, Tristan Darrigol, Germain Vu and Tom Wiltberger of Inclusive Brains and Wavestone AI Lab. The paper defines an agent as a model plus a harness: the runtime that couples a language model to the world through a loop, tools, context management, safety controls, orchestration and extension surfaces.

Every figure below is the paper's report on the code it studied. It is not a measurement of any harness you build.

## The systems it studies

- The paper studies eleven production coding harnesses: Claude Code, Codex CLI, Gemini CLI, Mistral Vibe, OpenHands, Aider, Mini-SWE-Agent, Hermes, Pi, OpenCode and OpenClaw.
- It describes how they are built. It does not benchmark or rank them. Do not turn a description into a verdict on which system is best.
- Omnigent from Databricks is the contrast: a meta-harness that orchestrates other harnesses, not a coding harness itself.
- Check any claim about a harness against the code the paper cites.

## What it found

- Hand-rolled loops, not frameworks. Across roughly four million lines of Python, TypeScript and Rust, no agent runtime imports a general-purpose agentic framework such as LangChain, LangGraph or AutoGen.
- Even first-party frameworks go unused. Gemini CLI uses neither of Google's own frameworks.
- Deterministic retrieval. No system retrieves code with vector embeddings. The field runs on hand-rolled async loops and deterministic retrieval with ripgrep, tree-sitter and glob.
- Extension standards, counted by systems. SKILL.md skills lead MCP in context files, in 9 of 11 systems against 8 of 11, with ACP in 6. Read 9 of 11 as a count of the eleven harnesses studied, not a share of all repos.
- Harness hosting appeared in six systems. OpenHands runs Claude Code, Codex or Gemini CLI as interchangeable backends.

## How harnesses converge

- The paper re-pins the same harnesses one quarter later and diffs the source in a controlled longitudinal sample. Do the same on your own watch list.
- Codex CLI adopts Claude Code's hook vocabulary verbatim and ships a session importer. OpenHands reads Claude Code's plugin format.
- Behavioural policy moves from prompt prose into configuration across the quarter.
- Convergence suggests the field copies what works. Check that a copied piece fits your harness before you adopt it.

## Closing thread and the scaffold

- The paper describes harnesses completing a turn from tool to platform in the first half of 2026: importable SDKs, marketplaces, switching-cost tooling, enterprise governance, agents addressable as models behind an OpenAI-compatible API, and a meta-harness orchestrating eleven vendor harnesses behind one API.
- It closes with 18 design recommendations pinned to the observed code. Its 90-line minimum-viable-harness scaffold implements ten of them. Use the recommendations as the checklist for your scaffold.
- The scaffold (Listing 3, section 16.10) is in `${CLAUDE_SKILL_DIR}/examples/harness-anatomy/minimum_viable_harness.py`. The paper calls it "A minimum viable harness, ~90 LoC Python. Illustrative scaffold, not production code."
- The paper omits sandbox, multi-agent and MCP/Skills on purpose, because its corpus shows divergence on those.
- Build the core first (loop, tools, context, safety). Add orchestration, model-integration extras and extensions only when a real need forces them.
