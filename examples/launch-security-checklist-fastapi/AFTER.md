# After: what changed, and what is still open

`app_after.py` is the same four endpoints, with the checklist fixes
applied. This file lists every change, which checklist item it
satisfies, and what the code alone cannot do.

## Changes, file by file

### `app_after.py`

- **The keys moved out of the source code** into environment
  variables, and the server refuses to start without both of them.
  There are two separate keys. `OPENAI_API_KEY` is the provider key:
  it is used only for server-side provider calls, and it is never
  compared against client input and never returned in a response, so
  a client cannot spend it and cannot learn it from this app.
  `APP_API_KEY` is the app credential clients send in the
  `Authorization` header to call `/ask`. A stolen app key can be
  rotated without touching the provider key. Satisfies: keep one list
  of every key and where it lives; run secret scanning on the repo.
- **The server binds to `127.0.0.1` instead of `0.0.0.0`.** Remote
  access goes through a reverse proxy that demands authentication.
  Satisfies: the network-exposure rule in the "Before you build" section of `vibecode-security`.
- **Signup now uses a Pydantic model with `password: str =
  Field(min_length=12)`.** Short passwords are refused at signup.
  Satisfies: set a minimum password length and enforce it at signup.
- **`/ask` now requires an `Authorization` header** (`require_api_key`)
  carrying the app credential `APP_API_KEY`. A request bearing the
  provider key `OPENAI_API_KEY` is refused with a 401, exactly like a
  request with no key: the provider key is not a client credential.
  Satisfies: limit every API key to your own domain or app ID; do not
  let unauthenticated callers spend your key.
- **`/go` only redirects to `example.com` or `app.example.com`, over
  HTTPS, with no userinfo and no port other than 443.** The check is
  the pure function `validate_redirect_url`: the hostname must match
  the allowlist exactly (no suffix matching, so `example.com.evil.com`
  and `evil-example.com` are refused), the scheme must be `https`,
  userinfo such as `example.com@evil.com` is refused, scheme-relative
  URLs are refused, and a hostname containing `%` is refused. Any
  other URL is refused with a 400. Satisfies: restrict redirects
  to your own domain.
- **`/upload` reads at most 5 MB plus one byte, and refuses anything
  over 5 MB with a 413.** Satisfies: cap upload sizes.

## Still open (honest list)

These checklist items need services or settings outside this file, so
the code does not pretend they are done:

- **Email confirmation** — needs a mail service. The signup response
  now returns `"email_confirmation": "pending"` instead of silently
  activating the account.
- **CAPTCHA on signup** — needs a CAPTCHA provider.
- **Leaked-password checks** — needs a breach list or provider.
- **Payment fraud checks** — this demo takes no payments; a real app
  must switch them on from the first transaction.
- **Registrar lock, branch protection, outdated-package alerts, and
  the signup-spike alert** — repository and infrastructure settings,
  not code. They are ticked in the launch record, not in this file.

## How to check the example

```bash
python -m py_compile app_before.py app_after.py
python -c "import app_after"   # needs APP_API_KEY and OPENAI_API_KEY set; it raises without either
```

`app_after.py` raises a clear error if `APP_API_KEY` or
`OPENAI_API_KEY` is not set, which is the intended behaviour: a
missing key must fail loudly at startup, never silently at the first
user request. Neither file is
deployed anywhere; this is a demonstration of the checklist, not a
measured result.
