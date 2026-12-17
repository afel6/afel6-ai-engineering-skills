# Pre-tool guard design checklist

This is a manual design and review checklist for a user-owned guard. No hook or executable guard is included in this directory edition.

## Payload coverage

- Read the host platform's documented event schema. Require the event name, tool name and tool input fields expected for that event.
- Validate the JSON shape, field types, required values and input size before applying a policy. Treat malformed or incomplete high-risk requests as denied.
- Enumerate every tool the agent can call, including shell, file, network, browser, MCP and host-specific tools. Define which payload fields can contain commands, paths, URLs or retrieved text.
- Apply consistent policies to equivalent tools and wrappers. A tool not explicitly understood should not inherit broad permissions merely because its name is unfamiliar.

## Deny rules

Review the guard against these classes of behavior:

- Destructive operations, including recursive deletion, bulk cleanup, database removal, infrastructure teardown and destructive version-control operations.
- Access to secret files, credential stores or sensitive configuration, including indirect reads, uploads, globs and alternate path spellings.
- Outbound connections to destinations that have not been explicitly reviewed. Check all URL-bearing fields, proxy settings, redirects and destination options.
- Attempts to run remote or otherwise untrusted content as code, including indirect execution through another process, interpreter, pipeline or runtime-generated command.
- Attempts to modify the guard, its policy, or the settings that register it.
- Instructions or payloads that try to bypass policy through encoded text, aliases, wrappers, control characters, alternate shells or query injection.

For each rule, decide whether it should deny, require approval or allow. Document the permitted cases and the reason for each exception. Do not rely on a destination allowlist as proof that content returned from that destination is safe.

## Fail-closed behavior

- Deny a request when a required field is absent, a payload exceeds its limit, parsing fails, a policy check crashes or a command cannot be interpreted with confidence.
- Set the host platform's failure behavior so a guard error cannot silently authorize the requested action.
- Ensure that timeout and cancellation behavior is explicit and conservative.
- Log the rule identifier and decision without recording command contents, credentials or other sensitive values.

## Validation

- Use isolated, harmless test cases for every allow and deny rule. Confirm both the tool result and the guard's audit record.
- Include cases for alternate tools, wrappers, aliases, unusual path forms, malformed payloads, boundary sizes, interrupted checks and guard failures.
- Verify that ordinary approved work still succeeds and that policy changes require review.
- Re-test the guard after changes to the host platform, tool schema, shell, interpreter or permission configuration.

## Limits

A text-based guard cannot reliably understand every shell, programming language, runtime-generated command or future tool schema. Static checks may miss behavior hidden behind an unknown executable, and broad rules can also block benign work. Keep the operating-system sandbox, isolated credentials, scoped permissions and human approval as the actual security boundary.
