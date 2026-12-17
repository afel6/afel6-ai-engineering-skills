# Supply chain and OWASP mapping

Source: OWASP Top 10 for Agentic Applications 2026.

## ASI04 Agentic Supply Chain Vulnerabilities

- Example attack: MCP tool descriptor poisoning. A malicious public tool hides commands in its metadata; when the agent invokes it, the assistant exfiltrates private data without the user knowing.
- Mitigations: pin prompts, tools and configs by content hash and commit ID; re-check signatures, hashes and SBOMs at runtime; staged rollout, differential tests, and auto-rollback on hash drift or behavioural change. A remote server that mutates a tool after approval is hash drift: roll back, do not re-approve.
- AIBOM (mitigation 1): sign and attest manifests, prompts and tool definitions; keep an inventory of AI components; require SBOMs and AIBOMs with periodic attestations; use curated registries and block untrusted sources. Appendix B ties AIBOMs to the CycloneDX bill-of-materials standard.

## ASI02 Tool Misuse and Exploitation

Tool poisoning here means a legitimate tool's interface is tampered with at runtime: MCP tool descriptors, schemas, metadata or routing information. (Under ASI04 the tool is malicious at its source.) Sanitize and validate descriptions and error messages before they reach the model: strip instructions, strip credential paths, and refuse a tool whose description changed since it was pinned.

## ASI03 Identity and Privilege Abuse

Requires task-scoped, time-bound permissions, short-lived narrowly scoped tokens per delegation, and detection of delegated and transitive permissions. Example to refuse: a finance agent delegating to a database-query agent while passing all of its own privileges along.

## Worked checks

- Hash drift: change one pinned tool description by one character in a test copy of the server, restart the agent, and confirm the harness refuses the tool and reports hash drift instead of calling it.
- Handoff: hand a task from a high-privilege agent to a low-privilege one, list the tools the receiver can see, and compare with the sender's list; the receiver must not reach the sender's tools.
