---
name: vibecode-security
description: "Use when auditing a web app an AI assistant built (Next.js, Vite, Supabase, Prisma) before it ships, or setting one up: secrets out of client code, tokens in localStorage, missing RLS/IDOR, raw SQL, prompt injection, local AI servers on 0.0.0.0, dependency cooldown, cross-account leak tests on staging. Not for one diff (ecc:security-review) or the launch record (launch-security-checklist)."
---

# Vibecode Security

Set up and audit a web app an AI assistant built, so it does not ship with the usual holes. Fixes are the standard mitigations from OWASP and the framework docs. Say which finding came from a video list and which is the standard fix. Pair with launch-security-checklist, the go/no-go record.

## Triage

| Risk | Check first | Detail |
|---|---|---|
| Secrets in client code | Run the script; look for NEXT_PUBLIC_ / VITE_ secrets | Before you build |
| Stolen login token | `localStorage.getItem` in login code | Auth |
| Other users' data | Server-side ownership check in every handler; RLS where queries run as the user; cross-account leak test | Database, Leak test |
| SQL injection | `$queryRawUnsafe`, `Prisma.raw`, string-built SQL | Queries |
| Known web attacks (20 ways in, 20 pen-test attacks) | Go through the list, fix or waive each | Read references/attack-checklist.md when you audit the whole app |
| Prompt injection, SSRF, price from browser, rate limits | Manual check, not greppable | references/attack-checklist.md |
| Lawsuit risk (biometrics, kids' data, training data) | Consent and licences | Read references/legal-risks.md when the app handles those. Not legal advice. |

## Before you build

- A secret key can spend money or read private data (Stripe secret key, OpenAI key). It stays on your server, in an environment variable. The client calls your server, not the provider.
- A publishable key only names your project (Stripe publishable key, Firebase web key). It may ship in the client only when the provider restricts it: security rules, domain or app restrictions, no privileged call reachable with it alone. A publishable key with no rules behind it is a leak.
- Public env prefixes (`NEXT_PUBLIC_`, `VITE_`) ship the value to the browser. Never put a secret behind one. Never put a secret key in a mobile bundle either.
- A `.env` file only keeps a key out of the repo. Gitignore it. It does not hide a key that ships in client code.
- Set a per-user limit on every proxied call so one user cannot spend your quota.
- Rotate every key on a schedule, not only after a leak.
- If a secret leaked, revoke it at the provider first, then rotate it, then remove it from git history (removal alone does not make it safe). Check the logs for use of the old key. Give the new key least privilege and use separate keys per environment.
- Bind dev servers and local AI servers to 127.0.0.1, never 0.0.0.0. 0.0.0.0 answers on every network interface. Ollama binds 127.0.0.1:11434 by default and `OLLAMA_HOST` changes it, and its API has no login.
- If another machine truly needs the server, put a reverse proxy (Nginx, Caddy) in front that demands a key, and test from another device with and without the key.
- Commit the lockfile and pin versions, so a later download cannot change what you installed.
- Keep an inventory of every app, package, version, framework and MCP server, and remove dependencies you no longer use.
- Wait a few days before adopting a new release. This is a judgment call, not a fixed rule. Exception: a release with a specific security fix installs at once, with a rollback ready.
- Check every package name before you install it. The AI can invent names, and a made-up name can be a malicious package.
- Log who did what and when: logins, logouts, access to sensitive data, permission changes and errors. Keep logs for a set retention period and protect them like data. Alert the same day on unusual admin actions (new admins, permission changes, bulk exports).
- Collect only the personal data each feature needs, and delete what you no longer need.
- Never log a secret, token, password, full API key or full `Authorization` header, or the text of a tenant's records (log the id only). Redact before the line is written.

## Auth

- `localStorage.getItem` in AI-written login code is the warning sign. Any script on the page can read the token.
- Store the token in a server-set cookie: `Set-Cookie: token=...; HttpOnly; Secure; SameSite=Lax`. Use Strict only if no login must survive an external link.
- A cookie is sent automatically, so add anti-CSRF tokens on every state-changing request.
- Never roll your own auth. Use a proven provider (Supabase Auth, Clerk). Add rate limits, expiry and multi-factor checks yourself.
- Sessions: keep a short expiry, rotate the session id on login and on privilege change, and keep only a random id in the cookie with the record server-side.
- Revoke all sessions when the password changes, invalidate the session server-side on logout, and offer logout from all devices.
- Test it: send the old session token to a protected endpoint after logout and after a password change (including other devices). Every one must be refused.

## Database

- Run these checks against a copy of the production schema with a second test account, never against live user data.
- Put row-level security on every table, and test it from a second account. As owner you prove nothing. The database-design skill has the full RLS setup. Supabase example: `ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;` then `CREATE POLICY own_rows ON bookings USING (user_id = auth.uid());`
- Views can bypass RLS. Test each view as a second user and use security-invoker views where available.
- Bookings: an `EXCLUDE USING gist (doctor_id WITH =, during WITH &&)` constraint (needs `btree_gist`) stops double booking.
- Soft delete (`deleted_at`) plus an audit trigger for who changed what and when, for medical and financial apps. Exception: when the law requires erasure (for example the GDPR right to erasure, Article 17), delete or irreversibly anonymise that person's personal data, and handle backups per your retention policy.
- Payments: one transaction plus a unique idempotency key, sent to the provider too (for example Stripe's `Idempotency-Key`). Reconcile with the provider on a schedule, because the provider is the source of truth for whether money moved.
- Index tenant columns, for example `CREATE INDEX ON bookings (tenant_id, created_at);`. Use one JSONB `custom_fields` column instead of `extra_1`, `extra_2` columns.
- Keep backups with point-in-time recovery, and test the restore.

## Queries

- Never join user input into a SQL string. Use parameterised queries or the typed query builder.
- Prisma's `$queryRaw` tagged template parameterises values and is safe. Do not flag it.
- The traps are `$queryRawUnsafe`, `Prisma.raw` with untrusted input, user-controlled table or column names (allowlist them), and string concatenation. Use `Prisma.sql` for dynamic fragments.

## Leak test (staging only)

Run it only on staging, with test accounts you created. Never run it against production or real user data. The cross-account POST and DELETE target only records owned by your second test account.

- Log in as test account A, open DevTools, and request a record owned by test account B: `fetch('/api/invoices/2').then(async r => console.log(r.status, await r.json()))`. A 200 with B's data means the app leaks reads.
- Write test: `fetch('/api/invoices', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({tenant: 'tenant-b', amount: 1})}).then(async r => console.log(r.status, await r.json()))`. A 201 with a record under B's tenant means it leaks writes. The evidence is the created record.
- Delete test, on a throwaway record that B owns: `fetch('/api/invoices/2', {method: 'DELETE'}).then(async r => console.log(r.status))`, then read it back as B. If it is gone, the app leaks deletes.
- Changing the id in the address bar covers GET only. Fix a leak with a server-side check in every handler: the signed-in user must own the record or its tenant, and the user and tenant come from the session, never from the request body or URL. RLS is a second layer only where queries run as the end user (for example the Supabase client with the user's JWT). A Supabase secret key bypasses RLS only when the request carries no user JWT (the token that identifies the signed-in user); with one, the request runs under that user's RLS policies. The legacy `service_role` key bypasses RLS too: Supabase calls it the legacy version of the secret key and is deprecating it in early 2027, so prefer a secret key. A superuser and the table owner bypass RLS too. Connect Prisma as a role that cannot bypass RLS: if its role owns the tables, RLS applies to it only when the table has `FORCE ROW LEVEL SECURITY`.

## Run the audit

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

- `python "${CLAUDE_SKILL_DIR}/scripts/audit-vibecode.py" <path-to-app>` checks the greppable items (localStorage tokens, public-prefix secrets, raw SQL, `Math.random` tokens, `alg: none`, source maps, exposed `.git`, hardcoded secrets, 0.0.0.0 binds, CORS open to every origin with credentials, `dangerouslySetInnerHTML` fed with a non-constant value, debug mode left enabled, a fast password hash such as MD5 or SHA-1, a session cookie without HttpOnly or Secure) and exits 1 on a failure.
- Seven checks are warnings, not failures, and a run with only warnings exits 0 (the report says so in one line): VIB-05 JWT `alg: none`, VIB-06 view without `security_invoker`, VIB-09 and VIB-12 hardcoded secret, VIB-10 0.0.0.0 bind, VIB-14 raw HTML, VIB-15 debug mode. A live key in code is therefore exit 0 without `--strict`. Before a launch run with `--strict` and fix, waive or ignore each one in writing.
- Exit code 2 means the scan gives no verdict, with or without `--strict`: the path holds no readable source file, or the scan could not read part of it. In the second case it still prints its findings for the files it read, then one line on stderr naming the paths. Exit code 3 means the script itself crashed. Treat either result as not checked and report the error text.
- `python "${CLAUDE_SKILL_DIR}/scripts/audit-vibecode.py" <path-to-app> --strict` also fails on warnings (exit 1). Do not ship on a partial scan.
- `python "${CLAUDE_SKILL_DIR}/scripts/audit-vibecode.py" <path-to-app> --no-evidence` omits excerpts. Use it when you share output.
- `python "${CLAUDE_SKILL_DIR}/scripts/audit-vibecode.py" <path-to-app> --json` prints the same findings as JSON, for a CI step or another tool to read.
- To waive a reviewed finding, pass `--waivers <file>`. Use `${CLAUDE_SKILL_DIR}/scripts/waivers.example.json` as the starter template: each waiver needs a reason, an owner and an expiry date.
- The script finds a secret; it does not rotate it. See Before you build for what to do next.
- Read references/audit-script.md when a scan reports coverage gaps or you need the limits of a check.
- The rest of the checklists need a manual pass. Run `/security-review` before every commit, re-run the audit after each fix, and block the launch on any failing item.
