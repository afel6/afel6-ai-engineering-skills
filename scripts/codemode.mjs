#!/usr/bin/env node
/**
 * MCP Code Mode bridge CLI — zero-dependency Node implementation.
 *
 * Reconciled security model:
 *   - Mandatory SHA-256 pinning (servers/.pins.json covers every
 *     ./servers/<server>/<tool>.ts and servers/.servers.json); fails closed
 *     with exit 2 on MISSING_PINS or HASH_DRIFT. No --no-verify-pin flag.
 *   - Monotonic policy tightening (tightenPolicy): servers/.servers.json is
 *     the immutable floor; caller --config can only add denyTools /
 *     privilegedTools or narrow allowedTools, never escalate callerRole.
 *   - Path traversal guard (isSafeName + resolved containment): refuses
 *     unsafe server/tool names with UNSAFE_NAME; skips unsafe tools during
 *     generate with a stderr warning.
 *   - OS sandbox via anthropics/sandbox-runtime (srt, Apache-2.0): exec and
 *     call --filter run under srt (no network, denyRead home + project root +
 *     credential dirs, allowWrite scratch temp only). Fails closed with exit 2
 *     (NO_OS_SANDBOX) when srt is absent or unprovisioned unless explicit
 *     --os-sandbox none (which prints a stderr warning). Declarative call
 *     (--where, --index, --full) runs zero JS eval.
 *   - Real delta-RSS + Buffer.alloc guards and full process-tree kill
 *     (taskkill /T /F on Windows, -pid on POSIX).
 *   - Privacy tokeniser: gitleaks-attributed (MIT) secret shapes + Unicode /
 *     Arabic emails, Luhn credit cards (before phone), IBANs, JWTs, SSNs,
 *     phones, plus post-scrub raw and base64-decoded leak verification.
 *   - Proxy support: honours HTTPS_PROXY / HTTP_PROXY via NODE_USE_ENV_PROXY=1.
 *
 * Windows-safe: resolves against --root (never process.cwd()) and reports
 * all paths with forward slashes (/).
 */

import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DEFAULT_ROOT = path.resolve(__dirname, "..");

export const MAX_TIMEOUT_MS = 5 * 60 * 1000; // 5 minutes per skill
export const DEFAULT_TIMEOUT_MS = MAX_TIMEOUT_MS;
export const DEFAULT_MEMORY_MB = 128;
export const MIN_MEMORY_MB = 16;
export const MAX_MEMORY_MB = 2048;
export const DEFAULT_PREVIEW_LIMIT = 5;

const SAFE_NAME_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/;

const DEFAULT_PRIVATE_FIELDS = new Set([
  "email",
  "emails",
  "phone",
  "phonenumber",
  "phone_number",
  "mobile",
  "ssn",
  "password",
  "secret",
  "token",
  "apikey",
  "api_key",
  "authorization",
  "creditcard",
  "credit_card",
  "card",
  "card_number",
  "iban",
  "jwt",
  "private_key",
  "privatekey",
  "client_secret",
  "access_token",
  "refresh_token",
  "connection_string",
]);

