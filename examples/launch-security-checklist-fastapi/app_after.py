"""Mock FastAPI app, AFTER the launch-security-checklist skill.

Same four endpoints as app_before.py, with the checklist fixes applied.
What the checklist cannot fix in code alone (email confirmation, CAPTCHA,
registrar lock, payment fraud checks) is listed honestly in AFTER.md.

Two separate keys, both required at startup:

- ``APP_API_KEY`` is the credential clients send in the Authorization
  header. It authenticates callers of this app and nothing else.
- ``OPENAI_API_KEY`` is the provider key. It is used only for
  server-side provider calls. It is never compared against client
  input, never returned in a response, and never leaves the server.
  A client that sends the provider key is refused, exactly like a
  client that sends no key at all.

Run the smoke check with:  python -m py_compile app_after.py
Set both keys before running the server:
  export APP_API_KEY="app-..."
  export OPENAI_API_KEY="sk-..."
"""

import os

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

# FIX 1: the keys live in the environment, never in the source code.
# The provider key is loaded at startup and used only for server-side
# provider calls. It is never compared against client input.
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY before starting the server.")

# FIX 1b: client authentication uses a separate app credential, never
# the provider key. A stolen app key can be rotated without touching
# the provider key, and the provider key is useless to a client even
# if it is leaked, because the server never accepts it as client auth.
APP_API_KEY = os.environ.get("APP_API_KEY")
if not APP_API_KEY:
    raise RuntimeError("Set APP_API_KEY before starting the server.")

# FIX 2: bind to localhost only. Remote access goes through a reverse
# proxy that demands authentication, never through 0.0.0.0.
HOST = "127.0.0.1"

# FIX 3: uploads are capped, so one file cannot fill the storage.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

# FIX 4: redirects are restricted to our own domain, over HTTPS only.
ALLOWED_REDIRECT_HOSTS = {"example.com", "app.example.com"}


def validate_redirect_url(next_url: str) -> bool:
    """Return True only if ``next_url`` is a safe redirect target.

    All of these must hold: the URL is not empty and not
    scheme-relative (``//host/path``); the scheme is https; the
    hostname matches the allowlist exactly, with no suffix matching;
    the port is absent or 443; the URL carries no userinfo or
    credentials; and the hostname contains no percent-encoding, which
    could hide a different host.
    """
    if not next_url or next_url.startswith("//"):
        return False
    from urllib.parse import urlparse

    try:
        parsed = urlparse(next_url)
        port = parsed.port
    except ValueError:
        # An unparsable port (for example "example.com:abc") is refused.
        return False
    if parsed.scheme != "https":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    host = parsed.hostname
    if host is None or "%" in host:
        return False
    if host not in ALLOWED_REDIRECT_HOSTS:
        return False
    if port is not None and port != 443:
        return False
    return True


app = FastAPI()


class SignupRequest(BaseModel):
    email: str
    # FIX 5: minimum password length, enforced at signup.
    password: str = Field(min_length=12)


def require_api_key(authorization: str = Header(default="")) -> str:
    # FIX 6: every call is authenticated against the app credential.
    # The provider key is never accepted here: a client that sends it
    # is refused, because the provider key is not a client credential.
    if authorization != f"Bearer {APP_API_KEY}":
        raise HTTPException(status_code=401, detail="Unauthorised")
    return authorization


@app.post("/signup")
def signup(body: SignupRequest):
    # Password length is enforced by the model above. Email confirmation
    # and CAPTCHA are still required before launch; they need a mail
    # service and a CAPTCHA provider, so they are not in this file.
    # See AFTER.md for the items that stay open.
    return {"ok": True, "email": body.email, "email_confirmation": "pending"}


@app.get("/ask")
def ask(question: str, _key: str = Depends(require_api_key)):
    return {"answer": "demo answer"}


@app.get("/go")
def go(next_url: str):
    # FIX 7: only redirects to our own domain, over HTTPS, with no
    # userinfo and no unexpected port, are allowed.
    if not validate_redirect_url(next_url):
        raise HTTPException(status_code=400, detail="Redirect refused")
    return RedirectResponse(url=next_url)


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    # FIX 8: the upload is refused before it is stored if it is too big.
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large")
    return {"filename": file.filename, "bytes": len(contents)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=8000)
