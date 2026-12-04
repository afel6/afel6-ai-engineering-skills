# Vibecode Security

Use this skill whenever an AI assistant built a web app and you are about to ship it — especially a real product with real users, logins, payments or personal data. Run it before every launch, and again after every change that touches auth, payments, the database or user data.

The lists below come from Aidan Murphy's videos and Walaa's videos. The videos list the holes; they do not give the fixes — the fixes are gated behind their guides. So the lists are theirs, and each fix is the standard mitigation for that hole, from OWASP and the framework docs. Say that when you report: what came from the video, and what is the standard fix.

## Start with the 8 senior-dev rules

These eight close most of the gap between a vibecoder and a senior dev, from Aidan Murphy's "vibecoder vs senior dev, ep. 1: security". They are rules, not copy-and-paste prompts — only the last one is a literal command.

- Put API keys in a server-side environment variable, with the .env file gitignored. Keys in frontend code or frontend env vars are public — the Vite docs say so, as cited in the video. Never prefix a server secret with NEXT_PUBLIC_ or VITE_ — that prefix bakes the variable into the frontend build, which is exactly how AI agents leak server secrets to the browser.
- Check every package on npm before you install it. The AI invents package names — about 6 percent of them, 6.1 percent [UNVERIFIED — secondary source] as shown on screen, citing an arXiv 2026 study — and a hallucinated name can be a malicious package.
- Keep the default permission prompts on, and use bypass mode only inside a container or a virtual machine. That is what the Claude Code docs say, as cited in the video.
- Put row-level security on every table, and test it from a second account. Testing as yourself proves nothing — you are the owner.
- Never roll your own auth. Use a proven provider, such as Supabase Auth or Clerk.
- Put Sentry on errors, and alert on failed-login spikes. Do not wait for users to tell you something broke.
- Keep backups with point-in-time recovery, and test the restore. GitLab in 2017 had five backup methods and none of them worked.
- Run `/security-review` before every commit.

## Auth: stop the AI when it stores the token wrong

From Walaa's video about AI-built login systems.

- If you see `localStorage.getItem` in AI-written login code, stop. That is the dangerous-code signal.
- The token is the key that proves a user is logged in. Local storage is readable by any JavaScript on the page, so any flaw in the site lets malicious JavaScript read the token and steal it, very easily. The danger is to your users' data, not just to you.
- The fix is a server-set HttpOnly cookie: the server sends the token inside the cookie at login, and the browser then sends it on its own, automatically, with every request, completely isolated from JavaScript.
- Set the cookie with all three attributes: `Set-Cookie: token=...; HttpOnly; Secure; SameSite=Lax;` HttpOnly means JavaScript cannot read it. Secure means it is only sent over an encrypted connection. Lax is the default for a normal web app: the cookie is sent on top-level navigation, so a user who clicks a link from an email stays logged in. Strict blocks the cookie on that first navigation and forces a re-login — use it only when the app never needs a login to survive an external link.
- HttpOnly stops token theft, but it does not stop forgery: a cookie is sent automatically with every request, so a malicious site can trigger requests in the user's name. Moving to cookies means you must add anti-CSRF tokens — a per-session token the server checks on every state-changing request — or the cookie is worse than the token was.
- She covers nothing else in that video — no password hashing, no brute-force limits, no token expiry, no multi-factor auth — so treat this as one check, not a complete auth review. Pair it with the rule above: never roll your own auth.

## The 20 ways someone gets into a vibecoded app

From Aidan Murphy's video of the same name. One script wiped about 4,000 [UNVERIFIED — secondary source] open databases, and AI-written code had security flaws in 45 percent [UNVERIFIED — secondary source] of Veracode's tests — both figures are as claimed in the video's caption, not measured here. Check the app for all twenty, and fix or waive each one in writing.

