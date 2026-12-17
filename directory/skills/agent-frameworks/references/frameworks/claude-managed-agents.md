# Claude Managed Agents (beta)

- What it is: Anthropic runs the agent loop and hosts a per-session sandbox container (bash, file operations, code execution). An agent is a persisted, versioned config; each run is a session that streams events.
- It supports Skills, MCP servers and your own custom tools; permission policies (always_allow, always_ask, auto); vault credentials substituted at egress so secrets stay out of the sandbox; scheduled deployments; outcomes, where a separate grader iterates the agent against your rubric; multi-agent workflows; and hard per-session dollar budgets.
- Use it when you do not want to host the loop or the sandbox.
- Trade-offs:
  - It is beta.
  - It bills session runtime on top of tokens.
  - It keeps session history until deleted.
  - It is not currently eligible for Zero Data Retention or a HIPAA BAA.
  - It is in beta on the Claude API, Amazon Bedrock, Claude Platform on AWS and Claude Models on Google Cloud (Anthropic managed). It is not listed for Vertex AI (Google managed) or Microsoft Foundry. Off the Claude API, some features and session behaviour differ (https://platform.claude.com/docs/en/managed-agents/overview).
- Details and setup: consult the provider's current API documentation.
