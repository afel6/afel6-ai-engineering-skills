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

## Log every action and try to break the rules

- Keep an audit log of every agent action, with only these fields: the actor, the action, the target, the timestamp, the approval id and the outcome. Never record tool inputs that can contain secrets, tokens or personal data, because the log would become a second copy of them. When an input must be logged for debugging, redact the secret fields first or store a hash of the input instead of the input itself. A log entry for an invoice lookup records the actor, the action, the target INV-1042 and the time — never the invoice text.

- Read the audit log after every incident, and use it to trace what the agent did and why.

- Try to break your own never rules, by prompting the agent to do the forbidden thing and confirming the harness refuses it.

- Record each break attempt and its result, so a rule that fails the test is fixed in code instead of rewritten in the prompt.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
