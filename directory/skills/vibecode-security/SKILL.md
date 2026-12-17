---
name: vibecode-security
description: "Use when auditing a web app an AI assistant built (Next.js, Vite, Supabase, Prisma) before it ships, or before building one: secrets out of client code, tokens in localStorage, missing RLS/IDOR, raw SQL, prompt injection, local AI servers on 0.0.0.0, a waiting period for new releases, cross-account leak tests on staging. Not for a focused review of one code diff or the launch record (launch-security-checklist)."
---

# Vibecode Security

Set up and audit a web app an AI assistant built, so it does not ship with the usual holes. Fixes are the standard mitigations from OWASP and the framework docs. Say which finding came from a video list and which is the standard fix. Pair with launch-security-checklist, the go/no-go record.

## Triage

| Risk | Check first | Detail |
|---|---|---|
| Secrets in client code | Review client-bound code and public environment prefixes for secrets | Before you build |
| Stolen login token | Token read from browser local storage in login code | Auth |
| Other users' data | Server-side ownership check in every handler; RLS where queries run as the user; cross-account leak test | Database, Leak test |
| SQL injection | Prisma's unsafe raw-query method, its raw helper, string-built SQL | Queries |
| Known web attacks (20 ways in, 20 pen-test attacks) | Go through the list, fix or waive each | Review the app before release |
| Prompt injection, SSRF, price from browser, rate limits | Manual check, not greppable | Review the app before release |
| Lawsuit risk (biometrics, kids' data, training data) | Consent and licences | Not legal advice |

## Before you build

- A secret key can spend money or read private data (Stripe secret key, OpenAI key). It stays on your server, in an environment variable. The client calls your server, not the provider.
- A publishable key only names your project (Stripe publishable key, Firebase web key). It may ship in the client only when the provider restricts it: security rules, domain or app restrictions, no privileged call reachable with it alone. A publishable key with no rules behind it is a leak.
- Public env prefixes (`NEXT_PUBLIC_`, `VITE_`) ship the value to the browser. Never put a secret behind one. Never put a secret key in a mobile bundle either.
- A local environment file only keeps a key out of the repo. Keep it out of version control. It does not hide a key that ships in client code.
- Set a per-user limit on every proxied call so one user cannot spend your quota.
- Rotate every key on a schedule, not only after a leak.
- If a secret leaked, revoke it at the provider first, then rotate it, then remove it from git history (removal alone does not make it safe). Check the logs for use of the old key. Give the new key least privilege and use separate keys per environment.
- Bind dev servers and local AI servers to 127.0.0.1, never 0.0.0.0. 0.0.0.0 answers on every network interface. Ollama binds 127.0.0.1:11434 by default, its host setting can change that, and its API has no login.
- If another machine truly needs the server, put a reverse proxy (Nginx, Caddy) in front that demands a key, and test from another device with and without the key.
- Record the exact version of every third-party component in version control, so the versions that ship are the versions you reviewed.
- Keep an inventory of every app, library, version, framework and MCP server, and remove components you no longer use.
- Wait a few days before adopting a new release. This is a judgment call, not a fixed rule. Exception: a release with a specific security fix is adopted at once, with a rollback ready.
- Confirm that every library name the AI suggests is real and is the one you meant. The AI can invent names, and attackers publish malicious code under invented names.
- Log who did what and when: logins, logouts, access to sensitive data, permission changes and errors. Keep logs for a set retention period and protect them like data. Alert the same day on unusual admin actions (new admins, permission changes, bulk exports).
- Collect only the personal data each feature needs, and delete what you no longer need.
- Never log a secret, token, password, full API key or full `Authorization` header, or the text of a tenant's records (log the id only). Redact before the line is written.

## Auth

- Reading the token from browser local storage in AI-written login code is the warning sign. Any script on the page can read the token.
- Store the token in a server-set cookie: `Set-Cookie: token=...; HttpOnly; Secure; SameSite=Lax`. Use Strict only if no login must survive an external link.
- A cookie is sent automatically, so add anti-CSRF tokens on every state-changing request.
- Never roll your own auth. Use a proven provider (Supabase Auth, Clerk). Add rate limits, expiry and multi-factor checks yourself.
- Sessions: keep a short expiry, rotate the session id on login and on privilege change, and keep only a random id in the cookie with the record server-side.
- Revoke all sessions when the password changes, invalidate the session server-side on logout, and offer logout from all devices.
- Test it: send the old session token to a protected endpoint after logout and after a password change (including other devices). Every one must be refused.

## Database

- Run these checks against a copy of the production schema with a second test account, never against live user data.
- Put row-level security on every table, and test it from a second account. As owner you prove nothing. The database-design skill covers RLS in full. Supabase example: enable row level security on the bookings table, then add a policy that admits a row only when its user_id equals the signed-in user's id from Supabase's auth uid helper.
- Views can bypass RLS. Test each view as a second user and use security-invoker views where available.
- Bookings: a Postgres exclusion constraint that forbids two rows with the same doctor and overlapping time ranges (it needs the btree_gist extension) stops double booking.
- Soft delete (`deleted_at`) plus an audit trigger for who changed what and when, for medical and financial apps. Exception: when the law requires erasure (for example the GDPR right to erasure, Article 17), delete or irreversibly anonymise that person's personal data, and handle backups per your retention policy.
- Payments: one transaction plus a unique idempotency key, sent to the provider too (for example Stripe's `Idempotency-Key`). Reconcile with the provider on a schedule, because the provider is the source of truth for whether money moved.
- Index tenant columns, for example `CREATE INDEX ON bookings (tenant_id, created_at);`. Use one JSONB `custom_fields` column instead of `extra_1`, `extra_2` columns.
- Keep backups with point-in-time recovery, and test the restore.

## Queries

- Never join user input into a SQL string. Use parameterised queries or the typed query builder.
- Prisma's tagged-template raw query parameterises values and is safe. Do not flag it.
- The traps are Prisma's unsafe raw-query method, its raw helper with untrusted input, user-controlled table or column names (allowlist them), and string concatenation. Use Prisma's sql template helper for dynamic fragments.

## Leak test (staging only)

Run it only on staging, with test accounts you created. Never run it against production or real user data. The cross-account POST and DELETE target only records owned by your second test account.

- Log in as test account A, open the browser developer tools, and from the console send a GET request for a record owned by test account B, printing the status and the body. A 200 with B's data means the app leaks reads.
- Write test: from the same console, POST a JSON body naming tenant-b with an amount of 1 to the invoices endpoint, and print the status and the body. A 201 with a record under B's tenant means it leaks writes. The evidence is the created record.
- Delete test, on a throwaway record that B owns: send a DELETE request for it from the console and print the status, then read it back as B. If it is gone, the app leaks deletes.
- Changing the id in the address bar covers GET only. Fix a leak with a server-side check in every handler: the signed-in user must own the record or its tenant, and the user and tenant come from the session, never from the request body or URL. RLS is a second layer only where queries run as the end user (for example the Supabase client with the user's JWT). A Supabase secret key bypasses RLS only when the request carries no user JWT (the token that identifies the signed-in user); with one, the request runs under that user's RLS policies. The legacy `service_role` key bypasses RLS too: Supabase calls it the legacy version of the secret key and is deprecating it in early 2027, so prefer a secret key. A superuser and the table owner bypass RLS too. Connect Prisma as a role that cannot bypass RLS: if its role owns the tables, RLS applies to it only when the table has `FORCE ROW LEVEL SECURITY`.

## Review the app before release

This bundle contains no executable security auditor. Review the project source, configuration, component inventory and staging behavior manually; a search for known patterns is useful but cannot prove a path safe.

- Search for client-side tokens, public-prefix secrets, raw SQL, weak random tokens, `alg: none`, source maps, exposed `.git` data, hardcoded secrets, `0.0.0.0` binds, permissive CORS that allows cookies, unsafe HTML insertion, debug mode, fast password hashes and cookies missing `HttpOnly` or `Secure`.
- Review views and database policies for tenant isolation, and exercise the cross-account read, write and delete tests in the staging leak test above.
- Review prompt injection, SSRF, browser-controlled prices, rate limits and authorization paths manually; these require context beyond pattern matching.
- Fix each finding or record a waiver with its reason, owner and expiry date. Revisit and remove waivers when they expire.
- A source review cannot rotate an exposed secret or prove runtime behavior. If a secret leaked, revoke it at the provider, rotate it, inspect use of the old key and then remove it from the repository.
- Run your organization’s approved security review and block release on unresolved critical or high-risk issues.
