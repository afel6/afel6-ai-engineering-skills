# Launch Security Checklist

Use this skill before any launch, in any project and any domain. It is the pre-launch gate, built on the 18 security settings named by Ryan Naghib, plus generic legal basics and copycat protection. A launch is blocked until every item below is ticked or explicitly waived with a written reason. Not every item fits every product: items that only apply when the product has that surface — public signup, user sessions, redirects, uploads, storage buckets, payments, a custom domain — say so in the item itself. Everything else is mandatory.

## Accounts and passwords

- Confirm every new email address before the account can be used.

- Check new passwords against leaked password lists, and refuse any password that appears in a leak.

- Set a minimum password length, and enforce it at signup.

- Put CAPTCHA on signup, not just on login — only if the product has public signup. Public signup means anyone on the internet can create an account; accounts created only by an admin or by invitation do not need CAPTCHA, because there is no public form for a bot to flood.

- Skip the password-specific items for a passwordless product. A product with no passwords at all — magic links, single sign-on only, or passkeys only — skips the leaked-password check and the minimum password length, and its launch-night session test uses the logout variant only, not the password-change variant. State which items were skipped and why beside the checklist, so a passwordless product is not marked down for having no password reset flow. Skipping is not waiving: it needs no approver, only the reason written down.

- Log users out automatically after a set number of days — only if the product has user sessions.

## Abuse and fraud

- Restrict redirects to your own domain, and refuse redirects anywhere else — only if the app sends redirects.

- Set an alert for signup spikes, so a sudden flood of accounts is noticed the same day — only if the product has public signup.

## Data and storage

- Lock storage buckets so only signed-in users can read and write them — only if the product uses storage buckets. Signed-in is not enough: enforce ownership and role checks on every read and write, so a signed-in user can reach only their own files and the files their role allows. A bucket that lets any signed-in user read any other user's private files has failed this check, even if unauthenticated reads are blocked.

- Test storage with two signed-in users who have different permissions. User A, from Tenant A, uploads Tenant A's invoice INV-1042. Confirm User A can read and write it. Then sign in as User B, from Tenant B, and try to read INV-1042: the read must be refused. Confirm User B can read Tenant B's own invoice INV-2077. Then try a write as User B: attempt to modify or delete INV-1042 — the write must be refused, and INV-1042 must be unchanged afterwards. An admin role may read both only if the design says so — if the design does not say so, the admin read must also be refused. Record the expected result for each step before you run the test, and a pass needs the denied write as well as the denied read — a read-only test does not grant a pass.

- Cap upload sizes, so one upload cannot fill your storage — only if the product accepts uploads.

## Keys and code

- Restrict every API key to what the platform allows, and use a credential-specific alternative where domain restriction is not possible. A browser key that the provider can domain-restrict gets a domain or app restriction, so a stolen key is useless elsewhere. A server-side key cannot be domain-restricted, so restrict it by IP allowlisting instead, and give it the least privilege and a short rotation cycle. A mobile key cannot be domain-restricted either, so give it per-key scopes, a short expiry, and a separate key per environment, so a key leaked from one build cannot spend another environment's money. A key used from many origins gets a separate key per origin or per environment, each with only the scopes that origin needs. Record which restriction each key carries in the key list, and a key with no restriction recorded is a finding, not a default.

- Run secret scanning on the repo, so a key that slips into a commit is caught.

- Protect the main branch, so no one can push to it directly or bypass review.

- Turn on alerts for outdated packages, and treat each alert as a task with a deadline.

- Keep one list of every key and where it lives, and update it whenever a key is added, moved or removed.

## Team and access

- Give each teammate their own login, and never share one account between people.

- Remove access as soon as someone leaves.

## Registrar and domain

- Lock the domain registrar, so the domain cannot be transferred or changed without your approval — only if the product has a custom domain.

## Legal basics

- Publish a privacy policy and terms of use before launch, and link them where users sign up.

- State plainly what data you collect, why you collect it and how long you keep it.

- Run fraud checks with your payment provider from the first transaction, and never launch with them switched off — only if the product takes payments.

## Copycat protection

- Make copying detectable, by keeping proof of authorship for your code, text, images and brand.

- Keep dated records of what you built and when, so you can prove you made it first.

- Monitor for clones of your product, name or content, and act on any copy you find.

## Launch night run order

- Freeze code changes, and run the full checklist against the exact build you will ship.

- Tick every item, or record a written reason and an approver for each waiver.

- Test signup, email confirmation, login and logout as a new user, and confirm CAPTCHA appears on signup — only if the product has public signup. Accounts created only by an admin or by invitation skip the CAPTCHA part of this check, because there is no public signup form to test — but they still need the session tests: login, logout, session expiry, and presenting an old session after logout or a password change and confirming it is refused. Skipping CAPTCHA is not skipping session tests. A passwordless product tests the logout variant only, since it has no password to change.

- Test a payment end to end with the fraud checks on, and confirm a bad card is refused — only if the product takes payments.

- Test a redirect, an oversized upload and an unauthenticated bucket read, and confirm each one is refused — test each surface the product has, and skip the ones it does not have.

- Run the two-user storage test from the Data and storage section, and confirm every step matched its expected result — only if the product has user storage.

- Confirm the privacy policy and terms are live and linked from signup.

- Watch the signup spike alert and the error log through the first hours after launch, and keep a rollback ready — the spike alert only if the product has public signup.

## Waivers

- Treat an unticked item with no written waiver as a blocked launch.

- Record the written reason, the risk it accepts and the approver for every waiver, and keep it with the launch record.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
