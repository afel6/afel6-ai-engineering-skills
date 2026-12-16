# Attack checklist

Fix or waive each item in writing, with a reason. Fixes are the standard mitigations (OWASP, framework docs).

## Senior-dev rules

Rules, not copy-and-paste prompts. These eight close most of the gap between a vibecoder and a senior dev, from Aidan Murphy's "vibecoder vs senior dev, ep. 1: security". They are rules, not copy-and-paste prompts — only the last one is a literal command.

- Put API keys in a server-side environment variable, with the `.env` file gitignored. Keys in frontend code or frontend env vars are public — the Vite docs say so, as cited in the video. Never prefix a server secret with NEXT_PUBLIC_ or VITE_ — that prefix bakes the variable into the frontend build, which is exactly how AI agents leak server secrets to the browser.
- Check every package on npm before you install it. The AI invents package names — about 6 percent of them, 6.1 percent [UNVERIFIED — secondary source] as shown on screen, citing an arXiv 2026 study — and a hallucinated name can be a malicious package.
- Keep the default permission prompts on, and use bypass mode only inside a container or a virtual machine. That is what the Claude Code docs say, as cited in the video.
- Put row-level security on every table, and test it from a second account. Testing as yourself proves nothing — you are the owner.
- Never roll your own auth. Use a proven provider, such as Supabase Auth or Clerk.
- Put Sentry on errors, and alert on failed-login spikes. Do not wait for users to tell you something broke.
- Keep backups with point-in-time recovery, and test the restore. GitLab in 2017 had five backup methods and none of them worked.
- Run `/security-review` before every commit.

## The 20 ways in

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

## The 20 pen-test attacks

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
