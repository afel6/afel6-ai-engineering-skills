"""Case tables for test_max_w1.py: small projects, one planted fault each (NEW_BAD: files, check id)
and honest projects that must stay clean under --strict (HONEST). Data only; the values are made up."""

NEW_BAD = {'cors-fastapi-star-credentials': ({'backend/main.py': 'from fastapi import FastAPI\n'
                                                       'from fastapi.middleware.cors import CORSMiddleware\n'
                                                       'app = FastAPI(docs_url=None)\n'
                                                       'app.add_middleware(CORSMiddleware, allow_origins=["*"], '
                                                       'allow_credentials=True,\n'
                                                       '                   allow_methods=["*"], '
                                                       'allow_headers=["*"])\n'},
                                   'VIB-13'),
 'cors-starlette-regex-any': ({'backend/asgi.py': 'from starlette.applications import Starlette\n'
                                                  'from starlette.middleware import Middleware\n'
                                                  'from starlette.middleware.cors import CORSMiddleware\n'
                                                  'middleware = [\n'
                                                  '    Middleware(\n'
                                                  '        CORSMiddleware,\n'
                                                  '        allow_origin_regex=".*",\n'
                                                  '        allow_credentials=True,\n'
                                                  '    )\n'
                                                  ']\n'
                                                  'app = Starlette(middleware=middleware)\n'},
                              'VIB-13'),
 'cors-express-reflect-any': ({'server/app.js': "const cors = require('cors');\n"
                                                'app.use(cors({\n'
                                                '  origin: true,\n'
                                                '  credentials: true,\n'
                                                '}));\n'},
                              'VIB-13'),
 'cors-django-allow-all': ({'config/settings.py': 'import os\n'
                                                  "SECRET_KEY = os.environ['SECRET_KEY']\n"
                                                  'CORS_ALLOW_ALL_ORIGINS = True\n'
                                                  'CORS_ALLOW_CREDENTIALS = True\n'},
                           'VIB-13'),
 'cors-flask-star-credentials': ({'app.py': 'from flask import Flask\n'
                                            'from flask_cors import CORS\n'
                                            'app = Flask(__name__)\n'
                                            "CORS(app, origins='*', supports_credentials=True)\n"},
                                 'VIB-13'),
 'cors-manual-headers': ({'api/handler.js': 'export default function handler(req, res) {\n'
                                            "  res.setHeader('Access-Control-Allow-Origin', '*');\n"
                                            "  res.setHeader('Access-Control-Allow-Credentials', 'true');\n"
                                            '  res.status(200).json({ ok: true });\n'
                                            '}\n'},
                         'VIB-13'),
 'inner-html-user-notes': ({'frontend/src/views/BatchDetailView.jsx': 'export function BatchDetail({ batch }) {\n'
                                                                      '  return <dd className="notes" '
                                                                      'dangerouslySetInnerHTML={{ __html: '
                                                                      "batch.notes || 'No notes.' }} />;\n"
                                                                      '}\n'},
                           'VIB-14'),
 'inner-html-markdown': ({'src/components/Comment.tsx': "import { marked } from 'marked';\n"
                                                        'export const Comment = ({ comment }) => (\n'
                                                        '  <div\n'
                                                        '    className="comment"\n'
                                                        '    dangerouslySetInnerHTML={{\n'
                                                        '      __html: marked.parse(comment.body),\n'
                                                        '    }}\n'
                                                        '  />\n'
                                                        ');\n'},
                         'VIB-14'),
 'inner-html-template': ({'src/components/Hello.jsx': 'export const Hello = ({ user }) => <h1 '
                                                      'dangerouslySetInnerHTML={{ __html: `Welcome, '
                                                      '<b>${user.displayName}</b>` }} />;\n'},
                         'VIB-14'),
 'inner-html-state-object': ({'src/components/Preview.tsx': 'export function Preview() {\n'
                                                            "  const [html, setHtml] = useState('');\n"
                                                            '  const markup = { __html: html };\n'
                                                            '  return <section dangerouslySetInnerHTML={markup} />;\n'
                                                            '}\n'},
                             'VIB-14'),
 'fastapi-debug-true': ({'backend/main.py': 'from fastapi import FastAPI\n'
                                            'app = FastAPI(\n'
                                            "    title='Plant log',\n"
                                            '    debug=True,\n'
                                            '    docs_url="/docs",\n'
                                            '    openapi_url="/openapi.json",\n'
                                            ')\n'},
                        'VIB-15'),
 'flask-run-debug': ({'app.py': 'from flask import Flask\n'
                                'app = Flask(__name__)\n'
                                '\n'
                                "if __name__ == '__main__':\n"
                                "    app.run(host='127.0.0.1', port=5000, debug=True)\n"},
                     'VIB-15'),
 'django-debug-true': ({'mysite/settings.py': 'import os\n'
                                              "SECRET_KEY = os.environ['DJANGO_SECRET_KEY']\n"
                                              'DEBUG = True\n'
                                              "ALLOWED_HOSTS = ['plantlog.example']\n"},
                       'VIB-15'),
 'flask-config-debug': ({'wsgi.py': "from myapp import create_app\napp = create_app()\napp.config['DEBUG'] = True\n"},
                        'VIB-15'),
 'md5-password': ({'backend/security.py': 'import hashlib\n'
                                          '\n'
                                          'def hash_password(password: str) -> str:\n'
                                          '    return "md5$" + hashlib.md5(password.encode("utf-8")).hexdigest()\n'},
                  'VIB-16'),
 'sha256-salted-password': ({'backend/users.py': 'import hashlib\n'
                                                 '\n'
                                                 'def make_hash(password, salt):\n'
                                                 '    return hashlib.sha256((salt + '
                                                 'password).encode()).hexdigest()\n'},
                            'VIB-16'),
 'node-sha1-password': ({'server/users.js': "const crypto = require('crypto');\n"
                                            'function hashPassword(password) {\n'
                                            "  return crypto.createHash('sha1').update(password).digest('hex');\n"
                                            '}\n'
                                            'module.exports = { hashPassword };\n'},
                        'VIB-16'),
 'django-md5-hasher': ({'config/settings.py': 'import os\n'
                                              "SECRET_KEY = os.environ['K']\n"
                                              'PASSWORD_HASHERS = [\n'
                                              "    'django.contrib.auth.hashers.MD5PasswordHasher',\n"
                                              ']\n'},
                       'VIB-16'),
 'hashlib-new-md5-pwd': ({'legacy/auth.py': 'import hashlib\n'
                                            '\n'
                                            'def check(user, pwd):\n'
                                            "    return hashlib.new('md5', pwd.encode()).hexdigest() == "
                                            'user.password_hash\n'},
                         'VIB-16'),
 'cookie-flags-off': ({'backend/main.py': 'COOKIE_NAME = "plantlog_session"\n'
                                          '\n'
                                          'def set_session(response, token):\n'
                                          '    response.set_cookie(\n'
                                          '        COOKIE_NAME,\n'
                                          '        token,\n'
                                          '        max_age=3600,\n'
                                          '        httponly=False,\n'
                                          '        secure=False,\n'
                                          '        samesite="none",\n'
                                          '    )\n'},
                      'VIB-17'),
 'cookie-no-flags-py': ({'web/login.py': 'def finish_login(response, session_id):\n'
                                         "    response.set_cookie('session_id', session_id)\n"
                                         '    return response\n'},
                        'VIB-17'),
 'cookie-no-flags-express': ({'server/login.js': 'function finish(res, jwt) {\n'
                                                 "  res.cookie('token', jwt);\n"
                                                 "  res.redirect('/');\n"
                                                 '}\n'},
                             'VIB-17'),
 'cookie-express-httponly-false': ({'server/login.ts': 'export function finish(res, sid: string) {\n'
                                                       "  res.cookie('sid', sid, {\n"
                                                       '    httpOnly: false,\n'
                                                       '    secure: true,\n'
                                                       "    sameSite: 'lax',\n"
                                                       '  });\n'
                                                       '}\n'},
                                   'VIB-17'),
 'cookie-raw-header': ({'api/login.js': 'export default function handler(req, res) {\n'
                                        "  res.setHeader('Set-Cookie', `session=${makeSession(req)}; Path=/; "
                                        'Max-Age=3600`);\n'
                                        '  res.status(200).end();\n'
                                        '}\n'},
                       'VIB-17'),
 'django-session-cookie-insecure': ({'config/settings.py': 'import os\n'
                                                           "SECRET_KEY = os.environ['K']\n"
                                                           'SESSION_COOKIE_SECURE = False\n'
                                                           'SESSION_COOKIE_HTTPONLY = False\n'},
                                    'VIB-17')}

