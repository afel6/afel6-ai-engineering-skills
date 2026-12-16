---
name: workload-authorization-grants
description: "Use when an autonomous agent signs in to an MCP server or API as itself with OAuth Workload Authorization Grants (WAG): short-lived signed JWT grants swapped for scoped tokens, no shared secret or refresh token, the 10 Managed Agents checks, Claude Tag gateway and token-endpoint rules. Not for an agent acting for one user (store their token) or deny hooks and per-agent keys (agent-harness-safety)."
---

# Workload Authorization Grants

Let an agent that acts for no single user sign in to your MCP server or API as itself: a short-lived signed grant in, a scoped access token out, no shared secret, no refresh token, every grant checked.

## Pick the credential first

- Anthropic's WAG page: "Use WAG when an agent doesn't act for any one user, such as an agent that triages all new support tickets." If the agent acts for a specific user, such as reading their email, store that user's token instead.
- In a Claude Managed Agents vault that means three credential types:
  - `wag`: Anthropic signs a grant that expires at most 45 seconds after it is issued; your authorization server exchanges it for an access token for the agent itself, and issues no refresh token.
  - `mcp_oauth`: the user's OAuth token, with an optional refresh block (`token_endpoint`, `client_id`, `scope`, `refresh_token`, `token_endpoint_auth`); with that block Anthropic refreshes the access token when it expires.
  - `static_bearer`: a fixed bearer token the MCP server accepts (an API key, a personal access token or similar), with no refresh flow.
- Never let a workload grant stand in for a user. The agent is identified by its issuer and subject, never by a person.

## What WAG is, and how settled it is

- WAG is an OAuth grant profile in the IETF Internet-Draft `draft-carleton-workload-authz-grant`. Cite revision -02, dated 2 November 2026, which expires 6 May 2027. Authors: P. Carleton (Anthropic, editor), N. Steele (OpenAI), A. Parecki (Okta), A. Schwenkschuster (Defakto Security), B. Campbell (Ping Identity). Intended status Informational; the draft says every aspect of it is subject to change or withdrawal.
- The flow: the Workload Identity Provider, which -02 defines as the component of the Platform that issues grants, signs a short-lived JWT. The client posts it to your token endpoint with `grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer` and the JWT as the `assertion`. You verify it and return a scoped access token.
- `resource` (RFC 8707) is RECOMMENDED, and you SHOULD restrict the token's audience to it. Draft §5: "The Authorization Server MUST NOT issue refresh tokens for this grant."
- New in -02 (open issues in -01): the JWT header `typ` MUST be `oauth-wag+jwt` (§5.1, registered in §11.1); your metadata SHOULD list `urn:ietf:params:oauth:grant-profile:wag` in `authorization_grant_profiles_supported` (§8, §11.2); a token-type URN `urn:ietf:params:oauth:token-type:wag` is registered.
- Identity rules (§4, §5.1): `sub` is an opaque, immutable agent identifier that is never reassigned. Key every record on the pair (Workload Identity Provider, `sub`), never on `sub` alone. `nickname` is optional, display only and never an input to authorization; issuers SHOULD keep it to 64 characters. The draft does not require `aud_tenant` (§6.3).
- Replay: whether you must reject a `jti` you already accepted is still an open issue in -02 (§9). Rejecting it is Anthropic's requirement for Managed Agents grants (check 10 below), not the draft's.
- Availability (Anthropic, 8 December 2026): public beta in Claude Tag; private beta in Claude Managed Agents, hosted and self-hosted, by request at https://claude.com/form/workload-authorization-grants. Datadog and PostHog support WAG in their MCP servers, and Datadog's own agents built on Managed Agents use it to sign in to that server. Defakto supports WAG as an identity provider; Okta is building support. CVS Health uses it to connect Managed Agents to its internal MCP servers.
- No WAG-specific beta header exists: the WAG page lists only the Managed Agents header, `managed-agents-2026-04-01`, and says WAG is in beta on every model.
- The same page says WAG is not eligible for zero data retention, except self-hosted Managed Agents under Legacy ZDR, and not eligible for HIPAA. Check this before a regulated workload depends on it.

## Accept grants from Claude Managed Agents

Read this as the owner of the authorization server in front of an MCP server. Source: Anthropic's "Accept workload authorization grants" guide.

