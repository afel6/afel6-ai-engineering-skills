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
- Score each subsystem as minimal, adequate, or maximal, and record which parts are hand-rolled and which parts come from a library.
- Allow a justified "inapplicable" for a capability the harness deliberately does not have, such as provider fallback in a harness built for one provider on purpose. The audit must not punish a harness for lacking a capability it was never meant to have — but "inapplicable" needs a written justification saying why the capability does not apply, and it is not a free pass: the justification must name the deliberate design decision behind it. Safety can never be marked inapplicable: a harness with no stop and no record fails safety, however small it is.
- Use the seven subsystems as the checklist for any harness audit, and write the findings under the same seven headings.

## Score with anchors, not by feel

- Score every subsystem against the same three anchors, so two reviewers scoring the same harness arrive at the same score. Minimal means the subsystem exists and works at all. Adequate means it handles the failure you would actually meet. Maximal means it handles that failure and proves it did.
- For the loop, minimal means it runs a turn cycle and stops on a turn cap or a done signal. Adequate means it also stops on a cost cap and on a stall rule for turns that make no progress. Maximal means it also restarts a failed turn from a checkpoint instead of from scratch.
- For language model integration, minimal means it calls one model and handles a reply. Adequate means it retries transient errors and falls back to a second model. Maximal means it also streams, caps tokens per turn, and records the model version with each turn.
- For tools, minimal means every tool is listed with what it can read or change. Adequate means every tool also declares its failure modes and is tested against them. Maximal means tools also support a dry run and report what they would change before changing it.
- For context management, minimal means the harness builds context from a stated set of sources and drops something when it gets too long. Adequate means the task and the standing instructions are pinned and never dropped, and dropped material is logged. Maximal means compaction keeps a summary of what was dropped and the summary is itself checked.
- For orchestration, minimal means work is split into steps or sub-agents with a named owner for each step. Adequate means a plan is written before work starts and checked after each step. Maximal means the plan is re-written when a step fails and the failure is handed to a human with the plan attached.
- For safety, minimal means something stops a bad action before it runs and something records it after. Adequate means the stop is enforced outside the model, in a hook or a permission check rather than a prompt rule, and the record is append-only. Maximal means enforcement is tested with an observed denial and each approval names the exact actor, target and action.
- For extensions, minimal means a new skill, command or integration can be added without editing the core. Adequate means added pieces are loaded on demand and can be removed without breaking the harness. Maximal means added pieces are versioned and the harness reports which versions it loaded.
- Score from what you observed, not from what the configuration claims. A hook that exists but never fired is not adequate safety. A sub-agent that exists but was never called is not orchestration.

## Worked example: one completed audit