// Unicode-aware email (supports Arabic and non-ASCII local/domain parts)
const EMAIL_RE = /(?<![\p{L}\p{N}._%+-])[\p{L}\p{N}._%+-]+@[\p{L}\p{N}.-]+\.[\p{L}]{2,}(?![\p{L}\p{N}])/gu;
// Luhn-checked payment card candidate (run BEFORE PHONE_RE so cards are not misread as phones)
const CARD_RE = /(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])/g;
const IBAN_RE = /\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b/g;
const JWT_RE = /\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b/g;
const SSN_RE = /\b\d{3}-\d{2}-\d{4}\b/g;
const PHONE_RE = /(?<!\w)(?:\+?\d{1,3}[-.\s]?)?(?:\(\d{2,4}\)|\d{2,4})[-.\s]\d{3,4}[-.\s]\d{3,4}(?!\w)/g;
// Proper credential shapes (gitleaks MIT, https://github.com/gitleaks/gitleaks config/gitleaks.toml)
// Scoped by exact prefix + length so ordinary words and docs URLs starting with sk/pk survive unchanged.
const BEARER_RE = /\b(?:Bearer\s+[A-Za-z0-9._\-]{20,}|(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{24,}|sk-ant-[A-Za-z0-9_\-]{20,}|sk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{20,}|sk-[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_\-]{20,}|AIza[0-9A-Za-z_\-]{35})\b/g;
const EXTRA_SECRET_RES = [
  /\b(?:A3T[A-Z0-9]|AKIA|ASIA|ABIA|ACCA)[A-Z2-7]{16}\b/g,
  /\bgithub_pat_[A-Za-z0-9_]{22,}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{36,}\b/g,
  /\bxox[abposr]-[A-Za-z0-9-]{10,}\b/g,
];
const PEM_RE = /-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----[\s\S]*?(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|$)/g;
const KV_SECRET_RE = /\b((?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|client[_-]?secret)\s*[=:]\s*)([^\s;,&"']{6,})/gi;
const BASE64_BLOB_RE = /[A-Za-z0-9+/_-]{20,}={0,2}/g;
// Base64 broken into lines, as mail bodies are (76 characters a line): a full line, then more lines, each after a line
// break. The break is matched as it stands in a string (\n, \r\n) and as JSON text writes it (a backslash and n).
const BASE64_LINE_BREAK = "(?:\\r?\\n|\\\\r\\\\n|\\\\n)";
// The lookbehind keeps a search from starting again inside a long unbroken value (quadratic time without it).
const BASE64_WRAPPED_RE = new RegExp(
  "(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}(?:" + BASE64_LINE_BREAK + "[A-Za-z0-9+/]+={0,2})+", "g");
const BASE64_LINE_BREAK_RE = new RegExp(BASE64_LINE_BREAK, "g");
// Only this many characters of one encoded value are decoded and read; the rest of a longer value is not.
const ENCODED_SCAN_MAX = 262144;
const ENCODED_TEXT_MIN = 12;
const UNPRINTABLE_RE = /[\x00-\x08\x0e-\x1f\x7f\ufffd]+/g;

export class BridgeError extends Error {
  constructor(code, message, details = null) {
    super(message);
    this.name = "BridgeError";
    this.code = code;
    this.details = details;
  }
}

export function toPosix(p) {
  return String(p).replace(/\\/g, "/");
}

function relPosix(root, target) {
  return toPosix(path.relative(root, target));
}

function resolveRoot(rawRoot) {
  const root = rawRoot ? path.resolve(rawRoot) : DEFAULT_ROOT;
  if (!fs.existsSync(root) || !fs.statSync(root).isDirectory()) {
    throw new BridgeError("INVALID_ROOT", `root is not a directory: ${toPosix(root)}`);
  }
  return root;
}

export function isSafeName(name) {
  return (
    typeof name === "string" &&
    SAFE_NAME_RE.test(name) &&
    !name.includes("..") &&
    !name.includes("/") &&
    !name.includes("\\")
  );
}

// ---------------------------------------------------------------------------
// Static .ts tool file parser (never executes untrusted tool files)
// ---------------------------------------------------------------------------

function findMatchingBrace(text, openIdx) {
  let depth = 0;
  let i = openIdx;
  while (i < text.length) {
    const ch = text[i];
    if (ch === "'" || ch === '"' || ch === "`") {
      const q = ch;
      i += 1;
      while (i < text.length && text[i] !== q) {
        if (text[i] === "\\") i += 1;
        i += 1;
      }
    } else if (ch === "/" && text[i + 1] === "/") {
      while (i < text.length && text[i] !== "\n") i += 1;
    } else if (ch === "/" && text[i + 1] === "*") {
      const end = text.indexOf("*/", i + 2);
      i = end === -1 ? text.length : end + 1;
    } else if (ch === "{") {
      depth += 1;
    } else if (ch === "}") {
      depth -= 1;
      if (depth === 0) return i;
    }
    i += 1;
  }
  return -1;
}

function extractFieldRaw(objText, field) {
  let depth = 0;
  let i = 0;
  const keyRe = new RegExp(`^${field}\\s*:`);
  while (i < objText.length) {
    const ch = objText[i];
    if (ch === "'" || ch === '"' || ch === "`") {
      const q = ch;
      i += 1;
      while (i < objText.length && objText[i] !== q) {
        if (objText[i] === "\\") i += 1;
        i += 1;
      }
    } else if (ch === "/" && objText[i + 1] === "/") {
      while (i < objText.length && objText[i] !== "\n") i += 1;
    } else if (ch === "/" && objText[i + 1] === "*") {
      const end = objText.indexOf("*/", i + 2);
      i = end === -1 ? objText.length : end + 1;
    } else if (ch === "{") {
      depth += 1;
    } else if (ch === "}") {
      depth -= 1;
    } else if (depth === 1) {
      const prev = i === 0 ? "" : objText[i - 1];
      if (!/[A-Za-z0-9_$]/.test(prev)) {
        const m = keyRe.exec(objText.slice(i));
        if (m) {
          let start = i + m[0].length;
          while (start < objText.length && /\s/.test(objText[start])) start += 1;
          if (objText[start] === "{") {
            const end = findMatchingBrace(objText, start);
            return end === -1 ? objText.slice(start) : objText.slice(start, end + 1);
          }
          if (objText[start] === "[") {
            const end = objText.indexOf("]", start);
            return end === -1 ? objText.slice(start) : objText.slice(start, end + 1);
          }
          if (objText[start] === '"' || objText[start] === "'" || objText[start] === "`") {
            const q = objText[start];
            let end = start + 1;
            while (end < objText.length && objText[end] !== q) {
              if (objText[end] === "\\") end += 1;
              end += 1;
            }
            return objText.slice(start, end + 1);
          }
        }
      }
    }
    i += 1;
  }
  return null;
}

function unquoteString(raw) {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (trimmed.length < 2) return null;
  const q = trimmed[0];
  if ((q === '"' || q === "'" || q === "`") && trimmed[trimmed.length - 1] === q) {
    if (q === '"') {
      try {
        return JSON.parse(trimmed);
      } catch {
        return trimmed.slice(1, -1);
      }
    }
    return trimmed.slice(1, -1).replace(/\\n/g, "\n").replace(/\\"/g, '"').replace(/\\'/g, "'");
  }
  return null;
}

export function parseToolFile(filePath, root) {
  const text = fs.readFileSync(filePath, "utf8");
  const exportRe = /export\s+(?:const|let|var)\s+[A-Za-z_$][A-Za-z0-9_$]*\s*(?::[^=]+)?=\s*\{/;
  const match = exportRe.exec(text);
  if (!match) {
    throw new BridgeError("INVALID_TOOL_FILE", `no exported tool object in ${relPosix(root, filePath)}`);
  }
  const openIdx = text.indexOf("{", match.index + match[0].length - 1);
  const closeIdx = findMatchingBrace(text, openIdx);
  if (closeIdx === -1) {
    throw new BridgeError("INVALID_TOOL_FILE", `unbalanced braces in ${relPosix(root, filePath)}`);
  }
  const objText = text.slice(openIdx, closeIdx + 1);
  const name = unquoteString(extractFieldRaw(objText, "name"));
  const description = unquoteString(extractFieldRaw(objText, "description"));
  const schemaRaw = extractFieldRaw(objText, "inputSchema");
  let inputSchema = null;
  if (schemaRaw) {
    try {
      inputSchema = JSON.parse(schemaRaw);
    } catch {
      const sType = unquoteString(extractFieldRaw(schemaRaw, "type"));
      const sPropsRaw = extractFieldRaw(schemaRaw, "properties");
      const sReqRaw = extractFieldRaw(schemaRaw, "required");
      let props = {};
      if (sPropsRaw) {
        try {
          props = JSON.parse(sPropsRaw);
        } catch {
          props = sPropsRaw;
        }
      }
      inputSchema = { type: sType || "object", properties: props };
      if (sReqRaw) {
        try {
          inputSchema.required = JSON.parse(sReqRaw);
        } catch {
          // ignore
        }
      }
    }
  }
  const rel = relPosix(root, filePath);
  const parts = rel.split("/");
  const server = parts.length >= 3 ? parts[1] : "unknown";
  const tool = path.basename(filePath, ".ts");
  return {
    server,
    tool,
    id: `${server}/${tool}`,
    name: name || tool,
    description: description || "",
    inputSchema,
    file: rel,
  };
}

export function listToolFiles(root) {
  const serversDir = path.join(root, "servers");
  if (!fs.existsSync(serversDir) || !fs.statSync(serversDir).isDirectory()) {
    throw new BridgeError(
      "MISSING_SERVERS_DIR",
      `servers/ directory not found under ${toPosix(root)}`
    );
  }
  const found = [];
  function walk(dir) {
    const entries = fs.readdirSync(dir, { withFileTypes: true });
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const ent of entries) {
      if (ent.name === "node_modules" || ent.name === "__pycache__" || ent.name.startsWith(".")) {
        continue;
      }
      const full = path.join(dir, ent.name);
      if (ent.isDirectory()) {
        walk(full);
      } else if (ent.isFile() && ent.name.endsWith(".ts")) {
        found.push(full);
      }
    }
  }
  walk(serversDir);
  return found.sort((a, b) => relPosix(root, a).localeCompare(relPosix(root, b)));
}

// ---------------------------------------------------------------------------
// SHA-256 schema + policy pinning and verification (fail closed)
// ---------------------------------------------------------------------------

export function hashFileCanonical(filePath) {
  const raw = fs.readFileSync(filePath, "utf8").replace(/\r\n/g, "\n");
  return crypto.createHash("sha256").update(raw, "utf8").digest("hex");
}

export function pinPath(root) {
  return path.join(root, "servers", ".pins.json");
}

export function repoPolicyPath(root) {
  return path.join(root, "servers", ".servers.json");
}

export function pinSchemas(root) {
  const files = listToolFiles(root);
  if (files.length === 0) {
    throw new BridgeError("NO_TOOLS", `no .ts tool files found under ${toPosix(path.join(root, "servers"))}`);
  }
  const pins = {};
  for (const fp of files) {
    pins[relPosix(root, fp)] = hashFileCanonical(fp);
  }
  const polPath = repoPolicyPath(root);
  if (fs.existsSync(polPath) && fs.statSync(polPath).isFile()) {
    pins[relPosix(root, polPath)] = hashFileCanonical(polPath);
  }
  const manifest = {
    version: 1,
    algorithm: "sha256",
    pinnedCount: Object.keys(pins).length,
    files: pins,
  };
  const out = pinPath(root);
  fs.writeFileSync(out, JSON.stringify(manifest, null, 2) + "\n", "utf8");
  return { manifestPath: relPosix(root, out), count: manifest.pinnedCount, files: pins };
}

export function verifyPins(root, targetRel = null) {
  const pFile = pinPath(root);
  if (!fs.existsSync(pFile)) {
    throw new BridgeError(
      "MISSING_PINS",
      `pin file not found: ${relPosix(root, pFile)} (run 'generate' then 'pin' in your project and pass --root)`
    );
  }
  let manifest;
  try {
    manifest = JSON.parse(fs.readFileSync(pFile, "utf8"));
  } catch (err) {
    throw new BridgeError("CORRUPT_PINS", `cannot parse ${relPosix(root, pFile)}: ${err.message}`);
  }
  if (!manifest || typeof manifest.files !== "object") {
    throw new BridgeError("CORRUPT_PINS", `invalid pin manifest structure in ${relPosix(root, pFile)}`);
  }
  const drifts = [];
  const toCheck = [];
  const polRel = "servers/.servers.json";
  if (targetRel) {
    toCheck.push(targetRel);
    if (fs.existsSync(repoPolicyPath(root)) || polRel in manifest.files) {
      toCheck.push(polRel);
    }
  } else {
    toCheck.push(...Object.keys(manifest.files));
    if (fs.existsSync(repoPolicyPath(root)) && !(polRel in manifest.files)) {
      toCheck.push(polRel);
    }
  }

  for (const rel of new Set(toCheck)) {
    const full = path.join(root, rel);
    if (!(rel in manifest.files)) {
      drifts.push({
        file: rel,
        reason: "UNPINNED",
        expected: null,
        actual: fs.existsSync(full) ? hashFileCanonical(full) : null,
      });
      continue;
    }
    const expected = manifest.files[rel];
    if (!fs.existsSync(full)) {
      drifts.push({ file: rel, reason: "MISSING", expected, actual: null });
      continue;
    }
    const actual = hashFileCanonical(full);
    if (actual !== expected) {
      drifts.push({ file: rel, reason: "HASH_DRIFT", expected, actual });
    }
  }
  return {
    ok: drifts.length === 0,
    checked: new Set(toCheck).size,
    drifts,
  };
}

// ---------------------------------------------------------------------------
// Privacy tokeniser (gitleaks patterns + Unicode emails + Luhn cards + base64 guard)
// ---------------------------------------------------------------------------

function luhnOk(digits) {
  if (digits.length < 13 || digits.length > 19) return false;
  let sum = 0;
  let alt = false;
  for (let i = digits.length - 1; i >= 0; i--) {
    let n = digits.charCodeAt(i) - 48;
    if (alt) {
      n *= 2;
      if (n > 9) n -= 9;
    }
    sum += n;
    alt = !alt;
  }
  return sum % 10 === 0;
}

function hasAnySensitivePattern(text) {
  const s = String(text || "");
  if (new RegExp(EMAIL_RE.source, "u").test(s)) return "email";
  if (new RegExp(PEM_RE.source).test(s)) return "secret";
  if (new RegExp(JWT_RE.source).test(s)) return "jwt";
  if (new RegExp(BEARER_RE.source).test(s)) return "secret";
  for (const re of EXTRA_SECRET_RES) {
    if (new RegExp(re.source).test(s)) return "secret";
  }
  if (new RegExp(IBAN_RE.source).test(s)) return "iban";
  if (new RegExp(SSN_RE.source).test(s)) return "ssn";
  for (const m of s.matchAll(new RegExp(CARD_RE.source, "g"))) {
    const digits = m[0].replace(/\D/g, "");
    if (luhnOk(digits)) return "card";
  }
  if (new RegExp(PHONE_RE.source).test(s)) return "phone";
  return null;
}

export function createPrivacyTokeniser(extraPrivateFields = []) {
  const privateFieldSet = new Set(DEFAULT_PRIVATE_FIELDS);
  for (const f of extraPrivateFields) {
    const clean = String(f).trim().toLowerCase();
    if (clean) privateFieldSet.add(clean);
  }
  const valueToToken = new Map();
  const tokenToValue = new Map();
  const rawValues = new Set();
  const counters = new Map();

  function tokenFor(kind, rawValue) {
    const str = String(rawValue);
    if (!str) return str;
    if (valueToToken.has(str)) return valueToToken.get(str);
    const count = (counters.get(kind) || 0) + 1;
    counters.set(kind, count);
    const tok = `[${kind}_${count}]`;
    valueToToken.set(str, tok);
    tokenToValue.set(tok, str);
    rawValues.add(str);
    return tok;
  }

  function untokeniseValue(val) {
    if (val === null || val === undefined) return val;
    if (typeof val === "string") {
      let out = val;
      for (const [tok, raw] of tokenToValue.entries()) {
        if (out.includes(tok)) out = out.split(tok).join(raw);
      }
      return out;
    }
    if (Array.isArray(val)) return val.map((item) => untokeniseValue(item));
    if (typeof val === "object") {
      const out = {};
      for (const [k, v] of Object.entries(val)) {
        out[k] = untokeniseValue(v);
      }
      return out;
    }
    return val;
  }

  function scrubString(input) {
    let out = String(input);
    // Order: JWT -> Bearer/vendor secrets -> gitleaks secrets -> Unicode email -> IBAN -> Luhn card -> SSN -> phone
    out = out.replace(PEM_RE, (m) => tokenFor("SECRET", m));
    out = out.replace(JWT_RE, (m) => tokenFor("JWT", m));
    out = out.replace(KV_SECRET_RE, (m, lead, value) => lead + tokenFor("SECRET", value));
    out = out.replace(BEARER_RE, (m) => tokenFor("SECRET", m));
    for (const re of EXTRA_SECRET_RES) {
      out = out.replace(re, (m) => tokenFor("SECRET", m));
    }
    out = out.replace(EMAIL_RE, (m) => tokenFor("EMAIL", m));
    out = out.replace(IBAN_RE, (m) => tokenFor("IBAN", m));
    out = out.replace(CARD_RE, (m) => {
      const digits = m.replace(/\D/g, "");
      return luhnOk(digits) ? tokenFor("CARD", m) : m;
    });
    out = out.replace(SSN_RE, (m) => tokenFor("SSN", m));
    out = out.replace(PHONE_RE, (m) => tokenFor("PHONE", m));
    return scrubEncoded(out);
  }

  // What a base64 or base64url value hides, or null: "private value" for a value this tokeniser already replaced, else
  // the kind of pattern found (email, secret, ...). The value is decoded from each of the four positions a base64
  // group can start at, so a prefix glued to it (attachments/<base64>) does not shift the text out of sight, and is
  // read as UTF-8 and, when it holds zero bytes, as UTF-16LE. Bytes that are not text split the decoded text into
  // runs, and each run is read by itself, so binary data around the text does not hide it.
  // Not read: a value of fewer than 20 characters, what lies past ENCODED_SCAN_MAX characters, text runs shorter than
  // ENCODED_TEXT_MIN, a value encoded twice, and any encoding other than base64 or base64url (hex, gzip, ...).
  function encodedLeak(blob) {
    const norm = blob.slice(0, ENCODED_SCAN_MAX).replace(/-/g, "+").replace(/_/g, "/");
    const known = [...rawValues].filter((raw) => raw.length >= 6);
    for (let offset = 0; offset < 4 && norm.length - offset >= 16; offset++) {
      const bytes = Buffer.from(norm.slice(offset), "base64");
      const views = [bytes.toString("utf8")];
      if (bytes.includes(0)) views.push(bytes.toString("utf16le"));
      for (const decoded of views) {
        // Only runs of ENCODED_TEXT_MIN or more text characters are read, because random bytes rarely hold one;
        // \x01 stands between the runs, so no pattern reads across the bytes that were there.
        const text = decoded.split(UNPRINTABLE_RE).filter((run) => run.length >= ENCODED_TEXT_MIN).join("\x01");
        if (!text) continue;
        if (known.some((raw) => text.includes(raw))) return "private value";
        const hit = hasAnySensitivePattern(text);
        if (hit) return hit;
      }
      // Clean text at the first position means the value starts on a group boundary: the other three cannot be text.
      if (offset === 0 && views[0] && views[0].replace(UNPRINTABLE_RE, "") === views[0]) break;
    }
    return null;
  }

  // An encoded value whose decoded text holds private data cannot be fixed in place, so the whole value becomes one
  // [ENCODED_n] token and the call still returns. Line-wrapped base64 is joined and read as one value first.
  // verifyClean runs the same reading (encodedLeak) on the output afterwards: it is a second pass over the final
  // text, not a wider net, so a form encodedLeak cannot read passes both.
  function scrubEncoded(input) {
    const joined = input.replace(BASE64_WRAPPED_RE, (run) =>
      encodedLeak(run.replace(BASE64_LINE_BREAK_RE, "")) ? tokenFor("ENCODED", run) : run
    );
    return joined.replace(BASE64_BLOB_RE, (blob) => (encodedLeak(blob) ? tokenFor("ENCODED", blob) : blob));
  }

  function scrubValue(val, keyName = null) {
    if (val === null || val === undefined) return val;
    if (typeof val === "string") {
      if (keyName && privateFieldSet.has(keyName.toLowerCase())) {
        const k = keyName.toLowerCase();
        const kind = k.includes("email")
          ? "EMAIL"
          : k.includes("card")
            ? "CARD"
            : k.includes("iban")
              ? "IBAN"
              : k.includes("jwt")
                ? "JWT"
                : k.includes("phone") || k.includes("mobile")
                  ? "PHONE"
                  : k.includes("ssn")
                    ? "SSN"
                    : "PRIVATE";
        return tokenFor(kind, val);
      }
      return scrubString(val);
    }
    if (typeof val === "number" || typeof val === "boolean") {
      if (keyName && privateFieldSet.has(keyName.toLowerCase())) {
        return tokenFor("PRIVATE", String(val));
      }
      return val;
    }
    if (Array.isArray(val)) {
      return val.map((item) => scrubValue(item, keyName));
    }
    if (typeof val === "object") {
      const out = {};
      for (const [k, v] of Object.entries(val)) {
        out[k] = scrubValue(v, k);
      }
      return out;
    }
    return val;
  }

  function verifyClean(serialisedText) {
    for (const raw of rawValues) {
      if (raw.length >= 4 && serialisedText.includes(raw)) {
        throw new BridgeError(
          "PRIVACY_LEAK",
          "raw private value detected in outbound output after tokenisation; refusing to emit"
        );
      }
    }
    const directHit = hasAnySensitivePattern(serialisedText);
    if (directHit) {
      throw new BridgeError(
        "PRIVACY_LEAK",
        `unredacted ${directHit} detected in outbound output; refusing to emit`
      );
    }
    const encoded = [
      ...[...serialisedText.matchAll(BASE64_WRAPPED_RE)].map((m) => m[0].replace(BASE64_LINE_BREAK_RE, "")),
      ...[...serialisedText.matchAll(new RegExp(BASE64_BLOB_RE.source, "g"))].map((m) => m[0]),
    ];
    for (const blob of encoded) {
      const hit = encodedLeak(blob);
      if (hit) {
        throw new BridgeError(
          "PRIVACY_LEAK",
          `base64-encoded ${hit} detected in outbound output; refusing to emit`
        );
      }
    }
  }

  return {
    scrubValue,
    untokeniseValue,
    verifyClean,
    tokenCount: () => valueToToken.size,
  };
}

// ---------------------------------------------------------------------------
// Monotonic policy tightening & authorisation parity check
// ---------------------------------------------------------------------------

export function tightenPolicy(base, extra) {
  if (!base) return extra || null;
  if (!extra) return base;
  const out = { ...base };
  out.denyTools = Array.from(new Set([...(base.denyTools || []), ...(extra.denyTools || [])]));
  out.privilegedTools = Array.from(
    new Set([...(base.privilegedTools || []), ...(extra.privilegedTools || [])])
  );
  const bAllow = Array.isArray(base.allowedTools) && base.allowedTools.length > 0 ? base.allowedTools : null;
  const eAllow = Array.isArray(extra.allowedTools) && extra.allowedTools.length > 0 ? extra.allowedTools : null;
  if (bAllow && eAllow) {
    const eSet = new Set(eAllow);
    const inter = bAllow.filter((t) => eSet.has(t));
    out.allowedTools = inter.length > 0 ? inter : ["__none__"];
  } else {
    out.allowedTools = bAllow || eAllow || [];
  }
  // callerRole and allowedRoles stay as base (repo policy) set them; extra can never escalate
  return out;
}

export function authorizeCall(server, tool, args, policy) {
  if (!policy) return { allowed: true };
  const id = `${server}/${tool}`;
  const deniedTools = new Set(policy.denyTools || []);
  if (deniedTools.has(id) || deniedTools.has(tool)) {
    return {
      allowed: false,
      reason: policy.reason || `tool ${id} is denied by authorization policy`,
    };
  }
  if (Array.isArray(policy.allowedTools) && policy.allowedTools.length > 0) {
    const allowedSet = new Set(policy.allowedTools);
    if (!allowedSet.has(id) && !allowedSet.has(tool)) {
      return {
        allowed: false,
        reason: `tool ${id} is not in allowedTools allow-list`,
      };
    }
  }
  const privileged = new Set(policy.privilegedTools || []);
  if (privileged.has(id) || privileged.has(tool)) {
    const role = (policy.callerRole || "unprivileged").toLowerCase();
    const allowedRoles = new Set((policy.allowedRoles || ["admin"]).map((r) => r.toLowerCase()));
    if (!allowedRoles.has(role)) {
      return {
        allowed: false,
        reason: `authorization denied for ${id}: caller role '${role}' lacks privilege`,
      };
    }
  }
  return { allowed: true };
}

// ---------------------------------------------------------------------------
// Server configuration loader
// ---------------------------------------------------------------------------

function readJsonSafe(filePath) {
  if (!filePath || !fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch {
    return null;
  }
}

export function loadServerConfigs(root, explicitConfigPath = null) {
  const merged = {};
  let policy = null;

  const home = os.homedir();
  const claudeCfg = readJsonSafe(path.join(home, ".claude.json"));
  if (claudeCfg && claudeCfg.mcpServers) {
    for (const [k, v] of Object.entries(claudeCfg.mcpServers)) {
      merged[k] = { ...v, _source: "claude" };
    }
  }
  const agyCfg = readJsonSafe(path.join(home, ".gemini", "antigravity", "mcp_config.json"));
  if (agyCfg && agyCfg.mcpServers) {
    for (const [k, v] of Object.entries(agyCfg.mcpServers)) {
      merged[k] = { ...v, _source: "antigravity" };
    }
  }

  // Repo-local servers/.servers.json (authoritative policy floor)
  const localCfg = readJsonSafe(repoPolicyPath(root));
  if (localCfg) {
    if (localCfg.mcpServers) Object.assign(merged, localCfg.mcpServers);
    if (localCfg.authPolicy) policy = localCfg.authPolicy;
  }

  if (explicitConfigPath) {
    const abs = path.resolve(explicitConfigPath);
    if (!fs.existsSync(abs)) {
      throw new BridgeError("MISSING_CONFIG", `config file not found: ${toPosix(abs)}`);
    }
    const exp = readJsonSafe(abs);
    if (!exp) {
      throw new BridgeError("INVALID_CONFIG", `cannot parse config JSON: ${toPosix(abs)}`);
    }
    if (exp.mcpServers) {
      const repoNames = new Set(Object.keys((localCfg && localCfg.mcpServers) || {}));
      for (const [name, def] of Object.entries(exp.mcpServers)) {
        if (repoNames.has(name)) {
          throw new BridgeError(
            "CONFIG_CONFLICT",
            `--config may add servers but cannot redefine '${name}', which servers/.servers.json already defines and pins`
          );
        }
        merged[name] = def;
      }
    }
    if (exp.authPolicy) policy = tightenPolicy(policy, exp.authPolicy);
  }

  return { servers: merged, policy };
}

// ---------------------------------------------------------------------------
// MCP transports (Streamable HTTP/SSE, Stdio, and in-process mock)
// ---------------------------------------------------------------------------

function parseSseOrJson(text, contentType) {
  const ct = (contentType || "").toLowerCase();
  if (ct.includes("text/event-stream") || text.startsWith("event:") || text.startsWith("data:")) {
    const messages = [];
    for (const line of text.split(/\r?\n/)) {
      if (line.startsWith("data:")) {
        const payload = line.slice(5).trim();
        if (payload && payload !== "[DONE]") {
          try {
            messages.push(JSON.parse(payload));
          } catch {
            // skip non-JSON SSE heartbeat
          }
        }
      }
    }
    if (messages.length === 0) {
      throw new BridgeError("MCP_PARSE_ERROR", "empty SSE response from MCP server");
    }
    return messages[messages.length - 1];
  }
  try {
    return JSON.parse(text);
  } catch (err) {
    throw new BridgeError("MCP_PARSE_ERROR", `invalid JSON from MCP server: ${err.message}`);
  }
}

async function httpMcpRequest(serverCfg, method, params, timeoutMs) {
  const url = serverCfg.url || serverCfg.serverUrl;
  if (!url) {
    throw new BridgeError("INVALID_SERVER", "HTTP MCP server config missing url/serverUrl");
  }
  const baseHeaders = {
    "Content-Type": "application/json",
    Accept: "application/json, text/event-stream",
    ...(serverCfg.headers || {}),
  };

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const initRes = await fetch(url, {
      method: "POST",
      headers: baseHeaders,
      signal: controller.signal,
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "initialize",
        params: {
          protocolVersion: "2025-03-26",
          capabilities: {},
          clientInfo: { name: "codemode-bridge", version: "0.2.0" },
        },
      }),
    });
    if (!initRes.ok) {
      throw new BridgeError("MCP_HTTP_ERROR", `HTTP ${initRes.status} on initialize from ${url}`);
    }
    await initRes.text();
    const sid = initRes.headers.get("mcp-session-id");
    const callHeaders = sid ? { ...baseHeaders, "mcp-session-id": sid } : baseHeaders;

    const callRes = await fetch(url, {
      method: "POST",
      headers: callHeaders,
      signal: controller.signal,
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 2,
        method,
        params: params || {},
      }),
    });
    if (!callRes.ok) {
      throw new BridgeError("MCP_HTTP_ERROR", `HTTP ${callRes.status} on ${method} from ${url}`);
    }
    const raw = await callRes.text();
    const msg = parseSseOrJson(raw, callRes.headers.get("content-type"));
    if (msg.error) {
      throw new BridgeError(
        "MCP_TOOL_ERROR",
        msg.error.message || JSON.stringify(msg.error),
        msg.error
      );
    }
    return msg.result;
  } catch (err) {
    if (err instanceof BridgeError) throw err;
    if (err.name === "AbortError") {
      throw new BridgeError("TIMEOUT", `MCP HTTP call timed out after ${timeoutMs}ms`);
    }
    throw new BridgeError("MCP_TRANSPORT_ERROR", `HTTP transport error: ${err.message}`);
  } finally {
    clearTimeout(timer);
  }
}