- Next.js header login skip — someone skips your login with one header. Never trust a header for auth; verify the session server-side on every request.
- Exposed .git folder — someone downloads your whole .git folder. Block .git in the web server config, and never deploy the repository directory itself.
- Supabase storage readable — someone reads your Supabase Storage. Set a policy on every bucket, private by default, and use signed URLs for anything that is not public.
- Price from the browser — someone changes the price at checkout. Price on the server; never trust an amount the client sent you.
- Credential stuffing — someone stuffs leaked passwords into your login. Rate-limit logins, check passwords against breached lists, offer multi-factor auth, and add a CAPTCHA after repeated failures.
- Open database — someone wipes your open database. No public database ports, firewall it, require auth, and keep it off the public network.
- Polyfill.io — someone injects malware through your CDN script. Pin exact versions, use subresource integrity hashes, self-host critical scripts, and audit every third-party script you load.
- SMS pumping — someone runs up your SMS bill. Rate-limit SMS sending, verify the number before you send, and cap the spend.
- Prompt injection — someone makes your chatbot leak its instructions. Treat tool output and user input as data, never as instructions; add an input filter, injection detection, and PII masking on everything outgoing. The OWASP Top 10 for LLM apps (2025) lists this as LLM01.
- Weak JWT secret — someone forges a login with your JWT secret. Use a long random secret from the environment, rotate it, keep expiry short, and verify the algorithm server-side — never accept `alg: none`.
- Race condition — someone redeems your discount code over and over again. Decrement atomically, enforce it with a database constraint, and use an idempotency key.
- Account pre-hijacking — someone signs up with your email before you do. Verify email ownership before you link an account to an email, and never let an unverified signup claim an address.
- Subdomain takeover — someone takes over your forgotten subdomain. Remove the DNS record when you retire a service, and watch for dangling records.
- SSRF — someone makes your server fetch its own cloud keys. Allowlist the hosts your server may call, block private IP ranges, and never let a user control a URL that reaches internal services.
- Path traversal — someone reads your server's files with dot dot slash. Canonicalise the path, reject `..`, and serve from one fixed root. The video's on-screen card cites Apache CVE-2021-41773 as critical.
- Reset poisoning — someone sends your password reset link to their server. Build reset links from one fixed trusted host, never from the Host header.
- Source maps — someone reads your source code from your source maps. Do not ship source maps to production, or strip every secret from them first.
- Clickjacking — someone puts your site in an invisible frame. Set X-Frame-Options, or frame-ancestors in your content security policy.
- Open redirect — someone bounces your users to a phishing page. Allowlist redirect targets, and reject any redirect URL you did not validate. OWASP lists this as an unvalidated redirect.
- User enumeration — someone finds out which emails have accounts. Give the same response for an existing account and a missing one, in the same time.

## The 20 pen-test attacks that hit real companies

From Aidan Murphy's video of the same name. Apart from Google Cloud on the first item and Spotify on the last, the video does not map a named company to each attack — do not claim it does. Okta and GitLab are named only in the caption, in general, with no attack attached to them.

- HTTP/2 Rapid Reset — it knocks you offline. Google Cloud stopped one at 398 million requests a second [UNVERIFIED — secondary source] in October 2023, as shown in the video. Keep your server and proxy patched, rate-limit streams, and put a CDN or web application firewall in front.
- 52-character username — someone logs in with a 52-character username. Enforce length and format rules server-side, and test boundary inputs.
- SAML bypass — someone forges your SAML login. Validate signatures, check audience and issuer strictly, and test with tampered assertions.
- nOAuth email spoof — someone spoofs your Microsoft login email. Verify the email claim comes from the trusted identity provider and matches the account; never trust an unverified email attribute.
- GraphQL aliases — someone brute-forces 2FA with GraphQL aliases. Limit aliases per query, rate-limit, and lock the account after failures.
- 2FA code replay — someone replays your 2FA code. Make codes single-use, with a short window, and mark each code as used.
- ReDoS — someone freezes your server with a regular expression. Avoid nested quantifiers, put a timeout on regex, and use a safe regex engine where you can.
- JWT alg confusion — someone signs a JWT with your public key. Pin the expected algorithm, and never accept a token signed with your public key as if it were an HMAC secret.
- Request smuggling — someone smuggles a request past your proxy. Use one parser, and reject ambiguous Content-Length and Transfer-Encoding headers. The video's on-screen tag cites PortSwigger, CL.TE.
- Cache poisoning — someone poisons your cache with a header. Key the cache only on safe headers, and strip untrusted headers from cache keys.
- Spoofed IP header — someone spoofs past your rate limit. Trust X-Forwarded-For only from your own proxy, and rate-limit on the real client IP.
- Views bypass RLS — someone reads past your row-level security with a view. Row-level security applies to the underlying tables, so test every view as a second user, and use security-invoker views where your database offers them.
- Math.random tokens — someone predicts your Math.random tokens. Use a cryptographic random generator for every token, such as crypto.randomBytes or getRandomValues.
- Timing attack — someone guesses your token by timing. Compare secrets and tokens in constant time.
- Padding oracle — someone padding-oracles your cookies. Use authenticated encryption such as AES-GCM, and never leak padding errors.
- Prototype pollution — someone pollutes your prototype into remote code execution. Freeze prototypes, validate keys, and use Object.create(null) or a Map for user-controlled keys.
- Template injection — someone runs code in your templates. Never render user input as a template; escape it, and sandbox the template engine.
- XXE file read — someone reads your files with XXE. Disable external entities, and use a parser that blocks DTDs.
- WebSocket hijack — someone hijacks your web socket. Authenticate the handshake, check the Origin header, and require a CSRF token on the upgrade.
- Unicode username spoofing — someone clones your username with Unicode. Normalise usernames, block confusable characters, and show the canonical form. The video ties this one to Spotify on screen.

