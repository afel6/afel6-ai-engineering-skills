---
name: launch-security-checklist
description: "Use when making the go/no-go call for a public launch: tick or waive (with approver and expiry) each account, team-access, storage, API-key, header, rate-limit, backup, payment, domain and legal item, and run the two-tenant storage test. Not for code-level review (ecc:security-review) or auditing AI-written code (vibecode-security)."
---

# Launch Security Checklist

Gate a public launch on a written checklist: every item is ticked or waived, and the launch stays blocked until then. An item tagged "only if" applies only when the product has that surface; every other item is mandatory. A mandatory item is never marked inapplicable: pass it, or waive it with a reason, the risk accepted, an approver and an expiry date.

## Accounts and passwords

- Confirm every new email address before the account can be used.
- Check new passwords against leaked password lists, and refuse any that appear in a leak.
- Set a minimum password length and enforce it at signup.
- Put CAPTCHA on signup, only if the product has public signup (anyone on the internet can create an account). Admin-created or invite-only accounts skip it.
- Log users out automatically after a set number of days, only if the product has user sessions.
- Passwordless products (magic links, single sign-on, passkeys only) skip the leaked-password and minimum-length items and test the logout variant of the session test only. Write down which items were skipped and why. Skipping needs a reason, not an approver.
- Rate-limit or lock out repeated attempts on login, signup and password-reset endpoints.

## Abuse and fraud

- Restrict redirects to your own domain, only if the app sends redirects. Require https, an exact hostname match (no suffix matching), port absent or 443, and no userinfo. Refuse scheme-relative URLs and hostnames containing percent-encoding.
- Alert on signup spikes so a flood of accounts is noticed the same day, only if the product has public signup.

## Data and storage

- Lock storage buckets, only if the product uses them. Signed-in is not enough: enforce ownership and role checks on every read and write. A bucket where any signed-in user can read another user's private files fails.
- Cap upload sizes, only if the product accepts uploads.
- Encrypt sensitive data at rest, in the database and in backups. Keep the keys apart from the data. Serve everything authenticated over TLS only.
- Back up on a schedule, keep backups encrypted and access-controlled, and test the restore: restore the latest backup into a scratch environment and check the data.

Two-tenant storage test (only if the product has user storage). Run it on staging with two test accounts you created, never on production data. Write each expected result down before you run it.
1. User A (Tenant A) uploads invoice INV-1042 and can read and write it.
2. User B (Tenant B) tries to read INV-1042: refused.
3. User B reads Tenant B's own invoice INV-2077: allowed.
4. User B tries to modify or delete INV-1042: refused, and INV-1042 is unchanged afterwards.
5. An admin reads both only if the design says so; otherwise the admin read is refused.

A pass needs the denied write as well as the denied read. The database-design skill has the full RLS setup.

## Security headers

- Send Content-Security-Policy, Strict-Transport-Security (HSTS) and X-Content-Type-Options on every response.
- Block framing with CSP `frame-ancestors` or X-Frame-Options.

## Keys and code

- Authenticate clients with your own app credential, never a provider key. A client that sends the provider key is refused like one that sends none. The provider key is used only for server-side provider calls and is never returned in a response.
- Restrict every API key and record the restriction in the key list. A key with no restriction recorded is a finding.
  - Browser key: domain or app restriction.
  - Server key: IP allowlist, least privilege, short rotation cycle.
  - Mobile key: per-key scopes, short expiry, a separate key per environment.
  - Key used from many origins: one key per origin or environment, each with only the scopes it needs.
- Run secret scanning on the repo.
- Turn on alerts for outdated packages and treat each alert as a task with a deadline.
- Run a dependency audit (npm audit, pip-audit, osv-scanner or the equivalent) and leave no high or critical finding unwaived.
- Keep one list of every key and where it lives. Update it when a key is added, moved or removed.

## Team and access

- Protect the main branch: no direct pushes, no bypassing review.
- Give each teammate their own login. Never share an account.
- Give each person and each agent the least access they need.
- Remove access as soon as someone leaves.

## Registrar and domain

- Lock the domain registrar so the domain cannot be transferred or changed without your approval, only if the product has a custom domain.

## Legal basics

- Publish a privacy policy and terms of use before launch and link them where users sign up.
- State what data you collect, why, and how long you keep it.
- Run fraud checks with your payment provider from the first transaction, only if the product takes payments.

## Launch night run order

1. Freeze code changes and run the full checklist against the exact build you will ship.
2. Tick every item, or record the reason, risk, approver and expiry date for each waiver.
3. As a new user, test signup, email confirmation, login and logout, and confirm CAPTCHA appears on signup (only if public signup). Every product with sessions also tests session expiry and presents an old session after logout or password change: it must be refused. Skipping CAPTCHA does not skip session tests.
4. Test a payment end to end on the frozen build in your payment provider's test mode (sandbox), with test API keys and fraud checks on (only if payments). Pay with the provider's success test card, then confirm its decline test card is refused and, if the provider publishes one, its always-blocked fraud test card is blocked. Do not run this with live keys: a test card in live mode is refused just for being a test card, so the check proves nothing there. Never enter real card details or make a real charge to test. After switching to live keys, only confirm in the provider dashboard that the live keys are set and fraud checks are on.
5. Test a redirect, an oversized upload and an unauthenticated bucket read, and confirm each is refused. Test only the surfaces the product has.
6. Run the two-tenant storage test (only if user storage).
7. Confirm the privacy policy and terms are live and linked from signup, unless the privacy-policy item is waived.
8. Keep a rollback ready. Watch the error log, and the signup spike alert if there is public signup, through the first hours.

## Waivers

- An unticked item with no written waiver blocks the launch.
- Record the reason, the risk accepted and the approver for every waiver, and keep it with the launch record.
- Give every waiver an expiry date. An expired waiver blocks the launch until it is renewed with a new date or the item is fixed.
- Write the real reason, risk and approver. A placeholder (`TBD`, `n/a`, `-`) is not a waiver, and a waiver that runs out before the launch date does not cover the launch: the gate check fails both.

## The launch-gate record

Record the result as `launch-gate.json`: surfaces, one status per item, the two-tenant steps and the launch-night checks. Check it with `python "${CLAUDE_SKILL_DIR}/scripts/launch-gate-check.py" launch-gate.json` (options: `--json`, `--strict`). The launch is blocked until it passes. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

- Exit code 0 means the gate passes, 1 that a check failed (with `--strict`, a warning too), 2 that the file could not be read or is not valid JSON.
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.

Read references/launch-gate-schema.md when writing or fixing the record.