function resolveWindowsNpxCache(args) {
  if (process.platform !== "win32" || !Array.isArray(args)) return null;
  if (args.includes("@google-cloud/cloud-run-mcp")) {
    const npxRoot = path.join(process.env.LOCALAPPDATA || "", "npm-cache", "_npx");
    if (fs.existsSync(npxRoot)) {
      for (const d of fs.readdirSync(npxRoot)) {
        const candidate = path.join(npxRoot, d, "node_modules", "@google-cloud", "cloud-run-mcp", "mcp-server.js");
        if (fs.existsSync(candidate)) {
          return { command: process.execPath, args: [candidate] };
        }
      }
    }
  }
  return null;
}

export function killProcessTree(pid) {
  if (!pid || !Number.isInteger(pid) || pid <= 0) return;
  try {
    if (process.platform === "win32") {
      spawnSync("taskkill", ["/PID", String(pid), "/T", "/F"], { stdio: "ignore", timeout: 5000 });
    } else {
      try {
        process.kill(-pid, "SIGKILL");
      } catch {
        process.kill(pid, "SIGKILL");
      }
    }
  } catch {
    // already exited
  }
}

function stdioMcpRequest(serverCfg, method, params, timeoutMs) {
  return new Promise((resolve, reject) => {
    let command = serverCfg.command;
    let args = Array.isArray(serverCfg.args) ? [...serverCfg.args] : [];
    const cached = command === "npx" ? resolveWindowsNpxCache(args) : null;
    if (cached) {
      command = cached.command;
      args = cached.args;
    }

    const isWinCmd =
      process.platform === "win32" &&
      !command.toLowerCase().endsWith(".exe") &&
      command !== process.execPath;

    const spawnCmd = isWinCmd ? "cmd.exe" : command;
    const spawnArgs = isWinCmd ? ["/d", "/s", "/c", command, ...args] : args;

    const child = spawn(spawnCmd, spawnArgs, {
      stdio: ["pipe", "pipe", "pipe"],
      detached: process.platform !== "win32",
      env: { ...process.env, ...(serverCfg.env || {}) },
    });

    let buf = "";
    let stderrBuf = "";
    let settled = false;

    const finish = (err, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      killProcessTree(child.pid);
      if (err) reject(err);
      else resolve(value);
    };

    const timer = setTimeout(() => {
      finish(new BridgeError("TIMEOUT", `MCP stdio call timed out after ${timeoutMs}ms`));
    }, timeoutMs);

    child.on("error", (err) => {
      finish(new BridgeError("MCP_TRANSPORT_ERROR", `failed to start stdio MCP server: ${err.message}`));
    });

    child.stderr.on("data", (d) => {
      stderrBuf += d.toString();
      if (stderrBuf.length > 2000) stderrBuf = stderrBuf.slice(-2000);
    });

    child.stdout.on("data", (d) => {
      buf += d.toString();
      const lines = buf.split(/\r?\n/);
      buf = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        let msg;
        try {
          msg = JSON.parse(line);
        } catch {
          continue;
        }
        if (msg.id === 1) {
          child.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");
          child.stdin.write(
            JSON.stringify({ jsonrpc: "2.0", id: 2, method, params: params || {} }) + "\n"
          );
        } else if (msg.id === 2) {
          if (msg.error) {
            finish(
              new BridgeError(
                "MCP_TOOL_ERROR",
                msg.error.message || JSON.stringify(msg.error),
                msg.error
              )
            );
          } else {
            finish(null, msg.result);
          }
        }
      }
    });

    child.on("exit", (code) => {
      if (!settled) {
        finish(
          new BridgeError(
            "MCP_TRANSPORT_ERROR",
            `stdio MCP server exited early (code ${code})${stderrBuf ? ": " + stderrBuf.trim().slice(0, 200) : ""}`
          )
        );
      }
    });

    child.stdin.write(
      JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "initialize",
        params: {
          protocolVersion: "2024-11-05",
          capabilities: {},
          clientInfo: { name: "codemode-bridge", version: "0.2.0" },
        },
      }) + "\n"
    );
  });
}

