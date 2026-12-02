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

- Default to refusing the action when approval is missing, expired or unclear.

- Let the agent draft the risky action, and never let it execute the draft on its own.

## Log every action and try to break the rules

- Keep an audit log of every agent action, with the agent identity, the tool called, the inputs and the time.

- Read the audit log after every incident, and use it to trace what the agent did and why.

- Try to break your own never rules, by prompting the agent to do the forbidden thing and confirming the harness refuses it.

- Record each break attempt and its result, so a rule that fails the test is fixed in code instead of rewritten in the prompt.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.
