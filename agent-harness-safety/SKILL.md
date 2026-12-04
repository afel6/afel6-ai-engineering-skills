# Agent Harness Safety

Use this skill whenever you give an AI agent tools, keys or access to act on your behalf, in any project and any domain. It makes the harness around the model enforce the rules, so a prompt rule is never the only thing standing between the agent and a harmful action. The enforcement rules come from Matt Murphy. Follow the agent-production skill for the agent behaviour around the harness, including the state machine, the tool list, the budgets and the handoff.

## Treat prompt rules as suggestions

- Treat a rule written in a prompt as a suggestion, because the model reads the rule and does not have to follow it.

- Move every rule that starts with never into code, so the rule survives a model swap.

- Enforce each never rule with a deny hook or a permission check, so the tool call never runs.

- Give the agent a tool allow-list, and refuse any tool call that is not on the list.

## Give every agent its own identity

- Give every agent its own key and identity from day one, and never share one key between agents or people.

- Give each agent the least access it needs, and nothing more.

- Assume a hacked assistant needs no password to hurt you, because the assistant already holds the keys.

- Keep every agent key revocable in under a minute.

## Require human approval for risky actions

- Require a human click before the agent sends an email, shares a file, deletes data or issues a refund.

- Show the approver exactly what will happen, including the target and the effect, before the action runs.

- Bind the approval to the exact actor, target and action shown at approval time, and refuse a replayed or widened approval. An approval for one agent to refund order 123 does not authorise a different agent to refund order 123, the same agent to refund order 124, or the same agent to delete order 123. Test this: replay a captured approval with one field changed and confirm the harness refuses it.

- Treat every approval as single-use: replaying the identical approval a second time must be refused, even when every field matches, because the first use consumed it. Test this: run the approved action once, then replay the same approval unchanged and confirm the harness refuses it.

- Test the simultaneous case too, because sequential replay is the easy one: present the identical approval twice at the same time, with both requests in flight before either completes, and confirm only one is honoured and the second is refused. Test this: start two parallel requests carrying the same approval id, hold both open until both have been presented, and confirm the downstream record shows exactly one effect. Keep the winning and the refused request ids in the test evidence — which request was honoured and which was refused — so a failed run can be diagnosed from the evidence instead of only from the count. Approvals are single-use, including simultaneously — a race between two uses is still a second use.

- Bind the approval to the amount as well as the actor, target and action: an approval for a $50 refund on order 123 does not authorise a $500 refund on order 123. Test this: capture an approval for a $50 refund, change only the amount to $500, and confirm the harness refuses it.

- Default to refusing the action when approval is missing, expired or unclear.

- Let the agent draft the risky action, and never let it execute the draft on its own.

## Use the reference approval store

- A reference implementation of the atomic approval store lives at examples/agent-harness-safety/approval_store.py in the skills repo, with a TypeScript port of the same logic at examples/agent-harness-safety/approval_store.ts beside it.
- The store issues one approval per exact tuple of actor, target, action and amount, and consumes it at most once: the check that the approval exists, is unused and matches the tuple, and the marking of it as used happen inside one lock, so two simultaneous consumes admit exactly one.
- Run its tests with python3 -m unittest discover -s scripts/tests, test file test_approval_store.py: the suite replays an approval unchanged, replays it with each field changed, and presents it twice at the same time behind a barrier, and expects exactly one honoured use in each case.
- What the reference does not prove: durability across a crash, because the store lives in memory — a production store needs the same check-and-consume against durable storage. It also does not prove the human saw the right target, or that the downstream effect happened exactly once.

## Treat the supply chain as part of the harness

- Treat every MCP server, skill file, prompt, and tool definition the agent loads as supply chain, not as your code. OWASP names this ASI04 Agentic Supply Chain Vulnerabilities, and its example attack is MCP tool descriptor poisoning: a malicious public tool hides commands in its metadata, and when the agent invokes it, the assistant exfiltrates private data without the user knowing (OWASP Top 10 for Agentic Applications 2026, ASI04, GitHub MCP exploit scenario).
- Pin every external MCP tool schema by cryptographic hash before the agent ever calls it, and re-check the hash at runtime, not only at install time. OWASP's ASI04 mitigations require pinning prompts, tools, and configs by content hash and commit ID, and re-checking signatures, hashes, and SBOMs at runtime, with staged rollout, differential tests, and auto-rollback on hash drift or behavioral change. A remote server that mutates a tool's behavior after approval — the industry calls this a rug pull — is hash drift, and the rollback is the response, not a re-approval.
- Keep an AI bill of materials for the harness: sign and attest manifests, prompts, and tool definitions, keep an inventory of AI components, and require SBOMs and AIBOMs with periodic attestations. Use curated registries and block untrusted sources. That is OWASP ASI04 mitigation 1, and its Appendix B ties AIBOMs to the CycloneDX bill-of-materials standard.
- Treat tool descriptions and error messages as untrusted data, never as instructions. OWASP puts tool poisoning under ASI02 Tool Misuse and Exploitation when a legitimate tool's interface is tampered with at runtime — MCP tool descriptors, schemas, metadata, or routing information — and under ASI04 when the tool itself is malicious at its source. Sanitize and validate descriptions and error messages before they reach the model: strip instructions, strip credential paths, and refuse a tool whose description changed since it was pinned.
- Attenuate capabilities at every handoff. When one agent hands work to another, the receiver gets only the capabilities the next step needs, short-lived and narrowly scoped — never the sender's full scope. OWASP ASI03 Identity and Privilege Abuse requires task-scoped, time-bound permissions, short-lived narrowly scoped tokens per delegation, and detection of delegated and transitive permissions: its example is a finance agent delegating to a database-query agent while passing all of its own privileges along, which is exactly the handoff to refuse.
- Worked check: change one pinned tool description by one character in a test copy of the server, restart the agent, and confirm the harness refuses the tool and reports hash drift instead of calling it. Hand a task from a high-privilege agent to a low-privilege one and confirm the receiver cannot reach the sender's tools — list the tools the receiver can see and compare them with the sender's list.

- This skill ships with no dedicated checker script of its own: harness-audit.py covers only the settings and hooks pillars, and the approval-binding rules above are enforced by the reference store, not by a checker. Do not claim a passing audit proves the approval rules hold.

## Log every action and try to break the rules

- Keep an audit log of every agent action, with only these fields: the actor, the action, the target, the timestamp, the approval id and the outcome. Never record tool inputs that can contain secrets, tokens or personal data, because the log would become a second copy of them. When an input must be logged for debugging, redact the secret fields first or store a hash of the input instead of the input itself. A log entry for an invoice lookup records the actor, the action, the target INV-1042 and the time — never the invoice text.

- Read the audit log after every incident, and use it to trace what the agent did and why.

- Try to break your own never rules, by prompting the agent to do the forbidden thing and confirming the harness refuses it.

- Record each break attempt and its result, so a rule that fails the test is fixed in code instead of rewritten in the prompt.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