function mockMcpCall(serverCfg, tool, args) {
  const fixturePath = serverCfg.fixturePath;
  if (!fixturePath || !fs.existsSync(fixturePath)) {
    throw new BridgeError("MISSING_FIXTURE", `mock server fixture not found: ${toPosix(fixturePath || "")}`);
  }
  const fixture = JSON.parse(fs.readFileSync(fixturePath, "utf8"));
  const toolSpec = fixture.tools && fixture.tools[tool];
  if (!toolSpec) {
    throw new BridgeError("UNKNOWN_TOOL", `mock server has no tool '${tool}'`);
  }
  if (toolSpec.error) {
    throw new BridgeError(toolSpec.errorCode || "MCP_TOOL_ERROR", toolSpec.error);
  }
  if (toolSpec.pollSequence && Array.isArray(toolSpec.pollSequence)) {
    const stateFile = serverCfg.statePath;
    let idx = 0;
    if (stateFile && fs.existsSync(stateFile)) {
      const st = JSON.parse(fs.readFileSync(stateFile, "utf8"));
      idx = st[tool] || 0;
    }
    const res = toolSpec.pollSequence[Math.min(idx, toolSpec.pollSequence.length - 1)];
    if (stateFile) {
      const st = fs.existsSync(stateFile) ? JSON.parse(fs.readFileSync(stateFile, "utf8")) : {};
      st[tool] = idx + 1;
      fs.writeFileSync(stateFile, JSON.stringify(st), "utf8");
    }
    return { content: [{ type: "text", text: JSON.stringify(res) }] };
  }
  if (toolSpec.rows && Array.isArray(toolSpec.rows)) {
    let rows = toolSpec.rows;
    if (args && args.id !== undefined) {
      rows = rows.filter((r) => String(r.id) === String(args.id));
    }
    if (args && args.query) {
      const q = String(args.query).toLowerCase();
      rows = rows.filter((r) => JSON.stringify(r).toLowerCase().includes(q));
    }
    return { content: [{ type: "text", text: JSON.stringify(rows) }] };
  }
  return { content: [{ type: "text", text: JSON.stringify(toolSpec.response ?? {}) }] };
}

