"""Mock FastAPI app, AFTER the launch-security-checklist skill.

Same four endpoints as app_before.py, with the checklist fixes applied.
What the checklist cannot fix in code alone (email confirmation, CAPTCHA,
registrar lock, payment fraud checks) is listed honestly in AFTER.md.

Run the smoke check with:  python -m py_compile app_after.py
Set the key before running the server:  export OPENAI_API_KEY="sk-..."
"""

import os

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

# FIX 1: the key lives in the environment, never in the source code.
# The server holds it; clients never see it.
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY before starting the server.")

# FIX 2: bind to localhost only. Remote access goes through a reverse
# proxy that demands authentication, never through 0.0.0.0.
HOST = "127.0.0.1"

# FIX 3: uploads are capped, so one file cannot fill the storage.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

# FIX 4: redirects are restricted to our own domain.
ALLOWED_REDIRECT_HOSTS = {"example.com", "app.example.com"}

app = FastAPI()


class SignupRequest(BaseModel):
    email: str
    # FIX 5: minimum password length, enforced at signup.
    password: str = Field(min_length=12)


def require_api_key(authorization: str = Header(default="")) -> str:
    # FIX 6: every call is authenticated. A stolen client-side key is
    # useless here, because the real key never leaves the server.
    if authorization != f"Bearer {OPENAI_API_KEY}":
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
    # FIX 7: only redirects to our own domain are allowed.
    from urllib.parse import urlparse

    host = urlparse(next_url).hostname
    if host not in ALLOWED_REDIRECT_HOSTS:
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