## The 10 ways your app gets sued

From Aidan Murphy's video of the same name. Each item gives the risk, the law, and a real case with the amount, exactly as shown on the video's cards. These are the video's claims, not independently verified here.

- Face recognition without consent in Illinois — up to $5,000 per person. Facebook settled for $650 million [UNVERIFIED — secondary source], Illinois BIPA, 2021.
- Voice AI that records when nobody asks — up to $10,000 per person. Apple settled for $95 million [UNVERIFIED — secondary source] over Siri, Wiretap Act.
- Face scans without consent in Texas — up to $25,000 per violation. Meta settled for $1.4 billion [UNVERIFIED — secondary source], Texas CUBI, Texas Attorney General, 2024.
- Kids' data training your AI — up to $53,000 per violation. Weight Watchers paid $1.5 million [UNVERIFIED — secondary source], COPPA, FTC, 2022, and had to delete the algorithms.
- Keeping kids' voice recordings after they hit delete — up to $53,000 per violation. Amazon paid $25 million [UNVERIFIED — secondary source] over Alexa, COPPA, FTC and DOJ, 2023.
- Your AI says it is a lawyer — $193,000 [UNVERIFIED — secondary source]. DoNotPay paid $193,000, FTC Act, FTC order, 2025.
- Training on user uploads without asking — $5.8 million, and you delete your AI. Ring paid $5.8 million [UNVERIFIED — secondary source], FTC Act, FTC, 2023, and the models were deleted.
- AI app that promises users cash they never get — $17 million. Cleo AI paid $17 million [UNVERIFIED — secondary source], FTC Act and ROSCA, FTC, 2025.
- Scraping faces off the internet in Europe — up to 4 percent of global revenue. Clearview AI was fined 30.5 million euros [UNVERIFIED — secondary source], GDPR, Dutch data protection authority, 2024.
- Training your AI on pirated books — up to $150,000 per book. Anthropic settled for $1.5 billion [UNVERIFIED — secondary source], Copyright Act, 2026.

What to do about them: get consent before you collect biometrics, voice recordings or kids' data. Never train on user uploads without asking. Never let the AI claim a professional role it does not hold. Never promise money the user will not get. Check the licence of every dataset you train on. And this is not legal advice — ask a lawyer before you ship a product that touches biometrics, children, or training data.

## Database: five commands to give the AI

From Walaa's video "AI will not protect your site unless you give it these commands". The AI builds the app fast but leaves the vulnerabilities, and the most dangerous ones are inside the database. These are instructions to give the AI, phrased as "make sure of" and "ask the AI to apply" — she does not give a verbatim prompt for each one.

