"""Regression tests for examples/launch-security-checklist-fastapi/app_after.py.

fastapi is not installed in this VM and CI runs plain unittest discovery,
so the test stubs the fastapi and pydantic modules in sys.modules BEFORE
importing app_after. The stubs are faithful enough to exercise the
module's own logic — require_api_key and validate_redirect_url — and
the /go endpoint through them, without running a server.

Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v
    python3 scripts/tests/test_launch_fastapi_example.py

What the suite proves: a request bearing the PROVIDER key is refused
with a 401, a request bearing the APP key passes, a request with no key
is refused, no error detail or response body contains either key value,
and /go refuses HTTP, non-443 ports, lookalike hosts, userinfo,
scheme-relative URLs and percent-encoded hosts while allowing plain
https URLs on the two allowlisted hosts. What it does not prove: that
the example behaves the same under real FastAPI — the stubs only stand
in for the framework — or that the provider key is safe anywhere else
in a real deployment. The example must still be valid FastAPI code:
check it with `python3 -m py_compile
examples/launch-security-checklist-fastapi/app_after.py`.
"""

import importlib.util
import os
import sys
import types
import unittest

APP_KEY = "app-test-key-9f2c1a"
PROVIDER_KEY = "sk-test-provider-7d4e8b"

os.environ["APP_API_KEY"] = APP_KEY
os.environ["OPENAI_API_KEY"] = PROVIDER_KEY

# --- Minimal fastapi / pydantic stubs, installed before the import. ---


class HTTPException(Exception):
    """Stand-in for fastapi.HTTPException, carrying status and detail."""

    def __init__(self, status_code, detail=None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class _FastAPI:
    def post(self, path):
        def decorator(fn):
            return fn

        return decorator

    def get(self, path):
        def decorator(fn):
            return fn

        return decorator


class UploadFile:
    def __init__(self, filename=""):
        self.filename = filename

    async def read(self, size=-1):
        return b""


def _depends(dependency):
    return dependency


def _header(default=""):
    return default


def _file(default=None):
    return default


class RedirectResponse:
    def __init__(self, url, status_code=307):
        self.url = url
        self.status_code = status_code


class BaseModel:
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


def _field(default=None, **kwargs):
    return default


fastapi = types.ModuleType("fastapi")
fastapi.FastAPI = _FastAPI
fastapi.Depends = _depends
fastapi.Header = _header
fastapi.HTTPException = HTTPException
fastapi.UploadFile = UploadFile
fastapi.File = _file
sys.modules["fastapi"] = fastapi

responses = types.ModuleType("fastapi.responses")
responses.RedirectResponse = RedirectResponse
sys.modules["fastapi.responses"] = responses

pydantic = types.ModuleType("pydantic")
pydantic.BaseModel = BaseModel
pydantic.Field = _field
sys.modules["pydantic"] = pydantic

APP_AFTER = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "examples",
    "launch-security-checklist-fastapi", "app_after.py"))

spec = importlib.util.spec_from_file_location("app_after", APP_AFTER)
app_after = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app_after)

require_api_key = app_after.require_api_key
validate_redirect_url = app_after.validate_redirect_url
go = app_after.go
ask = app_after.ask


class AuthTest(unittest.TestCase):
    def test_provider_key_is_refused(self):
        """A request bearing the PROVIDER key gets a 401."""
        with self.assertRaises(HTTPException) as ctx:
            require_api_key(authorization=f"Bearer {PROVIDER_KEY}")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_app_key_passes(self):
        """A request bearing the APP key passes with no exception."""
        result = require_api_key(authorization=f"Bearer {APP_KEY}")
        self.assertEqual(result, f"Bearer {APP_KEY}")

    def test_no_key_is_refused(self):
        """A request with no key gets a 401."""
        with self.assertRaises(HTTPException) as ctx:
            require_api_key(authorization="")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_wrong_key_is_refused(self):
        """A request bearing an unknown key gets a 401."""
        with self.assertRaises(HTTPException) as ctx:
            require_api_key(authorization="Bearer not-a-real-key")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_error_detail_contains_neither_key(self):
        """No 401 detail leaks either key value."""
        for header in (f"Bearer {PROVIDER_KEY}", f"Bearer {APP_KEY}", "", "Bearer wrong"):
            try:
                require_api_key(authorization=header)
            except HTTPException as exc:
                self.assertNotIn(APP_KEY, str(exc.detail))
                self.assertNotIn(PROVIDER_KEY, str(exc.detail))

    def test_ask_response_contains_neither_key(self):
        """The /ask response body contains neither key value."""
        body = ask(question="hello", _key=f"Bearer {APP_KEY}")
        self.assertNotIn(APP_KEY, str(body))
        self.assertNotIn(PROVIDER_KEY, str(body))

    def test_ask_is_wired_to_require_api_key(self):
        """The /ask endpoint's auth dependency is require_api_key."""
        import inspect

        params = inspect.signature(ask).parameters
        self.assertIs(params["_key"].default, require_api_key)


class RedirectTest(unittest.TestCase):
    def test_http_refused(self):
        self.assertFalse(validate_redirect_url("http://example.com/path"))

    def test_non_443_port_refused(self):
        self.assertFalse(validate_redirect_url("https://example.com:8080/path"))

    def test_443_port_allowed(self):
        self.assertTrue(validate_redirect_url("https://example.com:443/path"))

    def test_suffix_lookalike_refused(self):
        self.assertFalse(validate_redirect_url("https://example.com.evil.com/path"))

    def test_prefix_lookalike_refused(self):
        self.assertFalse(validate_redirect_url("https://evil-example.com/path"))

    def test_userinfo_lookalike_refused(self):
        self.assertFalse(validate_redirect_url("https://example.com@evil.com/path"))

    def test_userinfo_with_password_refused(self):
        self.assertFalse(
            validate_redirect_url("https://user:pass@example.com/path"))

    def test_scheme_relative_refused(self):
        self.assertFalse(validate_redirect_url("//example.com/path"))

    def test_empty_refused(self):
        self.assertFalse(validate_redirect_url(""))

    def test_percent_encoded_host_refused(self):
        self.assertFalse(
            validate_redirect_url("https://example.com%2eevil.com/path"))
        self.assertFalse(validate_redirect_url("https://%65xample.com/path"))

    def test_plain_https_allowed(self):
        self.assertTrue(validate_redirect_url("https://example.com/path"))
        self.assertTrue(validate_redirect_url("https://app.example.com/path"))

    def test_unparsable_port_refused(self):
        self.assertFalse(validate_redirect_url("https://example.com:abc/path"))

    def test_go_allows_and_refuses(self):
        """The /go endpoint redirects only for validated URLs."""
        response = go(next_url="https://app.example.com/welcome")
        self.assertEqual(response.url, "https://app.example.com/welcome")
        with self.assertRaises(HTTPException) as ctx:
            go(next_url="http://example.com/path")
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx:
            go(next_url="https://example.com@evil.com/path")
        self.assertEqual(ctx.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