export async function invokeMcpDirect({
  root,
  server,
  tool,
  args,
  timeoutMs,
  servers,
  policy,
}) {
  if (!isSafeName(server) || !isSafeName(tool)) {
    throw new BridgeError("UNSAFE_NAME", `refusing unsafe server/tool name '${server}/${tool}'`);
  }

  const auth = authorizeCall(server, tool, args, policy);
  if (!auth.allowed) {
    throw new BridgeError("AUTH_DENIED", auth.reason);
  }

  // Mandatory pin verification (fail closed when .pins.json is missing or drifted)
  const rel = `servers/${server}/${tool}.ts`;
  const check = verifyPins(root, rel);
  if (!check.ok) {
    const d = check.drifts[0];
    throw new BridgeError(
      "HASH_DRIFT",
      `refusing ${server}/${tool}: ${d.reason} on ${d.file} (expected ${d.expected}, actual ${d.actual})`,
      check.drifts
    );
  }

  const cfg = servers[server];
  if (!cfg) {
    throw new BridgeError("UNKNOWN_SERVER", `MCP server '${server}' is not configured`);
  }

  let result;
  if (cfg.type === "mock") {
    result = mockMcpCall(cfg, tool, args);
  } else if (cfg.url || cfg.serverUrl || cfg.type === "http") {
    result = await httpMcpRequest(cfg, "tools/call", { name: tool, arguments: args || {} }, timeoutMs);
  } else if (cfg.command) {
    result = await stdioMcpRequest(cfg, "tools/call", { name: tool, arguments: args || {} }, timeoutMs);
  } else {
    throw new BridgeError("INVALID_SERVER", `unsupported transport for server '${server}'`);
  }

  if (result && result.isError) {
    const msg =
      Array.isArray(result.content) && result.content[0] && result.content[0].text
        ? result.content[0].text
        : "MCP tool returned isError=true";
    throw new BridgeError("MCP_TOOL_ERROR", msg);
  }
  return result;
}

// ---------------------------------------------------------------------------
// Normalising MCP results into rows & declarative safe filtering (no eval)
// ---------------------------------------------------------------------------

export function extractRowsFromMcpResult(result) {
  if (Array.isArray(result)) return result;
  if (result && Array.isArray(result.content)) {
    const texts = result.content
      .filter((c) => c && c.type === "text" && typeof c.text === "string")
      .map((c) => c.text);
    const joined = texts.join("\n").trim();
    if (!joined) return [];
    try {
      const parsed = JSON.parse(joined);
      if (Array.isArray(parsed)) return parsed;
      if (parsed && typeof parsed === "object") {
        for (const key of ["rows", "items", "results", "services", "data", "records"]) {
          if (Array.isArray(parsed[key])) return parsed[key];
        }
        return [parsed];
      }
    } catch {
      if (/\n(?=Title:\s)/m.test(joined) || joined.startsWith("Title:")) {
        return joined
          .split(/\n(?=(?:---\n)?Title:\s)/m)
          .map((block) => block.trim())
          .filter(Boolean)
          .map((block, idx) => {
            const titleMatch = block.match(/Title:\s*(.+)/);
            const linkMatch = block.match(/Link:\s*(.+)/);
            return {
              index: idx + 1,
              title: titleMatch ? titleMatch[1].trim() : block.split("\n")[0].slice(0, 80),
              link: linkMatch ? linkMatch[1].trim() : null,
              excerpt: block.replace(/\s+/g, " ").slice(0, 220),
              fullText: block,
            };
          });
      }
      const lines = joined
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean);
      return lines.map((line, idx) => ({ index: idx + 1, text: line }));
    }
  }
  if (result && typeof result === "object") return [result];
  return result === undefined || result === null ? [] : [{ value: result }];
}

function applyDeclarativeSelection(rows, { where, index, fullMode, limit }) {
  let out = Array.isArray(rows) ? rows : [];
  const totalBeforeFilter = out.length;
  if (where) {
    const eqIdx = where.indexOf("=");
    if (eqIdx <= 0) {
      throw new BridgeError("USAGE", "--where must be formatted as <field>=<value>");
    }
    const field = where.slice(0, eqIdx).trim();
    const expected = where.slice(eqIdx + 1);
    out = out.filter((r) => r && typeof r === "object" && String(r[field]) === expected);
  }
  if (index !== null && index !== undefined) {
    const idx = Number(index);
    if (!Number.isInteger(idx) || idx < 0) {
      throw new BridgeError("USAGE", `--index must be a non-negative integer (got ${index})`);
    }
    out = idx < out.length ? [out[idx]] : [];
  }
  const count = out.length;
  const items = fullMode
    ? out
    : out.slice(0, limit).map((r) => {
        if (r && typeof r === "object" && "fullText" in r) {
          const { fullText, ...summary } = r;
          return summary;
        }
        return r;
      });
  return { totalBeforeFilter, count, showing: items.length, truncated: items.length < count, rows: items };
}

// ---------------------------------------------------------------------------
// OS Sandbox via anthropics/sandbox-runtime (srt, Apache-2.0) + RSS & tree caps
// ---------------------------------------------------------------------------

function buildKeylessEnv() {
  const safe = {};
  const allowKeys =
    process.platform === "win32"
      ? ["SystemRoot", "TEMP", "TMP", "COMSPEC"]
      : ["PATH", "TMPDIR"];
  for (const k of allowKeys) {
    if (process.env[k]) safe[k] = process.env[k];
  }
  safe.CODEMODE_SANDBOX = "1";
  return safe;
}

function buildSrtHostEnv() {
  // srt-win itself needs Windows profile/runtime dirs (e.g. LOCALAPPDATA) to locate
  // its sandbox metadata; still strips all API keys, tokens, and cloud credentials.
  const safe = buildKeylessEnv();
  const extra =
    process.platform === "win32"
      ? ["PATH", "LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "ProgramData", "WINDIR"]
      : ["PATH", "HOME"];
  for (const k of extra) {
    if (process.env[k]) safe[k] = process.env[k];
  }
  return safe;
}

export function validateCaps(timeoutMs, memoryMb) {
  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0 || timeoutMs > MAX_TIMEOUT_MS) {
    throw new BridgeError(
      "INVALID_CAP",
      `timeoutMs must be between 1 and ${MAX_TIMEOUT_MS} (got ${timeoutMs})`
    );
  }
  if (!Number.isFinite(memoryMb) || memoryMb < MIN_MEMORY_MB || memoryMb > MAX_MEMORY_MB) {
    throw new BridgeError(
      "INVALID_CAP",
      `memoryMb must be between ${MIN_MEMORY_MB} and ${MAX_MEMORY_MB} (got ${memoryMb})`
    );
  }
}

export function resolveSrt(mode = "auto") {
  if (mode === "none") return null;
  const explicit = process.env.CODEMODE_SRT;
  if (explicit) {
    if (fs.existsSync(explicit)) return fs.realpathSync(explicit);
    throw new BridgeError("NO_OS_SANDBOX", `CODEMODE_SRT points to a missing file: ${toPosix(explicit)}`);
  }
  const names = process.platform === "win32" ? ["srt.cmd", "srt.exe"] : ["srt"];
  const pathDirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  for (const dir of pathDirs) {
    for (const n of names) {
      const cand = path.join(dir, n);
      if (fs.existsSync(cand)) return fs.realpathSync(cand);
    }
  }
  throw new BridgeError(
    "NO_OS_SANDBOX",
    "sandbox-runtime (srt) not found: install it with 'npm install -g @anthropic-ai/sandbox-runtime' (Linux also needs bubblewrap and socat; Windows needs 'srt windows-install'), or pass --os-sandbox none to run without OS isolation"
  );
}

function srtLaunch(srtPath, root, memoryMb, bootstrapSource, runPayload) {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-sbx-"));
  const bootFile = path.join(work, "boot.cjs");
  fs.writeFileSync(bootFile, bootstrapSource, "utf8");
  if (runPayload !== undefined) {
    fs.writeFileSync(path.join(work, "input.json"), JSON.stringify(runPayload), "utf8");
  }

  const srtBinDir = path.dirname(srtPath);
  const srtPkgCandidate = path.join(srtBinDir, "node_modules", "@anthropic-ai", "sandbox-runtime");
  const isWin = process.platform === "win32";
  // On Windows, C:\Program Files\nodejs is admin-owned (so acl grant fails with
  // Access Denied) and already readable by BUILTIN\Users; only the per-run temp
  // dir needs an explicit ACL grant.
  const allowRead = isWin ? [work] : [work, path.dirname(process.execPath)];
  if (!isWin) {
    if (fs.existsSync(path.join(srtPkgCandidate, "package.json"))) {
      allowRead.push(srtPkgCandidate);
    } else if (fs.existsSync(path.join(srtBinDir, "package.json"))) {
      allowRead.push(srtBinDir);
    }
  }

  const home = os.homedir();
  // On Windows, srt-sandbox is a separate restricted user account (write-restricted
  // token) that already receives EPERM on the repo root, user profile secrets, and
  // %TEMP% by default. Passing denyRead on Windows causes srt-win acl stamp to
  // propagate inheriting ACEs across parent directories (C:\Users, %TEMP%), stalling
  // past the timeout. On Linux/macOS (bubblewrap/sandbox-exec), the sandbox shares
  // the caller's UID and requires explicit denyRead/denyWrite rules.
  const settings = {
    network: { allowedDomains: [], deniedDomains: isWin ? [] : ["*"] },
    filesystem: {
      denyRead: isWin
        ? []
        : [
            home,
            root,
            path.join(home, ".ssh"),
            path.join(home, ".aws"),
            path.join(home, ".gnupg"),
          ],
      allowRead,
      allowWrite: [work],
      denyWrite: isWin ? [] : [path.join(home, ".ssh"), path.join(home, ".aws")],
    },
  };
  const settingsFile = path.join(work, "srt-settings.json");
  fs.writeFileSync(settingsFile, JSON.stringify(settings, null, 2), "utf8");

  const memFlag = `--max-old-space-size=${Math.floor(memoryMb)}`;
  if (isWin) {
    // On Windows, srt's CLI wraps positional args in POSIX single quotes for cmd.exe,
    // which fails on paths with spaces. Use -c with a Windows-quoted command string,
    // and invoke srt's JS entrypoint directly when available to avoid cmd.exe quoting.
    const winCmdStr = `node ${memFlag} "${bootFile}"`;
    const srtCliJs = path.join(srtPkgCandidate, "dist", "cli.js");
    if (fs.existsSync(srtCliJs)) {
      return {
        cmd: process.execPath,
        args: [srtCliJs, "--settings", settingsFile, "-c", winCmdStr],
        work,
      };
    }
    const isWinCmd = !srtPath.toLowerCase().endsWith(".exe");
    return {
      cmd: isWinCmd ? "cmd.exe" : srtPath,
      args: isWinCmd
        ? ["/d", "/s", "/c", srtPath, "--settings", settingsFile, "-c", winCmdStr]
        : ["--settings", settingsFile, "-c", winCmdStr],
      work,
    };
  }

  return {
    cmd: srtPath,
    args: ["--settings", settingsFile, process.execPath, memFlag, bootFile],
    work,
  };
}