HONEST = {'fastapi-scrypt-session': {'backend/plantlog/security.py': '"""Passwords: scrypt with a random salt. Sessions: a '
                                                            'random id, only its SHA-256 is stored."""\n'
                                                            'import base64\n'
                                                            'import hashlib\n'
                                                            'import hmac\n'
                                                            'import secrets\n'
                                                            '\n'
                                                            'SCRYPT_N = 2**15\n'
                                                            '\n'
                                                            '\n'
                                                            'def hash_password(password: str) -> str:\n'
                                                            '    salt = secrets.token_bytes(16)\n'
                                                            '    digest = hashlib.scrypt(password.encode("utf-8"), '
                                                            'salt=salt, n=SCRYPT_N, r=8, p=1, maxmem=128 * 1024 * '
                                                            '1024)\n'
                                                            '    return "scrypt$" + base64.b64encode(salt).decode() '
                                                            '+ "$" + base64.b64encode(digest).decode()\n'
                                                            '\n'
                                                            '\n'
                                                            'def verify_password(password: str, stored: str) -> '
                                                            'bool:\n'
                                                            '    _, salt_b64, digest_b64 = stored.split("$")\n'
                                                            '    actual = hashlib.scrypt(password.encode("utf-8"), '
                                                            'salt=base64.b64decode(salt_b64), n=SCRYPT_N, r=8, p=1,\n'
                                                            '                            maxmem=128 * 1024 * 1024)\n'
                                                            '    return hmac.compare_digest(actual, '
                                                            'base64.b64decode(digest_b64))\n'
                                                            '\n'
                                                            '\n'
                                                            'def new_session_token() -> str:\n'
                                                            '    return secrets.token_urlsafe(32)\n'
                                                            '\n'
                                                            '\n'
                                                            'def token_digest(token: str) -> str:\n'
                                                            '    return '
                                                            'hashlib.sha256(token.encode("utf-8")).hexdigest()\n',
                            'backend/plantlog/main.py': 'from fastapi import FastAPI, Response\n'
                                                        'from fastapi.middleware.cors import CORSMiddleware\n'
                                                        '\n'
                                                        'from .config import settings\n'
                                                        'from .security import new_session_token\n'
                                                        '\n'
                                                        'COOKIE_NAME = "plantlog_session"\n'
                                                        '\n'
                                                        '\n'
                                                        'def create_app() -> FastAPI:\n'
                                                        '    app = FastAPI(title="Plant log", docs_url=None, '
                                                        'redoc_url=None, openapi_url=None)\n'
                                                        '    app.add_middleware(\n'
                                                        '        CORSMiddleware,\n'
                                                        '        allow_origins=settings.cors_origins,\n'
                                                        '        allow_credentials=True,\n'
                                                        '        allow_methods=["GET", "POST"],\n'
                                                        '        allow_headers=["X-CSRF-Token"],\n'
                                                        '    )\n'
                                                        '\n'
                                                        '    @app.post("/api/login")\n'
                                                        '    def login(response: Response):\n'
                                                        '        token = new_session_token()\n'
                                                        '        response.set_cookie(\n'
                                                        '            COOKIE_NAME,\n'
                                                        '            token,\n'
                                                        '            max_age=3600,\n'
                                                        '            httponly=True,\n'
                                                        '            secure=settings.cookie_secure,\n'
                                                        '            samesite="lax",\n'
                                                        '            path="/",\n'
                                                        '        )\n'
                                                        '        return {"ok": True}\n'
                                                        '\n'
                                                        '    return app\n',
                            'backend/plantlog/config.py': 'import os\n'
                                                          'from dataclasses import dataclass\n'
                                                          '\n'
                                                          '\n'
                                                          '@dataclass(frozen=True)\n'
                                                          'class Settings:\n'
                                                          '    cors_origins: list\n'
                                                          '    cookie_secure: bool\n'
                                                          '    database_url: str\n'
                                                          '\n'
                                                          '\n'
                                                          'settings = Settings(\n'
                                                          '    cors_origins=[o for o in '
                                                          'os.environ.get("PLANTLOG_ORIGINS", "").split(",") if o],\n'
                                                          '    '
                                                          'cookie_secure=os.environ.get("PLANTLOG_COOKIE_SECURE", '
                                                          '"1") == "1",\n'
                                                          '    database_url=os.environ["PLANTLOG_DATABASE_URL"],\n'
                                                          ')\n'},
 'express-session-allowlist': {'server/app.js': "const express = require('express');\n"
                                                "const session = require('express-session');\n"
                                                "const cors = require('cors');\n"
                                                'const app = express();\n'
                                                "const allowed = (process.env.ALLOWED_ORIGINS || '').split(',');\n"
                                                'app.use(cors({ origin: allowed, credentials: true }));\n'
                                                'app.use(session({\n'
                                                '  secret: process.env.SESSION_SECRET,\n'
                                                '  resave: false,\n'
                                                '  saveUninitialized: false,\n'
                                                '  cookie: { httpOnly: true, secure: process.env.NODE_ENV === '
                                                "'production', sameSite: 'lax' },\n"
                                                '}));\n'
                                                "app.listen(3000, '127.0.0.1');\n"},
 'react-sanitised-html': {'src/components/Post.tsx': "import DOMPurify from 'dompurify';\n"
                                                     "const FOOTER = '&copy; 2026 Plant log';\n"
                                                     'export function Post({ post }: { post: { body: string } }) {\n'
                                                     '  return <article dangerouslySetInnerHTML={{ __html: '
                                                     'DOMPurify.sanitize(post.body) }} />;\n'
                                                     '}\n'
                                                     'export function Footer() {\n'
                                                     '  return <footer dangerouslySetInnerHTML={{ __html: FOOTER }} '
                                                     '/>;\n'
                                                     '}\n'
                                                     'export function Legal() {\n'
                                                     "  return <p dangerouslySetInnerHTML={{ __html: 'Terms &amp; "
                                                     "conditions apply.' }} />;\n"
                                                     '}\n',
                          'src/components/JsonLd.tsx': 'export function JsonLd({ data }: { data: object }) {\n'
                                                       '  return (\n'
                                                       '    <script\n'
                                                       '      type="application/ld+json"\n'
                                                       '      dangerouslySetInnerHTML={{ __html: '
                                                       "JSON.stringify(data).replace(/</g, '\\\\u003c') }}\n"
                                                       '    />\n'
                                                       '  );\n'
                                                       '}\n'},
 'django-settings-env': {'config/settings.py': 'import os\n'
                                               "SECRET_KEY = os.environ['DJANGO_SECRET_KEY']\n"
                                               "DEBUG = os.environ.get('DJANGO_DEBUG', '0') == '1'\n"
                                               "ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', "
                                               "'').split(',')\n"
                                               'SESSION_COOKIE_SECURE = True\n'
                                               'SESSION_COOKIE_HTTPONLY = True\n'
                                               'CSRF_COOKIE_SECURE = True\n'
                                               "CORS_ALLOWED_ORIGINS = ['https://app.plantlog.example']\n"
                                               'CORS_ALLOW_CREDENTIALS = True\n'
                                               'PASSWORD_HASHERS = [\n'
                                               "    'django.contrib.auth.hashers.Argon2PasswordHasher',\n"
                                               "    'django.contrib.auth.hashers.PBKDF2PasswordHasher',\n"
                                               ']\n'
                                               "DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', "
                                               "'NAME': os.environ['DB_NAME'],\n"
                                               "                         'PASSWORD': os.environ['DB_PASSWORD'], "
                                               "'HOST': os.environ['DB_HOST']}}\n",
                         'config/settings_dev.py': 'from .settings import *  # noqa\n'
                                                   'DEBUG = True\n'
                                                   'SESSION_COOKIE_SECURE = False\n'},
 'flask-debug-from-env': {'app.py': 'import os\n'
                                    'from flask import Flask\n'
                                    'app = Flask(__name__)\n'
                                    'app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=True, '
                                    "SESSION_COOKIE_SAMESITE='Lax')\n"
                                    '\n'
                                    "@app.get('/healthz')\n"
                                    'def healthz():\n'
                                    "    return {'ok': True}\n"
                                    '\n'
                                    "if __name__ == '__main__':\n"
                                    "    app.run(host='127.0.0.1', port=5000, debug=os.environ.get('FLASK_DEBUG') == "
                                    "'1')\n"},
 'hashes-not-passwords': {'app/etag.py': 'import hashlib\n'
                                         'import hmac\n'
                                         '\n'
                                         'def etag(body: bytes) -> str:\n'
                                         '    return hashlib.md5(body, usedforsecurity=False).hexdigest()\n'
                                         '\n'
                                         'def cache_key(url: str) -> str:\n'
                                         "    return hashlib.sha1(url.encode('utf-8')).hexdigest()\n"
                                         '\n'
                                         'def gravatar(email: str) -> str:\n'
                                         "    return 'https://www.gravatar.com/avatar/' + "
                                         'hashlib.md5(email.strip().lower().encode()).hexdigest()\n'
                                         '\n'
                                         'def webhook_ok(secret: bytes, body: bytes, signature: str) -> bool:\n'
                                         '    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()\n'
                                         '    return hmac.compare_digest(expected, signature)\n'
                                         '\n'
                                         'def reset_token_digest(token: str) -> str:\n'
                                         '    return hashlib.sha256(token.encode()).hexdigest()\n',
                          'app/pwned.py': 'import hashlib\n'
                                          '\n'
                                          'def pwned_range(password: str):\n'
                                          '    """k-anonymity lookup: only the first 5 hex characters of the SHA-1 '
                                          'leave this process."""\n'
                                          "    digest = hashlib.sha1(password.encode('utf-8')).hexdigest().upper()\n"
                                          '    return digest[:5], digest[5:]\n',
                          'src/lib/hash.ts': "import { createHash, pbkdf2Sync, randomBytes } from 'node:crypto';\n"
                                             'export const fileDigest = (buf: Buffer) => '
                                             "createHash('md5').update(buf).digest('hex');\n"
                                             'export const apiKeyDigest = (apiKey: string) => '
                                             "createHash('sha256').update(apiKey).digest('hex');\n"
                                             'export function hashPassword(password: string) {\n'
                                             '  const salt = randomBytes(16);\n'
                                             '  return pbkdf2Sync(password, salt, 600000, 32, '
                                             "'sha256').toString('hex');\n"
                                             '}\n'},
 'public-api-wildcard-cors': {'api/main.py': 'from fastapi import FastAPI\n'
                                             'from fastapi.middleware.cors import CORSMiddleware\n'
                                             '\n'
                                             "app = FastAPI(title='Open tide tables')\n"
                                             "app.add_middleware(CORSMiddleware, allow_origins=['*'], "
                                             "allow_methods=['GET'])\n"
                                             '\n'
                                             "@app.get('/tides/{station}')\n"
                                             'def tides(station: str):\n'
                                             "    return {'station': station, 'tides': []}\n",
                              'edge/worker.js': 'export default {\n'
                                                '  async fetch(request) {\n'
                                                "    const res = await fetch('https://tides.example.org/v1/today');\n"
                                                '    const out = new Response(res.body, res);\n'
                                                "    out.headers.set('Access-Control-Allow-Origin', '*');\n"
                                                '    return out;\n'
                                                '  },\n'
                                                '};\n'},
 'fastapi-docs-gated': {'service/app.py': 'from fastapi import FastAPI\n'
                                          'from .settings import settings\n'
                                          '\n'
                                          'app = FastAPI(\n'
                                          '    debug=settings.debug,\n'
                                          "    docs_url='/docs' if settings.environment != 'production' else None,\n"
                                          '    redoc_url=None,\n'
                                          ')\n',
                        'service/settings.py': 'import os\n'
                                               'class Settings:\n'
                                               "    debug = os.getenv('SERVICE_DEBUG', 'false').lower() == 'true'\n"
                                               "    environment = os.getenv('SERVICE_ENV', 'production')\n"
                                               'settings = Settings()\n'},
 'node-pg-bcrypt': {'server/auth.ts': "import bcrypt from 'bcrypt';\n"
                                      "import { pool } from './db';\n"
                                      'export async function login(req, res) {\n'
                                      '  const { rows } = await pool.query(\n'
                                      "    'SELECT id, password_hash FROM accounts WHERE email = $1',\n"
                                      '    [req.body.email],\n'
                                      '  );\n'
                                      '  const ok = rows[0] && (await bcrypt.compare(req.body.password, '
                                      'rows[0].password_hash));\n'
                                      "  if (!ok) return res.status(401).json({ error: 'invalid' });\n"
                                      "  res.cookie('sid', await newSession(rows[0].id), {\n"
                                      '    httpOnly: true,\n'
                                      '    secure: true,\n'
                                      "    sameSite: 'lax',\n"
                                      '    maxAge: 3600 * 1000,\n'
                                      '  });\n'
                                      '  res.json({ ok: true });\n'
                                      '}\n',
                    'server/db.ts': "import { Pool } from 'pg';\n"
                                    'export const pool = new Pool({ connectionString: process.env.DATABASE_URL '
                                    '});\n'},
 'non-session-cookies': {'server/prefs.js': 'function setTheme(req, res) {\n'
                                            "  res.cookie('theme', req.body.theme === 'dark' ? 'dark' : 'light', { "
                                            'maxAge: 31536000000 });\n'
                                            "  res.cookie('XSRF-TOKEN', req.csrfToken(), { secure: true, sameSite: "
                                            "'strict' });\n"
                                            '  res.sendStatus(204);\n'
                                            '}\n'
                                            'module.exports = { setTheme };\n',
                         'web/prefs.py': 'def set_language(response, lang: str):\n'
                                         "    response.set_cookie('lang', lang, max_age=31536000)\n"
                                         '    return response\n'
                                         '\n'
                                         'def set_csrf(response, csrf_token: str):\n'
                                         "    response.set_cookie('csrf_token', csrf_token, secure=True, "
                                         "samesite='strict')\n"
                                         '    return response\n'},
 'supabase-anon-client': {'src/lib/supabase.ts': "import { createClient } from '@supabase/supabase-js';\n"
                                                 'export const supabase = createClient(\n'
                                                 '  import.meta.env.VITE_SUPABASE_URL,\n'
                                                 '  import.meta.env.VITE_SUPABASE_ANON_KEY,\n'
                                                 ');\n',
                          'src/lib/prefs.ts': "const SIDEBAR_KEY = 'sidebar-collapsed';\n"
                                              'export const loadSidebar = () => localStorage.getItem(SIDEBAR_KEY) '
                                              "=== '1';\n"
                                              'export const saveSidebar = (v: boolean) => '
                                              "localStorage.setItem(SIDEBAR_KEY, v ? '1' : '0');\n",
                          'vite.config.ts': "import { defineConfig } from 'vite';\n"
                                            'export default defineConfig({ build: { sourcemap: false } });\n'},
 'sql-rls-and-view': {'supabase/migrations/20261101_bookings.sql': 'CREATE EXTENSION IF NOT EXISTS btree_gist;\n'
                                                                   'CREATE TABLE bookings (\n'
                                                                   '  id uuid PRIMARY KEY DEFAULT '
                                                                   'gen_random_uuid(),\n'
                                                                   '  user_id uuid NOT NULL,\n'
                                                                   '  doctor_id uuid NOT NULL,\n'
                                                                   '  during tstzrange NOT NULL,\n'
                                                                   '  EXCLUDE USING gist (doctor_id WITH =, during '
                                                                   'WITH &&)\n'
                                                                   ');\n'
                                                                   'ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;\n'
                                                                   'CREATE POLICY own_rows ON bookings USING '
                                                                   '(user_id = auth.uid());\n'
                                                                   'CREATE VIEW upcoming_bookings\n'
                                                                   '  WITH (security_invoker = true) AS\n'
                                                                   '  SELECT id, doctor_id, during FROM bookings '
                                                                   'WHERE lower(during) > now();\n'},
 'sqlalchemy-bound': {'reports/queries.py': 'from sqlalchemy import text\n'
                                            '\n'
                                            'MONTHLY = text(\n'
                                            '    "SELECT date_trunc(\'month\', made_on) AS month, count(*) AS n "\n'
                                            '    "FROM batches WHERE owner_id = :owner GROUP BY 1 ORDER BY 1"\n'
                                            ')\n'
                                            '\n'
                                            'def monthly(conn, owner_id: int):\n'
                                            "    return conn.execute(MONTHLY, {'owner': owner_id}).all()\n"
                                            '\n'
                                            'def by_status(conn, statuses):\n'
                                            "    marks = ', '.join('?' for _ in statuses)\n"
                                            "    return conn.exec_driver_sql('SELECT id FROM batches WHERE status IN "
                                            "(' + marks + ')', tuple(statuses))\n"},
 'arabic-cjk-project': {'src/الصفحات/تسجيل.tsx': "export const labels = { email: 'البريد الإلكتروني', password: "
                                                 "'كلمة المرور' };\n"
                                                 'export function نموذج() { return '
                                                 '<form><label>{labels.email}</label></form>; }\n',
                        'src/页面/登录.ts': "export const title = '登录';\nexport const hint = '请输入密码';\n",
                        'backend/ملاحظات.py': "# ملاحظات الدفعة\nGREETING = 'مرحبا'\n"},
 'crlf-and-bom': {'src/config.ts': '\ufeffexport const apiBase = import.meta.env.VITE_API_BASE_URL;\r\n'
                                   'export const retry = 3;\r\n',
                  'server/run.py': 'import uvicorn\r\n'
                                   '\r\n'
                                   "if __name__ == '__main__':\r\n"
                                   "    uvicorn.run('app:app', host='127.0.0.1', port=8000)\r\n"},
 'client-fetch-with-cookie': {'src/api.js': "export async function api(path, { method = 'GET', body, csrf } = {}) {\n"
                                            "  const headers = { Accept: 'application/json' };\n"
                                            "  if (csrf) headers['X-CSRF-Token'] = csrf;\n"
                                            '  const res = await fetch(path, { method, headers, credentials: '
                                            "'same-origin', body: body && JSON.stringify(body) });\n"
                                            '  if (!res.ok) throw new Error(`request failed: ${res.status}`);\n'
                                            '  return res.json();\n'
                                            '}\n',
                              'src/id.js': 'export const newIdempotencyKey = () => crypto.randomUUID();\n'}}
