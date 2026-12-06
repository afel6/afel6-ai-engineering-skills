# Claude Agent SDK

- What it is: Claude Code packaged as a library. Python package `claude-agent-sdk`, TypeScript package `@anthropic-ai/claude-agent-sdk`. You call `query(prompt, options)` and it drives the Claude Code harness: built-in tools (Read, Write, Edit, Bash, Glob, Grep, WebSearch, WebFetch), MCP servers, subagents, hooks, permissions, sessions and context management. MCP tool definitions are deferred and searched on demand, controlled by the `ENABLE_TOOL_SEARCH` variable.
- Harness only: you host and deploy it.
- Use it for a batteries-included coding or filesystem agent on your own infrastructure that runs Claude.
- Failure mode: the built-in Bash and Write tools act on the machine it runs on. Set permissions and hooks before giving it real data (agent-harness-safety).
- It is not the same thing as the Claude API Tool Runner.
- Docs: code.claude.com/docs/en/agent-sdk.
