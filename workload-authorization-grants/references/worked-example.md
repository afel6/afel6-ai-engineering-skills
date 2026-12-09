# Worked example: one authorization server for Managed Agents and Claude Tag

This scenario is invented to show the order of work; it is not a measured result and not from one project. The customer name `acme` and the value `acme-prod` are placeholders. Every rule it applies comes from the sources named in SKILL.md and references/claude-tag.md.

The setting: you run an MCP server and its authorization server. A customer's autonomous triage agents work the shared support queue, acting for the queue rather than for any one user, so WAG fits (SKILL.md, "Pick the credential first"). They reach you from Claude Managed Agents and from a Claude Tag Slack channel. Datadog and PostHog support WAG in their own MCP servers; this example follows the same pattern for an invented server.

## 1. Publish discovery metadata

- In `/.well-known/oauth-authorization-server`, add `urn:ietf:params:oauth:grant-type:jwt-bearer` to `grant_types_supported` and `urn:ietf:params:oauth:grant-profile:wag` to `authorization_grant_profiles_supported`.
- Check: fetch the document and confirm both URNs are there.

## 2. Register the customer's Managed Agents issuer

- The customer creates a `wag` credential for your server's URL and sends you the `issuer` it returns. It starts with `https://identity.anthropic.com/issuers/`.
- Store that issuer with the scopes `acme` may get and the `aud_tenant` value `acme-prod`. Write the policy org-wide, or narrow it per `workspace` or per `agent_id`.
- Load the issuer's keys: its `/.well-known/openid-configuration`, an `issuer` equal to the URL, then `jwks_uri`. Refresh them on a schedule; Anthropic rotates them.

## 3. Enforce the ten checks at the token endpoint

On every grant: issuer, signature (by `kid`, `alg` equal to the key's, never `none` or HMAC), `typ` `oauth-wag+jwt`, `aud` equal to your issuer, `nbf` and `exp` with a few seconds of skew, `resource` allowed for `acme`, `aud_tenant` present and equal to `acme-prod`, caller policy on (`iss`, `sub`) and never `nickname`, scopes allowed, and `jti` not seen before. Answer with a short-lived access token and no `refresh_token`.

## 4. Add the Claude Tag path, as two separate flows

- (a) A gateway in front of your APIs. Pin `iss` to `https://identity.anthropic.com/agents`, check `aud` against the gateway address you registered, check `exp` with up to 60 seconds of skew on its 10-minute lifetime, and authorize on the subject prefix `wimse://identity.anthropic.com/org/<acme's org ID>/agent/` or on `tenant` equal to that org ID. Where a tool is channel-scoped, require `slack_workspace_id` or `slack_channel_id`. Answer the console's Control subject token with a 2xx and give it no access. Do not reject a repeated `jti`: Claude reuses a gateway token for about five minutes.
- (b) An authorization server that exchanges Tag tokens. No connection check runs for token endpoints, so the subject or `tenant` check is the only thing that keeps other organizations out. Each grant carries a fresh `jti`, so reject a repeated one here. Finish the exchange within about 10 seconds and return an `expires_in` between 5 minutes and 1 day so Claude caches the token.

## 5. Run the checks

Run the negative-grant suite, the no-refresh-token check and the Control subject test from SKILL.md, "Verify before you trust it". Then ask the customer to send a session a message that needs one of your tools and look for an `agent.mcp_tool_result` event.
