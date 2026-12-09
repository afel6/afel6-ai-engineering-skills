# Claude Tag tokens: gateway and authorization server

Reference for workload-authorization-grants. Sources: Claude Tag's federated-access token reference (https://claude.com/docs/claude-tag/admins/federated-access/token-reference) and its authorization-server page (https://claude.com/docs/claude-tag/admins/federated-access/authorization-server), both read on 9 December 2026. The token reference: "The token is based on the Workload Authorization Grant draft specification. Where the draft and this page differ, configure your verifier from this page." Check both pages before you ship: they describe current behaviour, and some of it is marked as subject to change.

## The token

| Claim | What to check |
|---|---|
| `iss` | Exactly `https://identity.anthropic.com/agents`, `/agents` included. |
| `alg` (header) | ES256 only; reject any other, `none` included. Keys: `https://identity.anthropic.com/agents/jwks.json`. |
| `sub` | `wimse://identity.anthropic.com/org/<org ID>/agent/<agent ID>`; the org ID starts `org_`, the agent ID `cagt_`. |
| `aud` | A JSON array with one element. At a gateway: the HTTPS address you registered. At an authorization server: its issuer identifier, or the token endpoint URL if you left the Issuer URL empty. |
| `iat`, `nbf`, `exp` | `nbf` is 15 seconds before `iat` (current behaviour, may change); `exp` is 10 minutes (600 seconds) after `iat`. Allow up to 60 seconds of clock skew when you check `exp`. |
| `jti` | A unique ID for the token. Replay handling differs by flow; see below. |
| `tenant` | Your Claude organization ID, the same value as the subject's `org/` segment. |
| Other claims | `agent_id`, `profile_id`, `platform`, `slack_workspace_id`, `slack_channel_id`. |
| Reserved | `platform_user_id`, `actor_sub` and `account_id` are reserved and absent from every token. |

- Tokens cannot be revoked before they expire. There is no revocation list or introspection endpoint, so a token you accepted stays valid to its `exp`.
- The issuer and keys are shared by every Claude Tag organization. Authorize on the full subject prefix `wimse://identity.anthropic.com/org/<your org ID>/agent/` or on `tenant` equal to your org ID; a signature check alone lets in other organizations' agents.
- Where a tool must stay inside a Slack workspace or channel, require `slack_workspace_id` or `slack_channel_id` and compare it with the value you allow.

## Flow A: a gateway in front of your APIs

- Claude reuses one token for a session's requests to the same gateway for about five minutes (the page also says: half the token's lifetime, or until the gateway answers 401). A gateway therefore sees the same `jti` on many requests. Do not treat a repeated `jti` as a replay here.
- The console's connection check presents a token for a reserved test agent, shown as the Control subject. The gateway must answer that token with a 2xx status so the check passes, and must grant that subject no access.
- Test both halves: the Control subject gets a 2xx on the connection check and a denial on every tool or data request.

## Flow B: an authorization server that exchanges the token

- Claude posts a standard JWT bearer grant (RFC 7523). No `client_id` or `client_secret` is sent. `resource` and `scope` are present only if you set them when connecting the server.
- The exchange must complete within about 10 seconds.
- Return 200 with a JSON body: `access_token`, `token_type` (the page says it may be omitted), and `expires_in`. Claude caches the access token when `expires_in` is between 5 minutes and 1 day, inclusive; outside that range it exchanges a new token on every request.
- Put the token endpoint on a different host from the APIs, or give its address a folder of its own, such as `/oauth2`.
- The console's connection check does not run for token endpoints. The subject check is what keeps other organizations out, so it is not optional.
- Each grant carries a fresh token with a new `jti`, so the server may reject a repeated `jti`.
- An organization can register up to 5 gateways, and an authorization server's audience address counts as one.