- The harness below is fictional and invented for this example, so the scores illustrate the method rather than review a real system. It is a two-tool research agent called Fieldnotes: a 40-line loop in loop.py, one model in model.py, two tools in tools.py, a CLAUDE.md with three skills, one sub-agent, and one deny hook.
- Loop, minimal. The anchor it satisfies is minimal: the loop runs a turn cycle, stops on a done signal, and stops on a 10-turn cap, but has no cost cap and no stall rule. The evidence is loop.py, where the cap is a constant and the done signal is a string the model returns. The observed behaviour is a run that stopped at 10 turns with the task half done and reported "turn cap reached". It is not adequate, because adequate requires a cost cap and a stall rule for turns that make no progress — add both to raise it to adequate.
- Language model integration, minimal. The anchor it satisfies is minimal: one model, one provider, no retry, no fallback. The evidence is model.py, which makes a single call and has no retry code. The observed behaviour is a rate-limit error that ended a run in the middle of a task, and nothing resumed it.
- Tools, adequate. The anchor it satisfies is adequate: both tools list what they can read or change, and both declare failure modes that are tested. The tools are search, which is read-only web search, and write_note, which writes a Markdown file under notes/. The evidence is the docstrings in tools.py and a test file that covers a search timeout and a write to a missing directory. The observed behaviour is a search that timed out once and was recorded in the run log while the harness moved on. It is not maximal, because neither tool has a dry run.
- Context management, minimal. The anchor it satisfies is minimal: context is built from CLAUDE.md, the three skills and the full transcript, and is truncated at 100,000 tokens by dropping the oldest turns, with nothing logged about what was dropped. The evidence is context.py. The observed behaviour is a long run in which the original task instruction was dropped and the agent started summarising the wrong topic.
- Orchestration, minimal. The anchor it satisfies is minimal: one sub-agent with a named job and no plan. The sub-agent is summariser, defined in agents/summariser.md and called once at the end of a run. The evidence is that file and the single call site in loop.py. The observed behaviour is that summariser ran once and condensed the notes, and no step ever split work.
- Safety, adequate. The anchor it satisfies is adequate: the stop is enforced outside the model, and the record is append-only. The evidence is hooks/deny.sh, which blocks write_note outside notes/ and blocks rm, and runs/log.jsonl, which is append-only. The observed behaviour is a test run that tried write_note to /tmp/notes-evil and was denied by the hook before the tool ran, with the denial in the log. It is not maximal, because there is no per-agent identity and no approval step.
- Extensions, adequate. The anchor it satisfies is adequate: skills live as SKILL.md files under skills/ and load on demand, and removing one did not break the loop. The evidence is the skills/ directory and a load test. The observed behaviour is that adding a fourth skill took one file and no change to the core. It has no commands and no MCP, which is fine for a harness this size.
- Verdict: usable for one person doing research, not for shared or unattended use. Tools, safety and extensions are adequate; the loop, model integration, context management and orchestration are minimal. The one fix the audit produced was to pin the task instruction and CLAUDE.md at the head of context on every turn so they are never dropped, because the observed failure was the dropped task instruction and it cost a run. A repeat of the same long task after the fix kept the instruction and finished on topic.
- How a justified "inapplicable" affects the grade: Fieldnotes uses one provider on purpose, so its provider-fallback capability is marked inapplicable with the written justification "single provider chosen deliberately — the harness runs against one model on purpose, and a fallback would add a second provider's failure modes for no user". The model-integration subsystem is then graded on its remaining capabilities only — a single call, a retry, and resuming after a rate limit — so the inapplicable capability is excluded from that subsystem's denominator, not scored as a failure. The subsystem still scores minimal here, because the retry is missing; the missing fallback does not count against it. If the retry were added, the subsystem would score adequate despite having no fallback. The exemption stays in the audit record with its justification, so a later reviewer can see the capability was considered and deliberately excluded, not overlooked.

## Learn from what the paper found

- Expect hand-rolled loops, not frameworks. The paper reports that across roughly four million lines of Python, TypeScript and Rust, no agent runtime imports a general-purpose agentic framework such as LangChain, LangGraph or AutoGen.
- Note that even first-party frameworks go unused. The paper reports that Gemini CLI uses neither of Google's own frameworks.
- Expect deterministic retrieval, not vector search for code. The paper reports that no system retrieves code with vector embeddings, and that the field runs on hand-rolled async loops and deterministic retrieval with ripgrep, tree-sitter and glob.
- Compare extension standards by counting systems. The paper reports that SKILL.md skills lead MCP in context files, in 9 of 11 systems against 8 of 11, with ACP in 6 systems.
- Read that 9 of 11 count as a count of the eleven production coding harnesses the paper studies, not of application repos in general, so do not quote it as a share of all repos.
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
- Copy the scaffold from examples/harness-anatomy/minimum_viable_harness.py in the skills repo, reproduced verbatim from Listing 3 of the paper (section 16.10) with attribution in the file header. It is a linear loop with a provider abstraction, four tools (bash, read_file, write_file, search_replace), hierarchical Markdown context auto-discovery from AGENTS.md files, and threshold compaction, with a turn cap and a cost cap. The paper's own words on it: "A minimum viable harness, ~90 LoC Python. Illustrative scaffold, not production code."
- Do not run the scaffold against a real codebase as copied: it has no sandbox, no permission check, and no approval step — the paper deliberately omits sandbox, multi-agent, and MCP/Skills, because its corpus shows divergence on those — and its tool functions run shell commands and write files directly. Add safety first, following the audit in this skill, then run it on a real task and grow it only from failures the scaffold cannot yet handle.
- Worked check: compile the copied file with python -m py_compile, then confirm it contains the four tools, the AGENTS.md discovery, the turn cap and the cost cap by reading the file — the cap constants are max_turns at 50 and max_cost at 5.00 in the Agent dataclass. If any of those four pieces is missing from your copy, the copy is not the paper's scaffold.
- This skill ships with no script. There is no genuine automated check for a harness audit: a script cannot decide whether a subsystem is minimal, adequate, or maximal, and a script that pretended to score an audit would be dishonest. The checks in this skill are human checks: read the harness code, run it, and score what you observed.
- Build the scaffold first, run it on a real task, and grow it only from failures the scaffold cannot yet handle.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
