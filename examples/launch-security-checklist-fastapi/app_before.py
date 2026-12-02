"""Mock FastAPI app, BEFORE the launch-security-checklist skill.

This is a deliberately unsafe demo, written to show what the checklist
catches. Do not deploy it. Every flaw below maps to an item in
BEFORE.md, and the fixed version is in app_after.py.

Run the smoke check with:  python -m py_compile app_before.py
"""

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import RedirectResponse

# FLAW 1: the API key is hardcoded in the source code.
# Anyone who reads this file, or the repo, owns the key and the bill.
OPENAI_API_KEY = "sk-live-1234567890abcdef"

# FLAW 2: the app is served on 0.0.0.0, so it answers on every network
# interface, not just this machine.
HOST = "0.0.0.0"

app = FastAPI()


@app.post("/signup")
def signup(email: str, password: str):
    # FLAW 3: no password rules at all. "123" is accepted.
    # FLAW 4: no email confirmation. Any address works, instantly.
    return {"ok": True, "email": email}


@app.get("/ask")
def ask(question: str):
    # FLAW 5: no authentication. Anyone on the internet can call this,
    # and every call is billed to the hardcoded key above.
    # FLAW 6: the key is sent from the app to the model provider with no
    # server-side limit, so one user can drain it.
    return {"answer": "demo answer", "key_used": OPENAI_API_KEY[:5] + "..."}


@app.get("/go")
def go(next_url: str):
    # FLAW 7: open redirect. ?next=https://evil.example steals users.
    return RedirectResponse(url=next_url)


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    # FLAW 8: no upload size cap. One giant file can fill the storage.
    contents = await file.read()
    return {"filename": file.filename, "bytes": len(contents)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=8000)