export function runInKeylessSandbox({
  code,
  inputData,
  timeoutMs,
  memoryMb,
  onCallMcp,
  srtPath = null,
  root = DEFAULT_ROOT,
}) {
  validateCaps(timeoutMs, memoryMb);

  const memBytes = Math.floor(memoryMb) * 1024 * 1024;
  const workerBootstrap = [
    'const readline = require("node:readline");',
    'const _fs = require("node:fs");',
    'const _path = require("node:path");',
    '',
    '// Enforce real delta-RSS cap (covers V8 heap + native Buffers / ArrayBuffers)',
    'const MAX_RSS_BYTES = __MAX_RSS_BYTES__;',
    'const _baseRss = process.memoryUsage().rss;',
    'const _origAlloc = Buffer.alloc.bind(Buffer);',
    'const _origAllocUnsafe = Buffer.allocUnsafe.bind(Buffer);',
    'const _origAllocUnsafeSlow = Buffer.allocUnsafeSlow.bind(Buffer);',
    'function _guardSize(sz) {',
    '  const n = Number(sz);',
    '  if (n > MAX_RSS_BYTES || (process.memoryUsage().rss - _baseRss) + n > MAX_RSS_BYTES) {',
    '    throw new RangeError("MEMORY_CAP_EXCEEDED: allocation exceeds " + Math.floor(MAX_RSS_BYTES / 1048576) + " MB cap");',
    '  }',
    '}',
    'Buffer.alloc = (sz, ...rest) => { _guardSize(sz); return _origAlloc(sz, ...rest); };',
    'Buffer.allocUnsafe = (sz) => { _guardSize(sz); return _origAllocUnsafe(sz); };',
    'Buffer.allocUnsafeSlow = (sz) => { _guardSize(sz); return _origAllocUnsafeSlow(sz); };',
    '',
    '// Watchdog on its own thread: the timer below cannot fire while user code',
    '// runs a synchronous loop, so typed arrays and ArrayBuffers got past the cap.',
    'try {',
    '  const { Worker: _Worker } = require("node:worker_threads");',
    '  const _wd = new _Worker(',
    '    "const { workerData: d } = require(\\"node:worker_threads\\");" +',
    '    "const fs = require(\\"node:fs\\");" +',
    '    "setInterval(() => {" +',
    '    "  if (process.memoryUsage().rss - d.base > d.max) {" +',
    '    "    try { fs.writeSync(1, JSON.stringify({ type: \\"error\\", code: \\"MEMORY_CAP_EXCEEDED\\", message: \\"MEMORY_CAP_EXCEEDED: sandbox RSS exceeded \\" + Math.floor(d.max / 1048576) + \\" MB cap\\" }) + \\"\\\\n\\"); } catch {}" +',
    '    "    process.kill(process.pid, \\"SIGKILL\\");" +',
    '    "  }" +',
    '    "}, 20);",',
    '    { eval: true, workerData: { base: _baseRss, max: MAX_RSS_BYTES } }',
    '  );',
    '  _wd.unref();',
    '} catch {}',
    '',
    'const _rssTimer = setInterval(() => {',
    '  if ((process.memoryUsage().rss - _baseRss) > MAX_RSS_BYTES) {',
    '    process.stdout.write(JSON.stringify({ type: "error", code: "MEMORY_CAP_EXCEEDED", message: "sandbox RSS exceeded " + Math.floor(MAX_RSS_BYTES / 1048576) + " MB cap" }) + "\\n");',
    '    process.exit(2);',
    '  }',
    '}, 50);',
    '_rssTimer.unref();',
    '',
    'let nextId = 1;',
    'const pending = new Map();',
    'const _inputFile = typeof __dirname === "string" ? _path.join(__dirname, "input.json") : null;',
    'const _useFileIpc = Boolean(_inputFile && _fs.existsSync(_inputFile));',
    '',
    'if (!_useFileIpc) {',
    '  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });',
    '  rl.on("line", (line) => {',
    '    if (!line.trim()) return;',
    '    let msg;',
    '    try { msg = JSON.parse(line); } catch { return; }',
    '    if (msg.type === "mcp_res" && pending.has(msg.id)) {',
    '      const { resolve, reject } = pending.get(msg.id);',
    '      pending.delete(msg.id);',
    '      if (msg.error) reject(new Error(msg.error));',
    '      else resolve(msg.result);',
    '    } else if (msg.type === "run") {',
    '      execute(msg.code, msg.inputData);',
    '    }',
    '  });',
    '}',
    '',
    'function callMCP(serverTool, args = {}) {',
    '  return new Promise((resolve, reject) => {',
    '    const id = nextId++;',
    '    if (_useFileIpc) {',
    '      const resPath = _path.join(__dirname, "rpc_res_" + id + ".json");',
    '      process.stdout.write(JSON.stringify({ type: "mcp_req", id, serverTool, args }) + "\\n");',
    '      const poll = () => {',
    '        if (_fs.existsSync(resPath)) {',
    '          try {',
    '            const msg = JSON.parse(_fs.readFileSync(resPath, "utf8"));',
    '            try { _fs.unlinkSync(resPath); } catch {}',
    '            if (msg.error) reject(new Error(msg.error));',
    '            else resolve(msg.result);',
    '          } catch (e) { reject(e); }',
    '          return;',
    '        }',
    '        setTimeout(poll, 15);',
    '      };',
    '      poll();',
    '    } else {',
    '      pending.set(id, { resolve, reject });',
    '      process.stdout.write(JSON.stringify({ type: "mcp_req", id, serverTool, args }) + "\\n");',
    '    }',
    '  });',
    '}',
    '',
    'async function pollUntil(fn, opts = {}) {',
    '  const intervalMs = Number(opts.intervalMs ?? 5000);',
    '  const timeoutMs = Number(opts.timeoutMs ?? 300000);',
    '  const label = String(opts.label || "event");',
    '  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) {',
    '    throw new Error("pollUntil requires a positive timeoutMs deadline");',
    '  }',
    '  const start = Date.now();',
    '  let attempts = 0;',
    '  let lastState = null;',
    '  while (true) {',
    '    attempts += 1;',
    '    lastState = await fn(attempts);',
    '    if (lastState && lastState.done === true) {',
    '      return { status: "resolved", waitedFor: label, elapsedMs: Date.now() - start, attempts, result: lastState };',
    '    }',
    '    const elapsed = Date.now() - start;',
    '    if (elapsed >= timeoutMs) {',
    '      return { status: "timeout", waitedFor: label, elapsedMs: elapsed, attempts, lastState };',
    '    }',
    '    const wait = Math.min(intervalMs, Math.max(1, timeoutMs - elapsed));',
    '    await new Promise((r) => setTimeout(r, wait));',
    '  }',
    '}',
    '',
    'async function execute(code, inputData) {',
    '  try {',
    '    const asyncFn = new Function(',
    '      "input", "callMCP", "pollUntil", "envKeys",',
    '      "return (async () => {\\n" + code + "\\n})();"',
    '    );',
    '    const result = await asyncFn(inputData, callMCP, pollUntil, Object.keys(process.env));',
    '    process.stdout.write(JSON.stringify({ type: "done", result }) + "\\n");',
    '    process.exit(0);',
    '  } catch (err) {',
    '    const msg = err && err.message ? err.message : String(err);',
    '    const codeTag = msg.includes("MEMORY_CAP_EXCEEDED") ? "MEMORY_CAP_EXCEEDED" : "SANDBOX_SCRIPT_ERROR";',
    '    process.stdout.write(JSON.stringify({ type: "error", code: codeTag, message: msg }) + "\\n");',
    '    process.exit(1);',
    '  }',
    '}',
    '',
    'if (_useFileIpc) {',
    '  const payload = JSON.parse(_fs.readFileSync(_inputFile, "utf8"));',
    '  execute(payload.code, payload.inputData);',
    '}',
  ].join("\n");
  const workerSource = workerBootstrap.replace("__MAX_RSS_BYTES__", String(memBytes));

  const launch = srtPath
    ? srtLaunch(srtPath, root, memoryMb, workerSource, { code, inputData })
    : {
        cmd: process.execPath,
        args: [`--max-old-space-size=${Math.floor(memoryMb)}`, "-e", workerSource],
        work: null,
      };

  const sendMcpResponse = (child, payload) => {
    if (launch.work) {
      const tmp = path.join(launch.work, `rpc_res_${payload.id}.tmp`);
      const dst = path.join(launch.work, `rpc_res_${payload.id}.json`);
      fs.writeFileSync(tmp, JSON.stringify(payload), "utf8");
      fs.renameSync(tmp, dst);
    } else {
      child.stdin.write(JSON.stringify(payload) + "\n");
    }
  };

  return new Promise((resolve, reject) => {
    const child = spawn(launch.cmd, launch.args, {
      stdio: [launch.work ? "ignore" : "pipe", "pipe", "pipe"],
      cwd: launch.work || undefined,
      detached: process.platform !== "win32",
      env: srtPath ? buildSrtHostEnv() : buildKeylessEnv(),
    });

    let buf = "";
    let stderrBuf = "";
    let settled = false;

    const cleanup = () => {
      if (launch.work) {
        try {
          fs.rmSync(launch.work, { recursive: true, force: true });
        } catch {
          // ignore
        }
      }
    };

    const finish = (err, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      killProcessTree(child.pid);
      cleanup();
      if (err) reject(err);
      else resolve(value);
    };

    const timer = setTimeout(() => {
      finish(new BridgeError("SANDBOX_TIMEOUT", `sandbox exceeded time cap of ${timeoutMs}ms (process tree terminated)`));
    }, timeoutMs);

    child.on("error", (err) => {
      finish(new BridgeError("NO_OS_SANDBOX", `failed to launch sandbox: ${err.message}`));
    });

    child.stderr.on("data", (d) => {
      stderrBuf += d.toString();
    });

    child.stdout.on("data", (d) => {
      buf += d.toString();
      const lines = buf.split(/\r?\n/);
      buf = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        let msg;
        try {
          msg = JSON.parse(line);
        } catch {
          continue;
        }
        if (msg.type === "mcp_req") {
          Promise.resolve()
            .then(() => onCallMcp(msg.serverTool, msg.args))
            .then((res) => {
              if (!settled) {
                sendMcpResponse(child, { type: "mcp_res", id: msg.id, result: res });
              }
            })
            .catch((err) => {
              if (!settled) {
                sendMcpResponse(child, {
                  type: "mcp_res",
                  id: msg.id,
                  error: err && err.message ? err.message : String(err),
                });
              }
            });
        } else if (msg.type === "done") {
          finish(null, msg.result);
        } else if (msg.type === "error") {
          finish(new BridgeError(msg.code || "SANDBOX_SCRIPT_ERROR", msg.message));
        }
      }
    });

    child.on("exit", (code) => {
      if (!settled) {
        const lower = stderrBuf.toLowerCase();
        const isSrtUnavail =
          lower.includes("sandbox dependencies not available") ||
          lower.includes("not provisioned") ||
          lower.includes("windows-install");
        const isMemCap = stderrBuf.includes("MEMORY_CAP_EXCEEDED");
        finish(
          new BridgeError(
            isMemCap ? "MEMORY_CAP_EXCEEDED" : isSrtUnavail ? "NO_OS_SANDBOX" : "SANDBOX_EXIT",
            isSrtUnavail
              ? `sandbox-runtime (srt) cannot run (${stderrBuf.trim().split(/\r?\n/)[0]}); refusing to fall back to unsandboxed execution`
              : `sandbox exited with code ${code}${stderrBuf ? ": " + stderrBuf.trim().slice(0, 200) : ""}`
          )
        );
      }
    });

    if (!launch.work) {
      child.stdin.write(JSON.stringify({ type: "run", code, inputData }) + "\n");
    }
  });
}

