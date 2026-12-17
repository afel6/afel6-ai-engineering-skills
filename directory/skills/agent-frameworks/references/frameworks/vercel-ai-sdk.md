# Vercel AI SDK

- What it is: a TypeScript library (the `ai` package plus provider packages) for model calls, streaming UI and tool calling across providers. Agents use `ToolLoopAgent`, which loops between the model and tools and stops after 20 steps by default (`stopWhen: isStepCount(20)`). Set `stopWhen` explicitly.
- API names differ between major versions (v4, v5, v6). Check ai-sdk.dev/docs/agents for your version.
- Use it for a TypeScript or Next.js app that needs streaming UI plus tool calling, or to switch providers without rewriting calls.
- Failure mode: the 20-step default is a guard against runaway loops and their API cost. A long task can reach it before the work is done. Set `stopWhen` to fit the task, and check which condition ended the run before you trust the result.
