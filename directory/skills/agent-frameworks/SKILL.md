---
name: agent-frameworks
description: "Use when choosing how to build an agent: LangGraph/LangChain, CrewAI, AutoGen/AG2, Microsoft Agent Framework, OpenAI Agents SDK, Google ADK, LlamaIndex, Haystack, Pydantic AI, Mastra, Vercel AI SDK, Claude Agent SDK, Claude Managed Agents, or plain code with model-native tool calling. Not for making a built agent safe (agent-harness-safety) or production-ready (agent-production)."
---

# Agent Frameworks

Choose how an agent is wired together, including whether it needs a framework at all.

## The words first

- An agent is a model plus tools plus a loop. The model decides, the tools act, the loop repeats until the work is done or a cap is hit. Everything here is a different way of owning that loop.
- A framework gives you the loop, the state and the plumbing. A harness is a ready-made loop with opinions about how the agent behaves. A runtime executes the loop, keeps its state and resumes it after a crash. LangChain's docs split them this way: LangGraph is the runtime, LangChain agents are a harness built on LangGraph, and Deep Agents is a harness too. Use the words that way.
- A workflow is a predetermined code path: steps and order are fixed before the run starts. An agent is dynamic: the model picks the next step at run time. Most real systems are both, a fixed path with an agent loop inside one step.
- A tool call the model makes is a request, not an action. The framework decides whether it runs, and agent-harness-safety decides whether it is allowed. Never let the choice of framework be the only thing between the model and a side effect.

## Decide before you read the options

Answer these in order and write the answers down before you open any framework docs. The first firm answer usually decides the pick.

- Count the tools and ask whether the set is fixed. A fixed set of three to ten tools with known inputs points at a graph, a workflow or hand-rolled routing. An open set where the model discovers tools at run time points at an agent harness.
- Ask who decides the next step, code or the model. If code must decide, because the order is a rule or an audit requirement, use a workflow, a pipeline or a graph. If the model must decide, use an agent loop.
- Ask whether one agent or a team does the work. A team earns its place only when roles genuinely differ and one agent's output must be checked by another. One agent split into a crew is slower, costlier and less predictable for no gain.
- Ask whether a run must survive a crash or pause for approval. If yes, you need checkpointing, durable state or a durable execution engine, and most harnesses do not give you that (agent-workflow-orchestration makes the steps durable and chooses the engine). If a restart from scratch is acceptable, a simple loop is enough.
- Ask where the safety logic must live, in code or in the model. Tenant isolation, money, deletions and anything sent to another person live in code, in a deny hook or a deterministic gate, never in a prompt. Follow agent-harness-safety for the gate. If the framework cannot enforce the rule in code, it is the wrong framework.
- Ask which language the team writes and where the system deploys. A Python team reaches for the Python frameworks, a TypeScript team for Mastra or the Vercel AI SDK, a .NET enterprise codebase for Microsoft Agent Framework or Semantic Kernel, a Google Cloud deployment for ADK. A framework nobody on the team reads is one nobody can debug.
- Ask what you will measure. Build the golden test set first, following evals-and-testing, and pre-register the comparison rule: the same frozen questions, the same scoring, and a significance test before you claim one beats the other.

None of these projects publishes comparable latency, cost or benchmark numbers, so measure on your own task set.

## The options

| Option | Pick it when | File |
|---|---|---|
| LangGraph | You need low-level control and durable execution for a long-running stateful agent | [langgraph.md](references/frameworks/langgraph.md) |
| LangChain agents | You want a working agent fast on a standard loop | [langchain-agents.md](references/frameworks/langchain-agents.md) |
| CrewAI | Specialised role-playing agents collaborate, with a Flow around them | [crewai.md](references/frameworks/crewai.md) |
| AutoGen / AG2 | You study the conversational pattern (AutoGen) or prototype with AG2 | [autogen-ag2.md](references/frameworks/autogen-ag2.md) |
| OpenAI Agents SDK | You want the runtime to manage turns, handoffs, guardrails and sessions, mainly on OpenAI models | [openai-agents-sdk.md](references/frameworks/openai-agents-sdk.md) |
| Google ADK | You build multi-agent systems on Google Cloud | [google-adk.md](references/frameworks/google-adk.md) |
| LlamaIndex Workflows | The steps and event routing are known in advance (RAG, extraction) | [llamaindex-workflows.md](references/frameworks/llamaindex-workflows.md) |
| Haystack | You want explicit, auditable pipelines, with an agent as one component | [haystack.md](references/frameworks/haystack.md) |
| Semantic Kernel / Microsoft Agent Framework | You embed an agent in an existing C#, Python or Java enterprise codebase | [semantic-kernel.md](references/frameworks/semantic-kernel.md) |
| Pydantic AI | A Python app needs typed outputs, provider swapping and evals | [pydantic-ai.md](references/frameworks/pydantic-ai.md) |
| Mastra | A TypeScript team wants agents, workflows and memory in one stack | [mastra.md](references/frameworks/mastra.md) |
| Vercel AI SDK | A TypeScript or Next.js app needs streaming UI plus tool calling | [vercel-ai-sdk.md](references/frameworks/vercel-ai-sdk.md) |
| Claude Agent SDK | You want a batteries-included coding or filesystem agent on your own infrastructure | [claude-agent-sdk.md](references/frameworks/claude-agent-sdk.md) |
| Claude Managed Agents | You do not want to host the loop or the sandbox | [claude-managed-agents.md](references/frameworks/claude-managed-agents.md) |
| Plain code routing | One loop, a handful of tools, short runs, restart is fine | [plain-code-routing.md](references/frameworks/plain-code-routing.md) |
| Model-native tool calling | Routing needs model judgement over live data and the tool set is small | [model-native-tool-calling.md](references/frameworks/model-native-tool-calling.md) |

Once you choose one, that option's own documentation wins. For building directly on Claude, use the provider's current API documentation.

Read references/worked-example.md when you want one project's framework choice worked through.

## This skill ships with no script

A script cannot read your requirements or judge whether routing must be deterministic. The checks are human checks: read the docs, run the golden set, trigger the failure modes. The output of the questions above is a written decision with reasons, not a score.

## Check before you ship

- Confirm the choice is written down with the question that decided it and the answer, so a reviewer can challenge the reasoning instead of the framework.
- Confirm the docs for the chosen option were read and the version pinned in the repo, with the date read.
- Confirm the step cap and the token budget are set in code, not in a prompt, with the numbers written in the repo.
- Confirm the golden test set has at least 10 scored questions before any comparison is claimed. Score the same frozen set for every candidate and run the significance test from evals-and-testing before claiming a win.
- Confirm a crash and restart test was run: kill the process mid-run and record what survives, or record that nothing needs to survive.
- Confirm a wrong-tool test was run: force a bad tool call and record whether it was refused, retried once or handed off, and where that appears in the logs.
- Confirm the two most likely failure modes of the chosen option were each triggered on purpose, and the symptom is recorded beside its name in the repo. Take them from the option's file; where it lists fewer than two (Vercel AI SDK, Claude Agent SDK, Claude Managed Agents), take the rest from that option's own docs and write down which page.
- Confirm tenant and safety logic is enforced in code, not by the prompt, and the attack tests pass where the agent serves more than one tenant.
- Confirm the limits are stated in the release notes: what the agent cannot do, what it will not do without approval, and what happens when it fails.