- Row-level security — each user sees only their own rows. Ask the AI to enable it and write the policy, for example in Supabase: `ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;` and `CREATE POLICY own_rows ON bookings USING (user_id = auth.uid());`
- Time range constraint — for any app with appointment booking, so two people cannot book the same time for the same person or doctor. It needs the btree_gist extension: `EXCLUDE USING gist (doctor_id WITH =, during WITH &&)` for an overlapping time range.
- Soft delete plus audit triggers — for medical and financial apps in particular. Never delete a row outright; mark it with a deleted_at column so the row stays, and write an audit trigger that logs every edit and deletion, with who did it and when.
- Transaction plus idempotency key — so a payment happens once, even if the server faults, the network drops, or the payment gateway hangs or sends its notification twice. Either all the steps run, or none of them: `BEGIN; INSERT INTO payments (idempotency_key, ...) -- column is UNIQUE; UPDATE orders SET status = 'paid' ...; COMMIT;` That local transaction is only half the job. Send the same idempotency key to the payment provider as well — for example Stripe's Idempotency-Key header — so a retried request charges once at the provider, not just once in your database. And a local transaction alone never proves a charge happened: it only proves your own rows changed. The provider is the source of truth for whether money moved. Reconcile on a schedule: compare the provider's records (charge id, amount, status) against your local ledger, and flag any charge with no local order and any local order marked paid with no provider charge.
- Indexes — indexes reduce the load on the database. Without one it scans every row; with one it returns what was asked for directly. Ask the AI to apply composite indexes and partial indexes, with an index linked to tenant_id, for example: `CREATE INDEX ON bookings (tenant_id, created_at);`
- The biggest beginner mistake she names is empty columns: a table full of extra_1, extra_2, extra_3, extra_4 columns that are mostly NULL increases the load. Use one JSONB column instead, so the same table serves any tenant: `custom_fields` holding `{"blood_type": "O+"}` for one clinic, `{"hair_color": "brown"}` for a salon, `{"membership": "VIP"}` for a gym.

## Queries: never build SQL from strings

The videos do not cover this, and AI agents do it constantly when asked to build a complex search filter.

- Never build a query by joining user input into a SQL string. Use parameterised queries, or the ORM's typed query builder.
- Prisma's $queryRaw tagged template is NOT the trap: it parameterises interpolated values, so `await prisma.$queryRaw`SELECT * FROM users WHERE email = ${email}`` sends the email as a parameter, not as SQL text. That form is safe for values — do not flag it.
- The real traps are $queryRawUnsafe, which does not parameterise; Prisma.raw, which builds raw SQL fragments and is safe only for trusted, fixed fragments; dynamic identifiers, such as a table or column name from user input — parameterisation does not protect those, so allowlist them; and string concatenation, building SQL with + or a template literal outside the tagged template.
- Use Prisma.sql to build dynamic fragments with parameters, or stay on the typed client.
- Check every raw query in the codebase the way you check the twenty ways in: search for $queryRawUnsafe, Prisma.raw, and string-built SQL, and rewrite each one.

## Prove it leaks: the one-line console test

From Walaa's video about apps leaking other people's data. This is a detection test only — the video gives no fix. The fix is the row-level security above.

- Log in as User A, open DevTools, and paste this in the console, asking the AI for a snippet for your own endpoint: `fetch('/api/invoices/2').then(async r => console.log(r.status, await r.json()))`
- If it returns 200 with another user's data, the app leaks. In her demo the console returned `200` with another user's invoice, requested by user-a.
- Test a write the same way: `fetch('/api/invoices', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({tenant: 'tenant-b', amount: 1})}).then(async r => console.log(r.status, await r.json()))` — if it returns 201 with an invoice created under another tenant, the app leaks writes, and the evidence is the created record, not just the status.
- Test a delete the same way: `fetch('/api/invoices/2', {method: 'DELETE'}).then(async r => console.log(r.status))` and then read the invoice back — if the delete succeeds and the invoice is gone, the app leaks deletes, and the evidence is the missing record on the read-back, not just the delete status.
- The manual test — changing /api/invoices/1 to /api/invoices/2 in the address bar — is not enough. It only covers GET, and you have to change the ID by hand every time. The console test reaches POST and DELETE too, through the two tests above, each with its own evidence.
- Take a screenshot and ask the AI for a "Browser Console Test" to test the leak across users, and test the process manually too.

## How to run the audit