1. Publish metadata. Add `urn:ietf:params:oauth:grant-type:jwt-bearer` to `grant_types_supported`. Optionally add `urn:ietf:params:oauth:grant-profile:wag` to `authorization_grant_profiles_supported`.
2. Register each customer's issuer. It starts with `https://identity.anthropic.com/issuers/`, and all of that organization's `wag` credentials share it. Store it with the scopes that customer may get and, if you use one, its `aud_tenant` value. Write the policy org-wide, per `workspace` or per `agent_id`.
3. Load keys from the issuer. Fetch `/.well-known/openid-configuration` under the issuer URL, check that its `issuer` equals that URL, then fetch `jwks_uri`. Anthropic rotates these keys, so refresh the key set regularly.
4. Run the ten checks on every grant posted to your token endpoint, in this order, and refuse the grant on the first failure:
   1. Issuer: `iss` exactly matches an issuer you stored for a customer.
   2. Signature: verify with that issuer's key named by `kid`; `alg` must equal the key's `alg` (currently ES256). Never accept `none` or an HMAC algorithm.
   3. Type: the `typ` header is `oauth-wag+jwt`.
   4. Audience: `aud` is exactly your server's issuer, as a string or the only item of an array.
   5. Time: now is between `nbf` and `exp`, with a few seconds of clock skew on `exp`: the grant lives at most 45 seconds, so keep the skew small (the 60 seconds under Claude Tag below is that format's figure, not this one); if you check `iat`, allow a few seconds of clock skew.
   6. Resource: `resource` names an MCP server this customer may use.
   7. Your identifier: if you use `aud_tenant`, refuse a grant without it, and check that the account belongs to the `iss` customer.
   8. Caller: apply the customer's policy, narrowed by `workspace` or `agent_id`. Identify the agent by (`iss`, `sub`). Never use `nickname` to authorize.
   9. Scope: the caller may have every scope in `scope`, or your default scope when it is absent.
   10. Replay: you have not already accepted a grant with this `jti`.
5. Answer with a short-lived access token and no `refresh_token`. The guide: "Don't issue a refresh token. To renew a token, Anthropic signs a new grant." Keep each accepted `jti` until that grant's `exp` plus your clock skew has passed, so check 10 holds for the grant's whole life.

## Set up the `wag` credential (the agent's side)

Source: Anthropic's "Workload authorization grants" vault page.

- Create a vault credential with `type: wag` and these fields:
  - `mcp_server_url`: the server's `https` URL exactly as declared on the agent; at most 2,047 characters, the default port, a public ASCII hostname, no trailing dot, no username or password; it cannot point to an MCP tunnel.
  - `scope` (optional): space-separated, at most 512 characters and 16 values, with no Anthropic-reserved scopes.
  - `aud_tenant` (optional): at most 256 characters of printable ASCII, no spaces.
- The response returns an `issuer` URL. Register it with the authorization server.
- These fields are immutable: to change one, replace the credential. Only `display_name` and `metadata` can be updated.
- Each agent gets its own access token per credential, shared by all of that agent's sessions; an inline agent uses the token of the session's agent. Using an identity provider to control which agents get access is in beta.
- Anthropic limits how many grants it signs for an organization each minute; the page gives no number. After an authorization server refuses a grant, Anthropic backs off before it sends another, even for new sessions; to retry at once, replace the credential.
- The OAuth-credential validation endpoint does not support `wag` credentials. Test instead: send a session a message that needs a tool from the server and look for an `agent.mcp_tool_result` event.
- Failures arrive as `session.error` events: `mcp_authentication_failed_error` for a refused grant or token, `mcp_connection_failed_error` when the token endpoint is unavailable.

## Claude Tag tokens are a different format

A Claude Tag token does not pass the Managed Agents checks. Configure its verifier from Claude Tag's token reference, which says: "Where the draft and this page differ, configure your verifier from this page." The differences that matter:

- `iss` is `https://identity.anthropic.com/agents` for every organization; match it exactly, `/agents` included. ES256 only, keys at `https://identity.anthropic.com/agents/jwks.json`.
- The subject is `wimse://identity.anthropic.com/org/<org ID>/agent/<agent ID>`; org IDs start `org_`, agent IDs `cagt_`. Authorize on the full subject or on `tenant`, which equals your org ID. A valid signature alone admits every Claude Tag organization.
- `exp` is 600 seconds after `iat`; allow up to 60 seconds of clock skew on `exp`. Tokens cannot be revoked early, and there is no revocation list or introspection endpoint.
- Two flows with opposite replay rules:
  - Gateway: Claude reuses one token for a session's requests to the same gateway for about five minutes, so a repeated `jti` is not a replay there. The console's connection check sends a token for a reserved test agent, the Control subject; the gateway must answer it with a 2xx and grant that subject no access.
  - Authorization server: the connection check does not run for token endpoints. Each grant carries a fresh token with a new `jti`, so the server may reject a repeated `jti`.

Read references/claude-tag.md when you build either Tag flow: claims, audiences, the exchange's time limit, token lifetimes Claude caches and endpoint layout.

## Verify before you trust it

- Discovery: fetch your `/.well-known/oauth-authorization-server` and confirm `grant_types_supported` holds the jwt-bearer URN; for the WAG profile, `authorization_grant_profiles_supported` holds `urn:ietf:params:oauth:grant-profile:wag`.
- Negative grants: post one bad grant for each of the ten checks and assert a 400 or 401 for each: an `iss` you never registered, `alg` `none`, `alg` HS256, `typ` other than `oauth-wag+jwt`, a wrong `aud`, an `nbf` in the future, an `exp` past your skew, a `resource` this customer may not use, a missing `aud_tenant` where you require one, a `workspace` or `agent_id` outside the customer's policy, a scope the customer may not have, a replayed `jti`, and a validly signed Claude Tag token carrying another organization's `tenant` or subject prefix. Do not send the replay case to a Tag gateway: a repeated `jti` is legitimate there.
- No refresh token: exchange a valid grant and assert the response holds `access_token` and `expires_in` and no `refresh_token`.
- Control subject (Tag gateway only): present the console's Control subject token and assert a 2xx on the connection check and a denial on every tool or data request.
- End to end: the `agent.mcp_tool_result` test above, run after any change to the credential or the server.

## Where this skill stops

- Per-agent identities as a principle, deny hooks, human approval gates, audit logs and keeping secrets out of the sandbox belong to agent-harness-safety; auditing a whole harness to agent-harness-audit.
- Launch go/no-go and app-level security belong to launch-security-checklist and vibecode-security; how MCP tools are exposed and run as code to mcp-code-mode.
- This skill covers the federated OAuth exchange, grant validation, and choosing a workload credential over a user's.

## References

- Read references/claude-tag.md when you accept Claude Tag tokens at a gateway or exchange them at an authorization server.
- Read references/worked-example.md when you onboard an authorization server for both Managed Agents and Claude Tag and want the order of work.
