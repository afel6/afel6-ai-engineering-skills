# Vibe Code Safety

Use this skill whenever you build, change, review or ship software with an AI coding assistant, in any project and any domain. It keeps secrets out of shipped code, keeps dev servers off the network, keeps dependencies patched on a schedule, and keeps access tied to one login per person. The secrets rules come from Ryan Naghib, and the network exposure and patch gap rules come from Matt Murphy. The session, data protection and logging rules below are standard practice from OWASP and the framework docs, not video claims.

## Keep secrets out of shipped code

- Never put a secret API key in frontend JavaScript, because anyone can open DevTools, read the Network tab and copy the key from an Authorization header. This ban covers secret keys only — a publishable identifier that only names your project is different, and the rule below tells them apart.

- Never put a secret API key in a mobile app bundle, because a key inside a shipped .ipa file can be extracted from main.jsbundle. Again, secret keys only: a publishable identifier designed to ship in the client is not covered by this ban, provided the restrictions below are in place.

- Never treat a .env file as hiding a key, because a .env file only keeps the key out of the repo and does nothing once the key ships in client code.

- Treat a leaked key as a bill you will pay, because anyone who finds the key can use it and the charges land on you.

- Keep secret keys on your own server, and let the client call your server instead of calling the provider directly. A secret key is a key that performs privileged operations — charging a card, reading private data, spending your money — and it must never ship in client code. A publishable client identifier is different: it only names your project, and it is meant to be public, but only because the provider restricts what it can do. The rule that separates them is what the key can do on its own: if it can spend money or read private data, it is a secret and stays server-side; if it can only identify the project and every privileged operation is blocked by the provider, it may ship in the client.

- Example of a secret key: a Stripe secret key, or an OpenAI API key. Keep it in a server-side environment variable, never in frontend JavaScript or a mobile bundle, and rotate it immediately if it ever appears in shipped code.

- Example of a publishable identifier: a Firebase web API key, or a Stripe publishable key. It ships in the client on purpose, and it is safe only with the restrictions that make it safe: Firebase security rules that decide who can read and write, domain or app restrictions on the key, and no privileged operation reachable with it alone. A publishable key with no rules behind it is a leak, not a public identifier.

- Set a per-user limit on every proxied call, so one user cannot spend your whole quota.

- Run secret scanning on the repo with the audit script in vibecode-security: run `python3 scripts/audit-vibecode.py` on the repo and read the VIB-02, VIB-09 and VIB-12 findings, so a key that slips into a commit is caught before it spreads. That script is the executable check for the rules in this section — this skill states the rules, that skill checks them, and the check lives in one place only.

- Keep one list of every key and where it lives, and update the list whenever a key is added, moved or removed.

- Rotate every key on a schedule, and immediately after any leak or suspected leak, because a key that never rotates stays useful to whoever finds it.

- Give each key the least privilege it needs: read-only where read is enough, one service per key, never one master key for everything.

- Use separate keys for development, staging and production, so a key leaked from a laptop cannot spend production money.

- Keep a revocation runbook: revoke the key, rotate it, then check the logs for any use of the old key after the leak was found.

## Manage sessions so a stolen one dies fast

- Set a short expiry on sessions and refresh tokens, and do not let a session live forever because the user is still clicking.

- Rotate the session token on login and on any privilege change, so a token stolen before login cannot be reused after it.

- Revoke all sessions when the password changes, and offer logout from all devices, so a stolen session dies with the password.

- Store only a random session id in the cookie, never user data, and keep the session record server-side where you can delete it.

- Invalidate the session server-side on logout, not just by deleting the client cookie, because a deleted cookie does not kill the server record.

- Test logout and password change by presenting the old session: after logging out, send the old session token to a protected endpoint and confirm the system refuses it — the session must be dead server-side, not just deleted from the client. After a password change, do the same with every session from before the change, including sessions on other devices, and confirm each one is refused. A token that still works after logout or after a password change means the session was never invalidated, and the test fails.

## Keep dev servers off the network

- Treat 0.0.0.0 as public, not as localhost, because 127.0.0.1 answers only your own machine while 0.0.0.0 answers on every network interface.

- Audit everything listening on your machine, and flag any AI server bound to 0.0.0.0. Check it with the audit script in vibecode-security: run `python3 scripts/audit-vibecode.py` on the repo and read the VIB-10 finding for the bind address.

- Bind a local AI server back to 127.0.0.1, using OLLAMA_HOST for Ollama, because the Ollama API has no login of its own.

- Never expose a dev server to the network by default, and check the bind address before sharing any local URL.

- Put a reverse proxy such as Nginx or Caddy in front of a server that other machines truly need, and make the proxy demand a key.

- Prove the exposure is closed from the outside, by testing from another device with a key and without a key.

## Patch dependencies on a schedule

- Keep a full inventory of every app, package, version, framework and MCP server in the project.

- Treat every security patch as a countdown, because a machine can read the patch and write the exploit from it.

- Set automated patch testing on a clock with deadlines, so patches are tested and applied instead of piling up.

- Let new releases age before installing them, unless a release carries a specific security fix.

- Never install a release in its first hour, unless it carries a specific security fix — a security release installs immediately, with a rollback ready, because the countdown in the bullet above outranks the waiting rule.

- Pin packages by hash, so a later download cannot silently change what you installed.

- Turn on alerts for outdated packages, and treat each alert as a task with a deadline.

- Commit the lockfile, because the lockfile is the record of what actually shipped, and a build without it can silently install something else.

- Audit dependencies on install, with npm audit, pip-audit or the equivalent, and fail the build on high-severity issues instead of letting them pile up.

- Remove dependencies you no longer use, because every package you keep is an attack surface you maintain.

## Protect data at rest and in backups

- Encrypt sensitive data at rest, in the database and in backups, and keep the encryption keys separate from the data they protect.

- Use TLS everywhere, and never serve anything authenticated over plain HTTP.

- Collect only the personal data the feature needs, and delete what you no longer need, because data you do not hold cannot leak.

- Back up on a schedule, keep backups encrypted and access-controlled, and test the restore, because a backup you have never restored is a hope, not a backup.

## Log what happened, never the secret

- Log who did what and when: logins, logouts, access to sensitive data, permission changes and errors, with enough detail to reconstruct an incident.

- Never log a secret, a token, a password, a full API key or full personal data. Redact them before the log line is written, because logs are read by more people and kept for longer than you expect.

- Never log the contents of a tenant's documents either. A log line must never contain the text of an invoice or a record — only its id, such as INV-1042 — because logs are read by more people and kept for longer than the document store, and a sentence that leaks into a log has leaked to everyone who can read logs.

- Alert on failed-login spikes and unusual admin actions the same day they happen, instead of finding them in a log weeks later.

- Keep logs for a defined retention period, and protect them like data, because a log full of user activity is personal data too.

## Protect the branch and the team

- Protect the main branch, so no one can push to it directly or bypass review.

- Give each teammate their own login, and never share one account between people.

- Give each person and each agent the least access they need to do their job, and nothing more.

- Remove access as soon as someone leaves.

## No script of its own

- This skill ships with no script of its own. Two rules in it can be checked by reading code — secrets in shipped code and servers bound to 0.0.0.0 — and both are checked by the audit script in vibecode-security: run `python3 scripts/audit-vibecode.py` on the repo and read the VIB-02, VIB-09 and VIB-12 findings for secrets and the VIB-10 finding for the bind address. The rest of the rules here are process rules no script can check: rotation schedules, revocation runbooks, least privilege, patch deadlines, and branch protection. Run those by hand.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