- Run the executable checks first: `python3 scripts/audit-vibecode.py <path-to-app>` from this repo, or copy the script into your project and run it there. It checks the greppable items — localStorage tokens, NEXT_PUBLIC_ / VITE_ secrets, $queryRaw interpolation and f-string SQL, Math.random tokens, alg none, source maps, an exposed .git, hardcoded secrets, servers bound to 0.0.0.0, and secrets split across lines — and exits non-zero on any failure. Add `--strict` to fail on warnings too. In `--strict` mode an unreadable path also fails the run: the scanner reports the missing coverage and withholds the release verdict, because a clean result over files it never read proves nothing — and that covers unreadable built JavaScript or CSS in output directories as well as paths the walk could not traverse (a directory it could not list, a broken link, a link escaping the scanned tree). When that fires, fix the permissions, exclude the path in writing with a reason, or re-run — do not ship on a partial scan. The scanner enforces the project boundary before it reads anything: a link pointing outside the project tree is removed from the scan inputs at walk time, so the file is never opened — flagging it is not enough, and the flagged file must never reach the reader. The exclusion is still recorded as a coverage finding, so a boundary-crossing link fails `--strict` with the verdict withheld instead of passing silently.
- For Python files the script parses the code instead of matching lines. It catches SQL built by concatenation across lines, triple-quoted f-string SQL, percent formatting and .format() with arguments, and a static SQL string extended with +=, and it does not flag a static f-string with no interpolation. Read the VIB-03 finding for the SQL, with its file and line. It also catches a secret whose value is split across lines or built by joining short fragments — read the VIB-12 finding for that secret, with its file and line. A file Python cannot parse falls back to the old line matching, so a syntax error does not silence the check. What parsing does not follow: SQL text built in another function, joined with "".join, or formatted from a variable holding the template.
- For TypeScript and JavaScript files the script joins each statement across lines before it checks it, using a small standard-library-only normalizer, so a query built by concatenation over several lines, a template literal holding SQL with an interpolated value, and a secret split over lines are all caught with the line the statement starts on. It also catches a secret in a template literal, which the single-line check cannot see at all. Read the VIB-03 finding for the SQL and the VIB-12 finding for the secret, each with its file and line. The normalizer is not a parser: it joins lines by brackets and template literals and by a line ending or starting with an operator, so a value built through an alias, a helper, or a computed property can still slip past it, and a string built with join or from a variable holding the template is not followed. If you copy the script on its own without its helper module, the TypeScript and JavaScript checks fall back to the old line matching, so a split statement is missed rather than the run failing.
- The script also flags a server bound to 0.0.0.0 as VIB-10. Read the finding, then confirm the server sits behind an authenticated reverse proxy, or bind it back to 127.0.0.1. The check is a warning, not a failure, because a container that must be reachable binds 0.0.0.0 on purpose, and an allowlist that names 0.0.0.0 is not a bind.
- The script finds the secret; it does not rotate it. When a secret finding fires, follow vibe-code-safety for what happens next: rotate the key immediately, revoke the old one, check the logs for use of the old key, give the replacement the least privilege it needs, and use a separate key per environment. That skill owns the process rules for secrets; this skill owns the executable checks, VIB-02, VIB-09 and VIB-12.
- The scanner redacts matched credentials: a finding shows the file, the line number, the check and the variable name, never the secret value — in text output, in JSON output, and in waived findings alike. But redaction is not a promise that an excerpt is safe to share: the line can still hold unrelated private data — another value, a name, an address — that the scanner does not recognise as a credential. Share a finding using its rule, file, line, and field name alone, and run the scanner with `--no-evidence` when you share output: findings still fire, and no excerpt is emitted at all. Excerpts are for local debugging only — never paste them, or the flagged source line, into a ticket or a CI comment.
- The script cannot check everything. The rest of the lists above still need the manual check: the IDOR console test, prompt injection, price-from-browser, SSRF allowlists and rate limits are not greppable.
- Paste the lists above into Claude Code as a check prompt, and ask it to check the app for all of them. Fix or waive each item in writing, with a reason.
- Run `/security-review` before every commit, and re-run the audit after every fix. A fix that breaks another check sends the work back.
- Block the launch on any failing item. Pair this skill with launch-security-checklist, which is the pre-launch gate, and with vibe-code-safety for the general rules.
- For the database checks, run them against a copy of the production schema with a second test account, never against live user data.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