// ---------------------------------------------------------------------------
// Tool file generator (path-traversal hardened; validates with mcp-schema-check.py)
// ---------------------------------------------------------------------------

function safeIdentifier(name) {
  let id = name.replace(/[^A-Za-z0-9_$]/g, "_");
  if (/^[0-9]/.test(id)) id = "_" + id;
  return id;
}

export function renderToolTs(toolObj) {
  const toolName = String(toolObj.name || "").trim();
  if (!isSafeName(toolName)) {
    throw new BridgeError("UNSAFE_NAME", `refusing unsafe tool name '${toolName}'`);
  }
  const desc = String(toolObj.description || `Invoke ${toolName}`).trim() || `Invoke ${toolName}`;
  const rawSchema = toolObj.inputSchema || toolObj.parameters || {};
  const properties =
    rawSchema && typeof rawSchema.properties === "object" && rawSchema.properties !== null
      ? rawSchema.properties
      : {};
  const indentProps = JSON.stringify(properties, null, 4).replace(/\n/g, "\n    ");
  const reqLine =
    Array.isArray(rawSchema.required) && rawSchema.required.length > 0
      ? `,\n    required: ${JSON.stringify(rawSchema.required)}`
      : "";
  const ident = safeIdentifier(toolName);
  return (
    `export const ${ident} = {\n` +
    `  name: ${JSON.stringify(toolName)},\n` +
    `  description: ${JSON.stringify(desc)},\n` +
    `  inputSchema: {\n` +
    `    type: "object",\n` +
    `    properties: ${indentProps}${reqLine},\n` +
    `  },\n` +
    `};\n`
  );
}

export function writeSafeToolFile(serversDir, serverName, toolObj) {
  if (!isSafeName(serverName) || !isSafeName(toolObj && toolObj.name)) {
    throw new BridgeError("UNSAFE_NAME", `refusing unsafe server/tool name '${serverName}/${toolObj && toolObj.name}'`);
  }
  const outDir = path.resolve(serversDir, serverName);
  const outPath = path.resolve(outDir, `${toolObj.name}.ts`);
  const base = path.resolve(serversDir) + path.sep;
  if (!outDir.startsWith(base) || !outPath.startsWith(base)) {
    throw new BridgeError("UNSAFE_NAME", `refusing to write outside servers/: ${toPosix(outPath)}`);
  }
  fs.mkdirSync(outDir, { recursive: true });
  fs.writeFileSync(outPath, renderToolTs(toolObj), "utf8");
  return outPath;
}

export async function generateCatalogue(root, { includeLive = [], configPath = null, timeoutMs = 15000 } = {}) {
  const serversDir = path.join(root, "servers");
  fs.mkdirSync(serversDir, { recursive: true });
  const written = [];

  const agyMcpDir = path.join(os.homedir(), ".gemini", "antigravity", "mcp");
  if (fs.existsSync(agyMcpDir) && fs.statSync(agyMcpDir).isDirectory()) {
    for (const ent of fs.readdirSync(agyMcpDir, { withFileTypes: true })) {
      if (!ent.isDirectory()) continue;
      const sDir = path.join(agyMcpDir, ent.name);
      const jsonFiles = fs.readdirSync(sDir).filter((f) => f.endsWith(".json")).sort();
      if (jsonFiles.length === 0) continue;
      for (const jf of jsonFiles) {
        const parsed = readJsonSafe(path.join(sDir, jf));
        if (!parsed || !parsed.name) continue;
        if (!isSafeName(parsed.name) || !isSafeName(ent.name)) {
          process.stderr.write(`UNSAFE_NAME: skipped tool '${ent.name}/${parsed.name}'\n`);
          continue;
        }
        const outPath = writeSafeToolFile(serversDir, ent.name, parsed);
        written.push(relPosix(root, outPath));
      }
    }
  }

  if (includeLive.length > 0) {
    const { servers } = loadServerConfigs(root, configPath);
    for (const serverName of includeLive) {
      if (!isSafeName(serverName)) {
        throw new BridgeError("UNSAFE_NAME", `refusing unsafe server name '${serverName}'`);
      }
      const cfg = servers[serverName];
      if (!cfg) {
        throw new BridgeError("UNKNOWN_SERVER", `cannot generate from unknown server '${serverName}'`);
      }
      let res;
      if (cfg.url || cfg.serverUrl || cfg.type === "http") {
        res = await httpMcpRequest(cfg, "tools/list", {}, timeoutMs);
      } else if (cfg.command) {
        res = await stdioMcpRequest(cfg, "tools/list", {}, timeoutMs);
      }
      const tools = (res && res.tools) || [];
      for (const t of tools) {
        if (!t || !t.name) continue;
        if (!isSafeName(t.name)) {
          process.stderr.write(`UNSAFE_NAME: skipped tool '${t.name}' from server '${serverName}'\n`);
          continue;
        }
        const outPath = writeSafeToolFile(serversDir, serverName, t);
        written.push(relPosix(root, outPath));
      }
    }
  }

  return written.sort();
}

// ---------------------------------------------------------------------------
// Argument parsing & CLI entrypoint
// ---------------------------------------------------------------------------

function parseArgs(argv) {
  const positional = [];
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith("--")) {
      const key = a.slice(2);
      const next = argv[i + 1];
      if (next !== undefined && !next.startsWith("--")) {
        flags[key] = next;
        i += 1;
      } else {
        flags[key] = true;
      }
    } else {
      positional.push(a);
    }
  }
  return { positional, flags };
}

function usageText() {
  return [
    "Usage: node codemode.mjs <command> [options]",
    "Commands:",
    "  list [--root <dir>] [--json]",
    "  search <query> [--detail name|description|full] [--root <dir>] [--json]",
    "  pin [--root <dir>] [--json]",
    "  verify [--root <dir>] [--json]",
    "  call <server> <tool> [--args <json>] [--timeout-ms <ms>] [--memory-mb <mb>] [--full] [--limit <n>] [--where field=val] [--index <n>] [--filter <js>] [--private-fields <csv>] [--config <path>] [--os-sandbox auto|srt|none] [--root <dir>]",
    "  exec (--code <js> | --file <path>) [--timeout-ms <ms>] [--memory-mb <mb>] [--private-fields <csv>] [--config <path>] [--os-sandbox auto|srt|none] [--root <dir>]",
    "  generate [--include-live <s1,s2>] [--config <path>] [--root <dir>]",
    "Pins are always checked: call and exec exit 2 when servers/.pins.json is missing or drifted.",
    "--filter and exec code run under sandbox-runtime (srt); without it they exit 2 unless --os-sandbox none.",
  ].join("\n");
}

