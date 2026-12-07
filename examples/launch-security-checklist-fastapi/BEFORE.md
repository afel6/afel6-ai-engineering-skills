# Before: what the checklist flagged

`app_before.py` is a small mock FastAPI app with four endpoints: signup,
ask (an AI question endpoint), go (a redirect) and upload. It is a
demonstration, not a real product. An agent following the
`launch-security-checklist` skill ran the checklist against it before
launch and found eight flaws. The launch was blocked until they were
fixed or waived in writing.

## The flaws, mapped to checklist items

| # | Flaw in `app_before.py` | Checklist item it breaks |
| --- | --- | --- |
| 1 | The API key is hardcoded in the source (`OPENAI_API_KEY = "sk-live-..."`) | Keep one list of every key and where it lives; run secret scanning on the repo. A key in source code is caught by scanning, and it is also visible to anyone who reads the repo. |
| 2 | The app binds to `0.0.0.0`, so it answers on every network interface | Keys and network exposure: a service that answers everywhere is reachable by everyone. (See the "Before you build" section of the `vibecode-security` skill for the localhost rule.) |
| 3 | Signup accepts any password, including `123` | Set a minimum password length and enforce it at signup. |
| 4 | No email confirmation; any address works instantly | Confirm every new email address before the account can be used. |
| 5 | `/ask` has no authentication at all | Limit every API key to your own domain or app ID, and do not let unauthenticated callers spend your key. |
| 6 | The key is used with no per-user limit, so one user can drain it | Same item as above: an unlimited key is a bill waiting to happen. |
| 7 | `/go` redirects to any URL, including an attacker's site | Restrict redirects to your own domain. |
| 8 | `/upload` has no size cap, so one upload can fill the storage | Cap upload sizes. |

## What the launch gate said

Eight flaws, no waivers recorded, so the launch was **blocked**. The
fixes are in `app_after.py`, and the item-by-item result is in
`AFTER.md`. Three checklist items (email confirmation, CAPTCHA on
signup, payment fraud checks) cannot be fixed in this file alone; they
are listed as still open in `AFTER.md`, with what they need.
