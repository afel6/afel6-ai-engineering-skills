# Example: launch-security-checklist on a mock FastAPI app

A small, worked demonstration of what it looks like when an agent
follows the `launch-security-checklist` skill. It is a demonstration,
not a measured result: no numbers here come from a real product.

## Files

- `app_before.py` — a tiny mock FastAPI app with deliberate flaws.
  Do not deploy it.
- `BEFORE.md` — the eight flaws the checklist flagged, each mapped to
  the checklist item it breaks. The launch was blocked.
- `app_after.py` — the same four endpoints with the fixes applied.
- `AFTER.md` — what changed, which checklist items each fix satisfies,
  and the items that stay open because they need a service or a setting
  outside the code (email confirmation, CAPTCHA, payment fraud checks,
  registrar lock).

## Try it

```bash
python -m py_compile app_before.py app_after.py
OPENAI_API_KEY="sk-test" python -c "import app_after; print('app_after imports cleanly')"
```

The after version refuses to start without `OPENAI_API_KEY` set, which
is deliberate: a missing key must fail loudly at startup, never
silently at the first user request.