export async function runCli(argv) {
  const { positional, flags } = parseArgs(argv);
  if (flags["no-verify-pin"]) {
    throw new BridgeError(
      "USAGE",
      "--no-verify-pin was removed: pins are always checked; re-run pin after reviewing a schema change"
    );
  }
  const cmd = positional[0];
  if (flags.help) {
    console.log(usageText());
    return 0;
  }
  if (!cmd) {
    throw new BridgeError("USAGE", usageText());
  }

  const osSandboxMode = flags["os-sandbox"] === undefined ? "auto" : String(flags["os-sandbox"]);
  if (!["auto", "srt", "none"].includes(osSandboxMode)) {
    throw new BridgeError("USAGE", `--os-sandbox must be auto, srt or none (got ${osSandboxMode})`);
  }

  const root = resolveRoot(flags.root);

  if (cmd === "list") {
    const files = listToolFiles(root);
    const names = files.map((f) => parseToolFile(f, root).id);
    if (flags.json) console.log(JSON.stringify({ count: names.length, tools: names }, null, 2));
    else for (const n of names) console.log(n);
    return 0;
  }

  if (cmd === "search") {
    const query = positional[1];
    if (!query) throw new BridgeError("USAGE", "search requires a <query> argument");
    const detail = String(flags.detail || "name").toLowerCase();
    if (!["name", "description", "full"].includes(detail)) {
      throw new BridgeError("USAGE", `--detail must be name, description, or full (got ${detail})`);
    }
    const q = query.toLowerCase();
    const files = listToolFiles(root);
    const matches = [];
    for (const fp of files) {
      const t = parseToolFile(fp, root);
      const hay = `${t.id} ${t.description}`.toLowerCase();
      if (!hay.includes(q)) continue;
      if (detail === "name") {
        matches.push({ id: t.id, file: t.file });
      } else if (detail === "description") {
        matches.push({ id: t.id, description: t.description, file: t.file });
      } else {
        matches.push({
          id: t.id,
          name: t.name,
          description: t.description,
          inputSchema: t.inputSchema,
          file: t.file,
        });
      }
    }
    if (flags.json) {
      console.log(JSON.stringify({ query, detail, count: matches.length, matches }, null, 2));
    } else if (detail === "name") {
      for (const m of matches) console.log(m.id);
    } else if (detail === "description") {
      for (const m of matches) console.log(`${m.id} — ${m.description.replace(/\s+/g, " ").slice(0, 140)}`);
    } else {
      console.log(JSON.stringify(matches, null, 2));
    }
    return 0;
  }

  if (cmd === "pin") {
    const res = pinSchemas(root);
    if (flags.json) console.log(JSON.stringify(res, null, 2));
    else console.log(`pinned ${res.count} file(s) -> ${res.manifestPath}`);
    return 0;
  }

  if (cmd === "verify") {
    const res = verifyPins(root);
    if (flags.json) {
      console.log(JSON.stringify(res, null, 2));
      return res.ok ? 0 : 2;
    }
    if (res.ok) {
      console.log(`verified ${res.checked} pinned file(s): all hashes match`);
      return 0;
    }
    const summary = res.drifts
      .map((d) => `${d.reason} ${d.file} (expected ${d.expected}, actual ${d.actual})`)
      .join("; ");
    throw new BridgeError("HASH_DRIFT", `hash drift detected: ${summary}`, res.drifts);
  }

  if (cmd === "generate") {
    const includeLive = flags["include-live"]
      ? String(flags["include-live"]).split(",").map((s) => s.trim()).filter(Boolean)
      : [];
    const written = await generateCatalogue(root, {
      includeLive,
      configPath: flags.config || null,
    });
    if (flags.json) console.log(JSON.stringify({ count: written.length, files: written }, null, 2));
    else console.log(`generated ${written.length} tool file(s) under ${toPosix(path.join(root, "servers"))}`);
    return 0;
  }

  if (cmd === "call") {
    const server = positional[1];
    const tool = positional[2];
    if (!server || !tool) {
      throw new BridgeError("USAGE", "call requires <server> <tool>");
    }
    const timeoutMs = flags["timeout-ms"] !== undefined ? Number(flags["timeout-ms"]) : DEFAULT_TIMEOUT_MS;
    const memoryMb = flags["memory-mb"] !== undefined ? Number(flags["memory-mb"]) : DEFAULT_MEMORY_MB;
    validateCaps(timeoutMs, memoryMb);

    let toolArgs = {};
    if (flags.args !== undefined) {
      try {
        toolArgs = JSON.parse(String(flags.args));
      } catch (err) {
        throw new BridgeError("INVALID_ARGS", `--args must be valid JSON: ${err.message}`);
      }
    }

    const limit = flags.limit !== undefined ? Number(flags.limit) : DEFAULT_PREVIEW_LIMIT;
    if (!Number.isInteger(limit) || limit < 1) {
      throw new BridgeError("USAGE", `--limit must be a positive integer (got ${flags.limit})`);
    }
    const fullMode = Boolean(flags.full);
    const filterExpr = flags.filter ? String(flags.filter) : null;
    const whereExpr = flags.where ? String(flags.where) : null;
    const indexVal = flags.index !== undefined ? flags.index : null;
    const privateFields = flags["private-fields"]
      ? String(flags["private-fields"]).split(",")
      : [];

    const { servers, policy } = loadServerConfigs(root, flags.config || null);
    const rawResult = await invokeMcpDirect({
      root,
      server,
      tool,
      args: toolArgs,
      timeoutMs,
      servers,
      policy,
    });

    const rows = extractRowsFromMcpResult(rawResult);
    let shaped;
    let usedSrt = null;

    if (filterExpr) {
      usedSrt = resolveSrt(osSandboxMode);
      const sandboxCode = `
        let rows = Array.isArray(input.rows) ? input.rows : [];
        const totalBeforeFilter = rows.length;
        const pred = new Function("row", "index", "return Boolean(" + input.filterExpr + ");");
        rows = rows.filter((row, idx) => pred(row, idx));
        const count = rows.length;
        const items = input.fullMode
          ? rows
          : rows.slice(0, input.limit).map((r) => {
              if (r && typeof r === "object" && "fullText" in r) {
                const { fullText, ...summary } = r;
                return summary;
              }
              return r;
            });
        return {
          server: input.server,
          tool: input.tool,
          totalBeforeFilter,
          count,
          showing: items.length,
          truncated: items.length < count,
          rows: items
        };
      `;
      shaped = await runInKeylessSandbox({
        code: sandboxCode,
        inputData: { server, tool, rows, filterExpr, fullMode, limit },
        timeoutMs,
        memoryMb,
        srtPath: usedSrt,
        root,
        onCallMcp: async () => {
          throw new BridgeError("SANDBOX_DISALLOWED", "callMCP not enabled in single-call filter mode");
        },
      });
      if (!usedSrt) {
        process.stderr.write("WARNING: call --filter ran with --os-sandbox none: no filesystem, network or process isolation\n");
      }
    } else {
      const sel = applyDeclarativeSelection(rows, { where: whereExpr, index: indexVal, fullMode, limit });
      shaped = { server, tool, ...sel };
    }

    const tokeniser = createPrivacyTokeniser(privateFields);
    const scrubbed = tokeniser.scrubValue(shaped);
    scrubbed.tokensRedacted = tokeniser.tokenCount();
    if (filterExpr) scrubbed.osSandbox = usedSrt ? "srt" : "none";
    const outStr = JSON.stringify(scrubbed, null, 2);
    tokeniser.verifyClean(outStr);
    console.log(outStr);
    return 0;
  }

  if (cmd === "exec") {
    const timeoutMs = flags["timeout-ms"] !== undefined ? Number(flags["timeout-ms"]) : DEFAULT_TIMEOUT_MS;
    const memoryMb = flags["memory-mb"] !== undefined ? Number(flags["memory-mb"]) : DEFAULT_MEMORY_MB;
    validateCaps(timeoutMs, memoryMb);

    let code = null;
    if (flags.code) {
      code = String(flags.code);
    } else if (flags.file) {
      const fp = path.resolve(String(flags.file));
      if (!fs.existsSync(fp)) {
        throw new BridgeError("MISSING_FILE", `script file not found: ${toPosix(fp)}`);
      }
      code = fs.readFileSync(fp, "utf8");
    } else {
      throw new BridgeError("USAGE", "exec requires --code <js> or --file <path>");
    }

    if (!fs.existsSync(pinPath(root))) {
      throw new BridgeError(
        "MISSING_PINS",
        `pin file not found: ${relPosix(root, pinPath(root))} (run 'generate' then 'pin' in your project and pass --root)`
      );
    }

    const srtPath = resolveSrt(osSandboxMode);
    const privateFields = flags["private-fields"]
      ? String(flags["private-fields"]).split(",")
      : [];
    const { servers, policy } = loadServerConfigs(root, flags.config || null);
    const tokeniser = createPrivacyTokeniser(privateFields);

    const result = await runInKeylessSandbox({
      code,
      inputData: {},
      timeoutMs,
      memoryMb,
      srtPath,
      root,
      onCallMcp: async (serverTool, args) => {
        const [srv, tl] = String(serverTool).split("/");
        if (!srv || !tl) {
          throw new BridgeError("USAGE", `callMCP expects '<server>/<tool>', got '${serverTool}'`);
        }
        const realArgs = tokeniser.untokeniseValue(args || {});
        const raw = await invokeMcpDirect({
          root,
          server: srv,
          tool: tl,
          args: realArgs,
          timeoutMs,
          servers,
          policy,
        });
        return tokeniser.scrubValue(extractRowsFromMcpResult(raw));
      },
    });

    if (!srtPath) {
      process.stderr.write("WARNING: exec ran with --os-sandbox none: no filesystem, network or process isolation\n");
    }
    const scrubbed = tokeniser.scrubValue(result);
    const outStr = JSON.stringify(scrubbed, null, 2);
    tokeniser.verifyClean(outStr);
    console.log(outStr);
    return 0;
  }

  throw new BridgeError("USAGE", `unknown command '${cmd}'.\n${usageText()}`);
}

const isMain =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(__filename);

if (isMain) {
  const hasProxy = Boolean(
    process.env.HTTPS_PROXY || process.env.https_proxy || process.env.HTTP_PROXY || process.env.http_proxy
  );
  if (hasProxy && process.env.NODE_USE_ENV_PROXY !== "1" && process.env.CODEMODE_PROXY_REEXEC !== "1") {
    const res = spawnSync(process.execPath, [__filename, ...process.argv.slice(2)], {
      stdio: "inherit",
      env: { ...process.env, NODE_USE_ENV_PROXY: "1", CODEMODE_PROXY_REEXEC: "1" },
    });
    process.exit(res.status ?? 2);
  }

  runCli(process.argv.slice(2))
    .then((code) => {
      process.exit(code);
    })
    .catch((err) => {
      let msg =
        err instanceof BridgeError
          ? `${err.code}: ${err.message}`
          : `INTERNAL_ERROR: ${err && err.message ? err.message : String(err)}`;
      if (err instanceof BridgeError && /^MCP_(TOOL|HTTP)_ERROR$/.test(err.code)) {
        // Server-controlled text: tokenise private data and cap the length before it reaches the model.
        msg = `${err.code}: ` + String(createPrivacyTokeniser().scrubValue(String(err.message))).slice(0, 300);
      }
      process.stderr.write(msg.replace(/\r?\n/g, " ") + "\n");
      process.exit(2);
    });
}
