#!/usr/bin/env node
/**
 * MCP Code Mode bridge CLI — zero-dependency Node implementation.
 *
 * Reconciled security model:
 *   - Mandatory SHA-256 pinning (servers/.pins.json covers every
 *     ./servers/<server>/<tool>.ts and servers/.servers.json): a call of a
 *     tool, from `call` or from callMCP in exec code, fails closed with
 *     exit 2 on MISSING_PINS or HASH_DRIFT of that tool's file or of
 *     servers/.servers.json. No --no-verify-pin flag. Once a pin
 *     file exists, list and search check every pin first and exit 2 on a
 *     changed, unpinned or missing tool file; before pin they print the
 *     files as they are. verify checks every file (tests 121 and 122).
 *   - Monotonic policy tightening (tightenPolicy): servers/.servers.json is
 *     the immutable floor; caller --config can only add denyTools /
 *     privilegedTools or narrow allowedTools, never escalate callerRole.
 *   - Path traversal guard (isSafeName + resolved containment): refuses
 *     unsafe server/tool names with UNSAFE_NAME; skips unsafe tools during
 *     generate with a stderr warning.
 *   - OS sandbox via anthropics/sandbox-runtime (srt, Apache-2.0): exec and
 *     call --filter run under srt (no network, denyRead home + project root +
 *     credential dirs on Linux/macOS, allowWrite scratch temp only). Fails
 *     closed with exit 2 (NO_OS_SANDBOX) when srt is absent or unprovisioned
 *     unless explicit --os-sandbox none (which prints a stderr warning).
 *     Before any caller code runs, the sandboxed worker checks that it cannot
 *     list the real home folder or the project root and exits 2
 *     (SANDBOX_HOME_READABLE / SANDBOX_ROOT_READABLE) when it can; on Windows
 *     that happens while srt's profile read grant is in place. Declarative
 *     call (--where, --index, --full) runs zero JS eval.
 *   - Delta-RSS + Buffer.alloc guards on the worker process. srt sets no
 *     memory limit of its own, so under srt on Linux the watchdog adds the
 *     anonymous memory of the child processes the code starts; on macOS and
 *     Windows a child is not counted. On timeout, a kill of the worker's
 *     process tree on Windows (taskkill /T /F) or process group on POSIX
 *     (-pid). Under srt on Linux that ends the sandbox with every process
 *     in it, a detached child included; with no sandbox a detached child
 *     is outside the group and survives. Shown by tests 112 to 114 on
 *     Linux; not run on macOS or Windows.
 *   - The worker starts with API keys stripped from its own environment.
 *     With --os-sandbox none the code runs in a worker thread, in an empty
 *     folder of its own, under Node's permission model: no file read or
 *     write, no child process, no further thread, no native add-on. The
 *     bridge also switches off node:sqlite, signals to other processes, V8
 *     flag changes, the inspector and a listen on a Unix-socket path for
 *     that code. The network stays open, including services on this
 *     machine, and Node does not offer the model as a guarantee against
 *     malicious code. See NO_ISOLATION_LIMITS.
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
// Two shapes PHONE_RE also matches and that are not phone numbers: an IPv4 address (four groups of up to
// three digits, each 255 at most, joined by dots) and a row of years (2024 2025 2026).
function notAPhone(match) {
  const ip = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(match);
  if (ip && ip.slice(1).every((part) => Number(part) <= 255)) return true;
  return /^(?:19|20)\d{2}(?:[ .](?:19|20)\d{2}){2}$/.test(match);
}
const PHONE_RE = /(?<!\w)(?:\+?\d{1,3}[-.\s]?)?(?:\(\d{2,4}\)|\d{2,4})[-.\s]\d{3,4}[-.\s]\d{3,4}(?!\w)/g;
// Proper credential shapes (gitleaks MIT, https://github.com/gitleaks/gitleaks config/gitleaks.toml)
// Scoped by exact prefix + length so ordinary words and docs URLs starting with sk/pk survive unchanged.
const BEARER_RE = /\b(?:Bearer\s+[A-Za-z0-9._\-]{20,}|Bearer\s+(?=[A-Za-z0-9._\-]*\d)[A-Za-z0-9._\-]{12,19}(?![A-Za-z0-9._\-])|(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{24,}|sk-ant-[A-Za-z0-9_\-]{20,}|sk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{20,}|sk-[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_\-]{20,}|AIza[0-9A-Za-z_\-]{35})\b/g;
const EXTRA_SECRET_RES = [
  /\b(?:A3T[A-Z0-9]|AKIA|ASIA|ABIA|ACCA)[A-Z2-7]{16}\b/g,
  /\bgithub_pat_[A-Za-z0-9_]{22,}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{36,}\b/g,
  /\bxox[abposr]-[A-Za-z0-9-]{10,}\b/g,
  // Added in the max test: shapes with a fixed vendor prefix, so ordinary words are left alone.
  /\bnpm_[A-Za-z0-9]{36}\b/g,
  /\bhf_[A-Za-z0-9]{30,}\b/g,
  /\bpypi-[A-Za-z0-9_-]{50,}/g,
  /\bdo[por]_v1_[a-f0-9]{64}\b/g,
  /\bwhsec_[A-Za-z0-9]{24,}\b/g,
  /\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}/g,
  /https:\/\/hooks\.slack\.com\/(?:services|workflows|triggers)\/[A-Za-z0-9+/_-]{20,}/g,
  /https:\/\/(?:ptb\.|canary\.)?discord(?:app)?\.com\/api\/webhooks\/\d+\/[A-Za-z0-9_-]{30,}/g,
  /\b\d{8,10}:AA[A-Za-z0-9_-]{33}(?![A-Za-z0-9_-])/g,
  /(?<![A-Za-z0-9/])1\/\/0[A-Za-z0-9_-]{30,}/g,
];
// user:password@host in an address: the password part only.
const URL_PASSWORD_RE = /\b([a-z][a-z0-9+.-]*:\/\/[^\s:/@]+:)([^\s@/]{3,})(?=@)/gi;
// "Basic <base64>": a token only when the value decodes to printable user:password text.
const BASIC_AUTH_RE = /\b(Basic\s+)([A-Za-z0-9+/]{8,}={0,2})(?![A-Za-z0-9+/=])/g;
// A Cookie or Set-Cookie header line: everything after the name.
const COOKIE_RE = /\b((?:Set-)?Cookie:[ \t]*)([^\r\n]*=[^\r\n]{8,})/g;
// The body of a PEM private key whose BEGIN line is missing: base64 lines, then the END line.
const PEM_TAIL_RE = /(?<![A-Za-z0-9+/=])(?:[A-Za-z0-9+/=]{16,}(?:\s|\\r|\\n)+)+-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----/g;
const PEM_RE = /-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----[\s\S]*?(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|$)/g;
// key = value and key: value. The key may carry a prefix (DB_PASSWORD, aws_secret_access_key) and quotes
// ("password": "..."); a quoted value is taken up to its closing quote, spaces included.
const KV_KEY =
  "(?:password|passwd|pwd|passphrase|secret|api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|session[_-]?token|" +
  "client[_-]?secret|secret[_-]?access[_-]?key|account[_-]?key|private[_-]?key)";
const KV_SECRET_RE = new RegExp(
  "(?<![A-Za-z0-9_.-])((?:[A-Za-z0-9]+[_.-])*" + KV_KEY + "(?:\\\\?[\"'])?\\s*[=:]\\s*)" +
    "(?:(\\\\?[\"'])([^\"'\\\\\\r\\n]{6,})|([^\\s;,&\"']{6,}))",
  "gi"
);
// A value that is plainly not a secret: a type name in code, a placeholder, or a token this tokeniser wrote.
const KV_NOT_A_SECRET_RE =
  /^(?:string|number|boolean|object|undefined|required|optional|<[^>]*>?|\$\{[^}]*\}?|\{\{.*|\*{3,}|x{6,}|\.{3,}|\[(?:SECRET|EMAIL|PHONE|CARD|IBAN|JWT|SSN|ENCODED)_\d+\])[;,)\]}]*$/i;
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
  // A key may also be written as a string, as in JSON: "name": or 'name':. It counts only where a key can
  // stand, straight after the opening brace or a comma of this object, so a string value is never read as a key.
  const quotedKeyRe = new RegExp(`^(['"])${field}\\1\\s*:`);
  let keyPosition = false;
  while (i < objText.length) {
    const ch = objText[i];
    const quotedKey =
      depth === 1 && keyPosition && (ch === "'" || ch === '"') ? quotedKeyRe.exec(objText.slice(i)) : null;
    if ((ch === "'" || ch === '"' || ch === "`") && !quotedKey) {
      keyPosition = false;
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
      keyPosition = depth === 1;
    } else if (ch === "}") {
      depth -= 1;
      keyPosition = false;
    } else if (depth === 1) {
      if (ch === ",") keyPosition = true;
      else if (!/\s/.test(ch)) keyPosition = false;
      const prev = i === 0 ? "" : objText[i - 1];
      if (quotedKey || !/[A-Za-z0-9_$]/.test(prev)) {
        const m = quotedKey || keyRe.exec(objText.slice(i));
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

// The text with every comment and the inside of every string literal turned into spaces (line breaks
// kept, same length). The export is looked for in this copy, so a commented-out `export const x = {`
// above the real one is not read as the tool (test 118).
export function blankCommentsAndStrings(text) {
  const out = text.split("");
  const blank = (from, to) => {
    for (let k = from; k < Math.min(to, out.length); k += 1) {
      if (out[k] !== "\n") out[k] = " ";
    }
  };
  let i = 0;
  while (i < text.length) {
    const ch = text[i];
    if (ch === '"' || ch === "'" || ch === "`") {
      const start = i + 1;
      i += 1;
      while (i < text.length && text[i] !== ch) {
        if (text[i] === "\\") i += 1;
        i += 1;
      }
      blank(start, i);
    } else if (ch === "/" && text[i + 1] === "/") {
      const start = i;
      while (i < text.length && text[i] !== "\n") i += 1;
      blank(start, i);
      continue;
    } else if (ch === "/" && text[i + 1] === "*") {
      const close = text.indexOf("*/", i + 2);
      const end = close === -1 ? text.length : close + 2;
      blank(i, end);
      i = end;
      continue;
    }
    i += 1;
  }
  return out.join("");
}

export function parseToolFile(filePath, root) {
  const text = fs.readFileSync(filePath, "utf8");
  const exportRe = /export\s+(?:const|let|var)\s+[A-Za-z_$][A-Za-z0-9_$]*\s*(?::[^=]+)?=\s*\{/;
  const match = exportRe.exec(blankCommentsAndStrings(text));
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
    // A tool file on disk that the manifest does not list was never reviewed:
    // "all hashes match" would be untrue for the catalogue as it stands.
    let onDisk = [];
    try {
      onDisk = listToolFiles(root).map((f) => relPosix(root, f));
    } catch {
      onDisk = [];
    }
    for (const rel of onDisk) {
      if (!(rel in manifest.files)) toCheck.push(rel);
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

// list and search print names, descriptions and schemas straight from the
// tool files, and that text is what a model reads. Before `pin` there is no
// reviewed state, so the files are printed as they are (generate, read, then
// pin). Once a pin file exists, a tool file that was changed, added or removed
// after the pin was not reviewed, so nothing is printed and the run exits 2.
export function refuseChangedCatalogue(root) {
  if (!fs.existsSync(pinPath(root))) return;
  const check = verifyPins(root);
  if (!check.ok) {
    const d = check.drifts[0];
    const more = check.drifts.length > 1 ? ` and ${check.drifts.length - 1} more` : "";
    throw new BridgeError(
      "HASH_DRIFT",
      `refusing to print the catalogue: ${d.reason} on ${d.file}${more} (run 'verify' for the list, review the change, then 'pin')`,
      check.drifts
    );
  }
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
  // The same two exceptions as scrubString: an SSH remote is no mailbox, an IPv4 address or a row of years no phone.
  for (const m of s.matchAll(new RegExp(EMAIL_RE.source, "gu"))) {
    if (!(m[0].startsWith("git@") && s[m.index + m[0].length] === ":")) return "email";
  }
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
  for (const m of s.matchAll(new RegExp(PHONE_RE.source, "g"))) {
    if (!notAPhone(m[0])) return "phone";
  }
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
    try {
      return scrubStringUnchecked(input);
    } catch (err) {
      // One unbroken value of several million characters overruns the pattern engine's stack (RangeError).
      // Nothing is returned then: an unchecked value must not reach the caller.
      if (err instanceof RangeError) {
        throw new BridgeError(
          "VALUE_TOO_LONG",
          `one text value of ${String(input).length} characters is too long to check for private data, so nothing was returned; ask the tool for less (a filter, a page or a smaller field)`
        );
      }
      throw err;
    }
  }

  function scrubStringUnchecked(input) {
    let out = String(input);
    // Order: PEM -> JWT -> key=value -> Bearer/vendor secrets -> gitleaks secrets -> Unicode email -> IBAN -> Luhn card -> SSN -> phone
    out = out.replace(PEM_RE, (m) => tokenFor("SECRET", m));
    out = out.replace(PEM_TAIL_RE, (m) => tokenFor("SECRET", m));
    out = out.replace(JWT_RE, (m) => tokenFor("JWT", m));
    out = out.replace(COOKIE_RE, (m, lead, value) => lead + tokenFor("SECRET", value));
    out = out.replace(URL_PASSWORD_RE, (m, lead, value) => lead + tokenFor("SECRET", value));
    out = out.replace(BASIC_AUTH_RE, (m, lead, value) => {
      // RFC 7617 credentials are UTF-8, so a password with an accent or a non-Latin letter is still a password.
      const text = Buffer.from(value, "base64").toString("utf8");
      return /^[^\x00-\x1f\x7f�:]+:[^\x00-\x1f\x7f�]+$/.test(text) ? lead + tokenFor("SECRET", value) : m;
    });
    out = out.replace(KV_SECRET_RE, (m, lead, quote, quoted, bare) => {
      const value = quoted !== undefined ? quoted : bare;
      if (KV_NOT_A_SECRET_RE.test(value)) return m;
      return lead + (quote || "") + tokenFor("SECRET", value);
    });
    out = out.replace(BEARER_RE, (m) => tokenFor("SECRET", m));
    for (const re of EXTRA_SECRET_RES) {
      out = out.replace(re, (m) => tokenFor("SECRET", m));
    }
    // git@host:owner/repo is an SSH remote, not a mailbox.
    out = out.replace(EMAIL_RE, (m, at, whole) => (m.startsWith("git@") && whole[at + m.length] === ":" ? m : tokenFor("EMAIL", m)));
    out = out.replace(IBAN_RE, (m) => tokenFor("IBAN", m));
    out = out.replace(CARD_RE, (m) => {
      const digits = m.replace(/\D/g, "");
      return luhnOk(digits) ? tokenFor("CARD", m) : m;
    });
    out = out.replace(SSN_RE, (m) => tokenFor("SSN", m));
    out = out.replace(PHONE_RE, (m) => (notAPhone(m) ? m : tokenFor("PHONE", m)));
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

// A deny file is only as good as the keys the bridge reads from it. A key it
// does not know (a misspelt "denyTools", an "authpolicy", a deny list placed
// outside authPolicy) used to be skipped without a word, so the rule the
// author meant was never applied. Unknown keys are refused: fail closed.
export const CONFIG_TOP_KEYS = Object.freeze(["mcpServers", "authPolicy"]);
export const AUTH_POLICY_KEYS = Object.freeze([
  "denyTools",
  "allowedTools",
  "privilegedTools",
  "callerRole",
  "allowedRoles",
  "reason",
]);

function editDistance(a, b) {
  const prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    let diag = prev[0];
    prev[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const up = prev[j];
      prev[j] = Math.min(prev[j] + 1, prev[j - 1] + 1, diag + (a[i - 1] === b[j - 1] ? 0 : 1));
      diag = up;
    }
  }
  return prev[b.length];
}

function nearestKey(key, known) {
  const norm = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, "");
  const k = norm(key);
  let best = null;
  let bestDist = 4;
  for (const cand of known) {
    const d = editDistance(k, norm(cand));
    if (d < bestDist) {
      best = cand;
      bestDist = d;
    }
  }
  return best;
}

function quoteKey(key) {
  // The key comes from a file the caller wrote: print it in one line, ASCII only.
  return "'" + JSON.stringify(String(key)).slice(1, -1).replace(/[^\x20-\x7e]/g, "?").slice(0, 80) + "'";
}

function isPlainObject(v) {
  return v !== null && typeof v === "object" && !Array.isArray(v);
}

// A rule with a value of the wrong type is as dead as a misspelt key:
// "denyTools": "demo/drop_db" (a string where a list belongs) used to load and
// deny nothing, and a string "allowedTools" was read as "no allow-list".
export const AUTH_POLICY_LIST_KEYS = Object.freeze({
  denyTools: "tool names",
  allowedTools: "tool names",
  privilegedTools: "tool names",
  allowedRoles: "role names",
});
export const AUTH_POLICY_STRING_KEYS = Object.freeze(["callerRole", "reason"]);

function jsonTypeName(v) {
  if (v === null) return "null";
  if (Array.isArray(v)) return "a list";
  if (typeof v === "object") return "an object";
  if (typeof v === "string") return v.trim() === "" ? "an empty string" : "a string";
  return `a ${typeof v}`;
}

function policyValueProblem(key, value) {
  if (key in AUTH_POLICY_LIST_KEYS) {
    const what = AUTH_POLICY_LIST_KEYS[key];
    const example = what === "role names" ? '["admin"]' : '["server/tool"]';
    if (!Array.isArray(value)) {
      return `"${key}" must be a list of ${what}, such as ${example}, but it is ${jsonTypeName(value)}`;
    }
    for (let i = 0; i < value.length; i++) {
      if (typeof value[i] !== "string" || value[i].trim() === "") {
        return `"${key}" must be a list of ${what}, but entry ${i + 1} is ${jsonTypeName(value[i])}`;
      }
    }
    return null;
  }
  if (AUTH_POLICY_STRING_KEYS.includes(key) && typeof value !== "string") {
    return `"${key}" must be a string, but it is ${jsonTypeName(value)}`;
  }
  return null;
}

// A server entry of the wrong shape used to load: "args": "a b" was dropped
// without a word, a misspelt "comand" left an entry the bridge could not call,
// and "mcpServers": [...] was merged index by index. Each entry is checked
// when the file is read. A value is never printed: it can hold a token.
export const SERVER_ENTRY_KEYS = Object.freeze([
  "type",
  "url",
  "serverUrl",
  "headers",
  "command",
  "args",
  "env",
  "fixturePath",
  "statePath",
]);
export const SERVER_ENTRY_TYPES = Object.freeze(["mock", "http", "sse", "streamable-http", "stdio"]);
const SERVER_URL_KEYS = ["url", "serverUrl"];
const SERVER_STRING_KEYS = ["command", "fixturePath", "statePath"];
const SERVER_STRING_MAP_KEYS = ["env", "headers"];

function isHttpUrl(value) {
  try {
    const u = new URL(value);
    return u.protocol === "http:" || u.protocol === "https:";
  } catch {
    return false;
  }
}

// strict: the file is the bridge's own (servers/.servers.json, --config), so a
// key or type it does not know is refused. Not strict: the file belongs to
// another program (a home config), so only the JSON type of each key the
// bridge reads is checked.
export function serverEntryProblems(name, entry, { strict = true } = {}) {
  const who = `server ${quoteKey(name)}`;
  if (!isPlainObject(entry)) {
    return [`${who} must be a JSON object, but it is ${jsonTypeName(entry)}`];
  }
  const problems = [];
  const has = (key) => Object.prototype.hasOwnProperty.call(entry, key);
  if (strict) {
    for (const key of Object.keys(entry)) {
      if (SERVER_ENTRY_KEYS.includes(key)) continue;
      const hint = nearestKey(key, SERVER_ENTRY_KEYS);
      problems.push(`${who}: unknown key ${quoteKey(key)}${hint ? ` (did you mean '${hint}'?)` : ""}`);
    }
  }
  let typeOk = true;
  if (has("type")) {
    if (typeof entry.type !== "string") {
      typeOk = false;
      problems.push(`${who}: "type" must be a string, but it is ${jsonTypeName(entry.type)}`);
    } else if (strict && !SERVER_ENTRY_TYPES.includes(entry.type)) {
      typeOk = false;
      problems.push(`${who}: "type" is ${quoteKey(entry.type)}, which the bridge does not know (known: ${SERVER_ENTRY_TYPES.join(", ")})`);
    }
  }
  for (const key of SERVER_URL_KEYS) {
    if (!has(key)) continue;
    if (typeof entry[key] !== "string" || (strict && entry[key].trim() === "")) {
      problems.push(`${who}: "${key}" must be an http or https address, but it is ${jsonTypeName(entry[key])}`);
    } else if (strict && !isHttpUrl(entry[key])) {
      problems.push(`${who}: "${key}" must be an http or https address`);
    }
  }
  for (const key of SERVER_STRING_KEYS) {
    if (has(key) && (typeof entry[key] !== "string" || (strict && entry[key].trim() === ""))) {
      problems.push(`${who}: "${key}" must be a string, but it is ${jsonTypeName(entry[key])}`);
    }
  }
  if (has("args")) {
    if (!Array.isArray(entry.args)) {
      problems.push(`${who}: "args" must be a list of strings, such as ["server.js"], but it is ${jsonTypeName(entry.args)}`);
    } else {
      const bad = entry.args.findIndex((a) => typeof a !== "string");
      if (bad !== -1) {
        problems.push(`${who}: "args" must be a list of strings, but entry ${bad + 1} is ${jsonTypeName(entry.args[bad])}`);
      }
    }
  }
  for (const key of SERVER_STRING_MAP_KEYS) {
    if (!has(key)) continue;
    if (!isPlainObject(entry[key])) {
      problems.push(`${who}: "${key}" must be a JSON object of string values, but it is ${jsonTypeName(entry[key])}`);
      continue;
    }
    for (const [k, v] of Object.entries(entry[key])) {
      if (typeof v !== "string") {
        problems.push(`${who}: "${key}" value for ${quoteKey(k)} must be a string, but it is ${jsonTypeName(v)}`);
        break;
      }
    }
  }
  if (strict && typeOk) {
    const type = has("type") ? entry.type : null;
    const hasUrl = has("url") || has("serverUrl");
    if (type === "mock") {
      if (!has("fixturePath")) problems.push(`${who}: type "mock" needs "fixturePath"`);
      if (hasUrl || has("command")) problems.push(`${who}: it has "${hasUrl ? "url" : "command"}", but "type" is "mock"; a mock server reads its fixture only`);
    } else if (type === "stdio") {
      if (!has("command")) problems.push(`${who}: type "stdio" needs "command"`);
      if (hasUrl) problems.push(`${who}: it has an address, but "type" is "stdio"; give "command" or an address, not both`);
    } else if (type !== null) {
      if (!hasUrl) problems.push(`${who}: type "${type}" needs "url" or "serverUrl"`);
      if (has("command")) problems.push(`${who}: it has "command", but "type" is "${type}"; give "command" or an address, not both`);
    } else if (!hasUrl && !has("command")) {
      problems.push(`${who}: no transport; give "url" or "serverUrl", or "command", or type "mock" with "fixturePath"`);
    } else if (hasUrl && has("command")) {
      problems.push(`${who}: two transports, an address and "command"; the bridge would use the address and never start the command, so give one`);
    }
    if (has("url") && has("serverUrl") && typeof entry.url === "string" && typeof entry.serverUrl === "string" && entry.url !== entry.serverUrl) {
      problems.push(`${who}: "url" and "serverUrl" differ; give one address`);
    }
  }
  return problems;
}

// A server name becomes a folder under servers/ and a key in the server map.
// "__proto__" as a key replaces the prototype of that map (an entry inside it
// then answers for any server name and skips every check), so it is refused
// in every file. The bridge's own files also refuse names that cannot be a
// folder name.
export function serverNameProblem(name, { strict = true } = {}) {
  if (name === "__proto__") {
    return `server ${quoteKey(name)}: this name cannot be used for a server`;
  }
  if (!strict) return null;
  if (name.trim() === "") return "a server has an empty name";
  if (!isSafeName(name)) {
    return `server ${quoteKey(name)}: a server name is used as a folder name under servers/ and may hold letters, digits, '.', '_' and '-' only (128 at most, starting with a letter or digit); a server with another name could never be called`;
  }
  return null;
}

// Which transport a server entry uses. A stated type decides; without one an
// address wins over a command (the bridge's own files refuse an entry with both).
export function transportOf(cfg) {
  if (!cfg || typeof cfg !== "object") return null;
  if (cfg.type === "mock") return "mock";
  if (cfg.type === "stdio" && cfg.command) return "stdio";
  if (cfg.url || cfg.serverUrl || cfg.type === "http") return "http";
  if (cfg.command) return "stdio";
  return null;
}

// Own entries only: "constructor" or "toString" must not find Object.prototype.
export function findServer(servers, name) {
  if (!servers || typeof name !== "string") return null;
  if (!Object.prototype.hasOwnProperty.call(servers, name)) return null;
  const cfg = servers[name];
  return isPlainObject(cfg) ? cfg : null;
}

// JSON.parse keeps the last of two equal keys without a word. In a deny file
// that silently drops a rule ("denyTools" written twice, "authPolicy" written
// twice), so the text is walked once more and every key seen twice in one
// object is reported with the path of that object. `text` must be valid JSON.
export function duplicateJsonKeys(text) {
  const found = [];
  const stack = [];
  const n = text.length;
  let i = 0;
  while (i < n) {
    const ch = text[i];
    if (ch === '"') {
      let j = i + 1;
      while (j < n && text[j] !== '"') j += text[j] === "\\" ? 2 : 1;
      const top = stack[stack.length - 1];
      if (top && top.keys && top.expectKey) {
        let key = text.slice(i + 1, j);
        if (key.includes("\\")) {
          try { key = JSON.parse(text.slice(i, j + 1)); } catch { /* keep the raw text */ }
        }
        if (top.keys.has(key)) found.push({ key, path: top.path });
        top.keys.add(key);
        top.lastKey = key;
        top.expectKey = false;
      }
      i = j + 1;
      continue;
    }
    if (ch === "{" || ch === "[") {
      const top = stack[stack.length - 1];
      const here = !top ? [] : top.keys ? [...top.path, top.lastKey] : [...top.path, "[]"];
      stack.push(ch === "{" ? { keys: new Set(), expectKey: true, lastKey: null, path: here } : { keys: null, path: here });
    } else if (ch === "}" || ch === "]") {
      stack.pop();
    } else if (ch === ",") {
      const top = stack[stack.length - 1];
      if (top && top.keys) top.expectKey = true;
    }
    i += 1;
  }
  return found;
}

function duplicateKeyProblems(text, { only = null } = {}) {
  const problems = [];
  for (const { key, path: at } of duplicateJsonKeys(text)) {
    if (only && !only(key, at)) continue;
    const where = at.length === 0 ? "at the top level" : `inside ${at.map((part) => quoteKey(part)).join(" > ")}`;
    problems.push(`${quoteKey(key)} is written twice ${where}`);
  }
  return problems;
}

const DUPLICATE_KEY_NOTE = "JSON keeps only the last of two equal keys, so the first would be dropped without a word";

export function validateConfigKeys(cfg, label) {
  if (!isPlainObject(cfg)) {
    throw new BridgeError("INVALID_CONFIG", `${label} must hold one JSON object; refusing to run without its rules`);
  }
  const problems = [];
  for (const key of Object.keys(cfg)) {
    if (CONFIG_TOP_KEYS.includes(key)) continue;
    if (AUTH_POLICY_KEYS.includes(key)) {
      problems.push(`${quoteKey(key)} is a policy key and is only read inside "authPolicy"`);
      continue;
    }
    const hint = nearestKey(key, CONFIG_TOP_KEYS);
    problems.push(`unknown key ${quoteKey(key)}${hint ? ` (did you mean '${hint}'?)` : ""}`);
  }
  if ("authPolicy" in cfg) {
    if (!isPlainObject(cfg.authPolicy)) {
      problems.push('"authPolicy" must be a JSON object');
    } else {
      for (const key of Object.keys(cfg.authPolicy)) {
        if (AUTH_POLICY_KEYS.includes(key)) {
          const typeProblem = policyValueProblem(key, cfg.authPolicy[key]);
          if (typeProblem) problems.push(typeProblem);
          continue;
        }
        const hint = nearestKey(key, AUTH_POLICY_KEYS);
        problems.push(`unknown authPolicy key ${quoteKey(key)}${hint ? ` (did you mean '${hint}'?)` : ""}`);
      }
    }
  }
  let serverProblem = false;
  if ("mcpServers" in cfg) {
    if (!isPlainObject(cfg.mcpServers)) {
      serverProblem = true;
      problems.push(`"mcpServers" must be a JSON object of named servers, but it is ${jsonTypeName(cfg.mcpServers)}`);
    } else {
      for (const [name, entry] of Object.entries(cfg.mcpServers)) {
        const nameProblem = serverNameProblem(name, { strict: true });
        if (nameProblem) {
          problems.push(nameProblem);
          continue;
        }
        const found = serverEntryProblems(name, entry, { strict: true });
        if (found.length > 0) serverProblem = true;
        problems.push(...found);
      }
    }
  }
  if (problems.length > 0) {
    throw new BridgeError(
      "INVALID_CONFIG",
      `${label}: ${problems.join("; ")}. A key the bridge does not know, or a value of the wrong type, would be ignored, so the file is refused. ` +
        `Known keys: ${CONFIG_TOP_KEYS.join(", ")}; inside authPolicy: ${AUTH_POLICY_KEYS.join(", ")}` +
        (serverProblem ? `; inside a server entry: ${SERVER_ENTRY_KEYS.join(", ")}` : "")
    );
  }
}

// Reads a config file that must be JSON when it is there. Absent is fine
// (null); present but unreadable or not JSON is refused. `lost` says what the
// bridge would run without, `fix` what the reader can do about it.
function readConfigJsonStrict(file, label, { lost, fix, emptyIsAbsent = false }) {
  // lstat, not existsSync: a link to itself or to nothing is "not there" for
  // existsSync, and a policy file like that was then read as "no policy".
  try {
    fs.lstatSync(file);
  } catch (err) {
    if (err && (err.code === "ENOENT" || err.code === "ENOTDIR")) return null;
    throw new BridgeError(
      "INVALID_CONFIG",
      `${label} exists but cannot be read (${(err && err.code) || "read error"}); refusing to run without ${lost}`
    );
  }
  let bytes;
  try {
    bytes = fs.readFileSync(file);
  } catch (err) {
    const code = (err && err.code) || "read error";
    const why = code === "ELOOP" || code === "ENOENT" ? `${code}: it is a link that leads nowhere` : code;
    throw new BridgeError(
      "INVALID_CONFIG",
      `${label} exists but cannot be read (${why}); refusing to run without ${lost}`
    );
  }
  let text;
  try {
    // fatal: bytes that are not UTF-8 used to be replaced and the file read anyway.
    text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  } catch {
    throw new BridgeError(
      "INVALID_CONFIG",
      `${label} is not valid UTF-8 (it may be saved as UTF-16 or Latin-1; save it as UTF-8 without BOM); refusing to run without ${lost}. ${fix}`
    );
  }
  if (emptyIsAbsent && text.trim() === "") return null;
  try {
    return { value: JSON.parse(text), text };
  } catch {
    const why =
      text.trim() === ""
        ? "the file is empty"
        : text.charCodeAt(0) === 0xfeff
          ? "it starts with a byte-order mark; save it as UTF-8 without BOM"
          : "check for a trailing comma, a comment or a missing quote";
    // The parser's own message can quote the file, which may hold tokens: it is not printed.
    throw new BridgeError(
      "INVALID_CONFIG",
      `${label} is not valid JSON (${why}); refusing to run without ${lost}. ${fix}`
    );
  }
}

function refuseDuplicateKeys(text, label, options = {}) {
  const problems = duplicateKeyProblems(text, options);
  if (problems.length > 0) {
    throw new BridgeError("INVALID_CONFIG", `${label}: ${problems.slice(0, 5).join("; ")}. ${DUPLICATE_KEY_NOTE}, so the file is refused`);
  }
}

// servers/.servers.json is the policy floor. A file that is there but cannot
// be read as JSON used to count as absent, so its deny rules vanished without
// a word. Absent stays fine (null); present but unreadable is refused.
function readRepoPolicyFile(root) {
  const label = "servers/.servers.json";
  const read = readConfigJsonStrict(repoPolicyPath(root), label, {
    lost: "its rules",
    fix: "Fix the file, or delete it if you mean to have no policy, then run pin again",
  });
  if (!read) return null;
  // null, false or 0 are valid JSON but no policy: refused here, never read as "absent".
  validateConfigKeys(read.value, label);
  refuseDuplicateKeys(read.text, label);
  return read.value;
}

// The two home configs belong to other programs (Claude Code, Antigravity).
// They were read with readJsonSafe, so a file with one trailing comma counted
// as absent and its servers vanished without a word. They are now refused
// when they are there but cannot be read, are not JSON, are not one JSON
// object, hold an "mcpServers" that is not an object, or hold a server entry
// whose "type", "url", "serverUrl", "command", "args", "env", "headers",
// "fixturePath" or "statePath" has the wrong JSON type.
// Three things stay lenient, on purpose:
//   - keys the bridge does not read (other top-level keys, other keys in a
//     server entry, a "type" it does not know): the other program owns the
//     file and adds keys of its own, and the bridge reads no rule from them;
//   - a home file that is empty or only whitespace counts as "no servers":
//     it holds no server and no rule, so nothing is lost;
//   - the bridge takes no authPolicy from a home file, so no deny rule can
//     be lost there. Rules live in servers/.servers.json and --config only.
export const HOME_CONFIG_FILES = Object.freeze([
  { label: "~/.claude.json", parts: [".claude.json"], source: "claude" },
  { label: "~/.gemini/antigravity/mcp_config.json", parts: [".gemini", "antigravity", "mcp_config.json"], source: "antigravity" },
]);

export function loadHomeServers(home = os.homedir()) {
  const merged = {};
  for (const { label, parts, source } of HOME_CONFIG_FILES) {
    const read = readConfigJsonStrict(path.join(home, ...parts), label, {
      lost: "the servers it defines",
      fix: "Fix the file, or move it aside if you do not use its servers here",
      emptyIsAbsent: true,
    });
    if (!read) continue;
    const cfg = read.value;
    if (!isPlainObject(cfg)) {
      throw new BridgeError(
        "INVALID_CONFIG",
        `${label} must hold one JSON object, but it holds ${jsonTypeName(cfg)}; refusing to run without the servers it defines`
      );
    }
    // Only the part the bridge reads is checked for keys written twice.
    const inServers = (key, at) => (at.length === 0 && key === "mcpServers") || at[0] === "mcpServers";
    refuseDuplicateKeys(read.text, label, { only: inServers });
    if (!("mcpServers" in cfg) || cfg.mcpServers === null) continue;
    const problems = [];
    if (!isPlainObject(cfg.mcpServers)) {
      problems.push(`"mcpServers" must be a JSON object of named servers, but it is ${jsonTypeName(cfg.mcpServers)}`);
    } else {
      for (const [name, entry] of Object.entries(cfg.mcpServers)) {
        const nameProblem = serverNameProblem(name, { strict: false });
        if (nameProblem) problems.push(nameProblem);
        else problems.push(...serverEntryProblems(name, entry, { strict: false }));
      }
    }
    if (problems.length > 0) {
      throw new BridgeError(
        "INVALID_CONFIG",
        `${label}: ${problems.join("; ")}. A server entry of the wrong shape cannot be called, so the file is refused. ` +
          `Keys the bridge reads in a server entry: ${SERVER_ENTRY_KEYS.join(", ")}`
      );
    }
    for (const [name, entry] of Object.entries(cfg.mcpServers)) {
      merged[name] = { ...entry, _source: source };
    }
  }
  return merged;
}

export function loadServerConfigs(root, explicitConfigPath = null) {
  const merged = loadHomeServers();
  let policy = null;

  // Repo-local servers/.servers.json (authoritative policy floor)
  const localCfg = readRepoPolicyFile(root);
  if (localCfg) {
    if (localCfg.mcpServers) Object.assign(merged, localCfg.mcpServers);
    if (localCfg.authPolicy) policy = localCfg.authPolicy;
  }

  if (explicitConfigPath) {
    const abs = path.resolve(explicitConfigPath);
    let expThere = true;
    try {
      fs.lstatSync(abs);
    } catch (err) {
      expThere = !(err && (err.code === "ENOENT" || err.code === "ENOTDIR"));
    }
    if (!expThere) {
      throw new BridgeError("MISSING_CONFIG", `config file not found: ${toPosix(abs)}`);
    }
    const expLabel = `config file ${toPosix(abs)}`;
    const expRead = readConfigJsonStrict(abs, expLabel, {
      lost: "the servers and rules it defines",
      fix: "Fix the file, or leave --config out",
    });
    const exp = expRead ? expRead.value : null;
    validateConfigKeys(exp, expLabel);
    refuseDuplicateKeys(expRead.text, expLabel);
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

  const cfg = findServer(servers, server);
  if (!cfg) {
    throw new BridgeError("UNKNOWN_SERVER", `MCP server '${server}' is not configured`);
  }

  let result;
  const transport = transportOf(cfg);
  if (transport === "mock") {
    result = mockMcpCall(cfg, tool, args);
  } else if (transport === "http") {
    result = await httpMcpRequest(cfg, "tools/call", { name: tool, arguments: args || {} }, timeoutMs);
  } else if (transport === "stdio") {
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
      // Split the untrimmed text so `line` is the 1-based line number in the
      // original text; blank lines are left out; leading indentation is kept.
      const lines = texts
        .join("\n")
        .split(/\r?\n/)
        .map((l, i) => ({ line: i + 1, text: l.trimEnd() }))
        .filter((l) => l.text.trim() !== "");
      return lines.map((l, idx) => ({ index: idx + 1, line: l.line, text: l.text }));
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
    // Digits only: Number() would also take "", " ", "0x1" and "1e2".
    const idx = /^\d+$/.test(String(index)) ? Number(index) : NaN;
    if (!Number.isInteger(idx)) {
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

// What --os-sandbox none blocks and leaves open. Each point is proven by a test
// in scripts/tests/codemode.test.mjs (57 to 59, 89 to 94); keep the two in step.
export const NO_ISOLATION_LIMITS =
  "no OS sandbox. The code runs in a worker thread under Node's permission model, with no API keys in its environment: " +
  "it cannot read or write files, start a child process, start a worker thread or load a native add-on. " +
  "The bridge also switches off what that model does not cover: node:sqlite, signals to other processes, V8 flag changes, the inspector and a listen on a Unix-socket path. " +
  "Not blocked: the network, including services on this machine, and the code can see your user name, home path and host name. " +
  "Node describes this model as a seat belt for trusted code, not a guarantee against malicious code, so use srt for code you do not trust";

// What the timeout kill reaches, said per system and only as far as a run has
// shown it. POSIX kills the worker's process group. Under srt on Linux that
// ends the sandbox, and the sandbox takes every process in it along, a
// detached one included (test 113 of scripts/tests/codemode.test.mjs; with no
// sandbox the same child survives the same kill). Not run on macOS, where
// srt has no process list of its own, so the note stays careful there. With
// --os-sandbox none the code cannot start a child process at all (test 58).
export function timeoutKillNote({ srt = false, platform = process.platform } = {}) {
  if (platform === "win32") return "the worker's process tree was killed with taskkill /T /F";
  if (!srt) return "the worker's process group was killed; the code could not start a child process";
  if (platform === "linux") {
    return "the worker's process group was killed and the srt sandbox was ended with every process in it, a detached one included";
  }
  return "the worker's process group was killed; a detached process it started is not in that group, and whether srt ends it was not run on macOS";
}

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

/**
 * Isolation targets the sandboxed worker checks BEFORE it runs any caller code.
 *
 * The bridge promises that sandboxed code cannot list the real user's home
 * folder or the project root. On Linux and macOS srt's denyRead list makes
 * both look empty. On Windows the bridge passes no deny list, and srt's
 * profile read grant (applied by `srt windows-install` unless
 * `--skip-profile-grant` is given) makes the real profile folder listable to
 * the sandbox account. The worker therefore tries to list each target itself
 * and refuses to run caller code when it sees anything other than the entries
 * that lead to a path the bridge allowed on purpose (the scratch folder, the
 * Node folder, the srt package). Entry names are counted, never reported.
 */
export function isolationTargets({ home, root, allowRead = [], platform = process.platform }) {
  const p = platform === "win32" ? path.win32 : path.posix;
  const fold = platform === "win32";
  const expectedUnder = (dir) => {
    const names = new Set();
    for (const allowed of allowRead) {
      const rel = p.relative(dir, allowed);
      if (!rel || rel.startsWith("..") || p.isAbsolute(rel)) continue;
      const first = rel.split(p.sep)[0];
      names.add(fold ? first.toLowerCase() : first);
    }
    return [...names];
  };
  const targets = [];
  if (home) {
    targets.push({
      code: "SANDBOX_HOME_READABLE",
      path: home,
      fold,
      expected: expectedUnder(home),
      dirs: [".ssh", ".aws", ".gnupg"].map((d) => p.join(home, d)),
      files: [".npmrc", ".gitconfig", ".git-credentials", ".netrc"].map((f) => p.join(home, f)),
      message:
        "the sandbox can read the real home folder ({n} entries or credential files visible to sandboxed code); refusing to run the code. " +
        (fold
          ? "On Windows this is srt's profile read grant: remove it with 'srt-win profile forget' (srt-win.exe ships inside the sandbox-runtime package under vendor/srt-win/), or install with 'srt windows-install --skip-profile-grant', then run again."
          : "Check the sandbox-runtime install (Linux needs bubblewrap and socat) and run again."),
    });
  }
  if (root) {
    targets.push({
      code: "SANDBOX_ROOT_READABLE",
      path: root,
      fold,
      expected: expectedUnder(root),
      dirs: [p.join(root, "servers")],
      files: [p.join(root, "servers", ".pins.json"), p.join(root, "servers", ".servers.json")],
      message:
        "the sandbox can read the project root ({n} entries or files visible to sandboxed code); refusing to run the code. " +
        (fold
          ? "Keep the project where the sandbox account cannot read it (inside your user profile once srt's profile read grant is removed), then run again."
          : "Check the sandbox-runtime install (Linux needs bubblewrap and socat) and run again."),
    });
  }
  return targets;
}

function realOrSame(p) {
  try {
    return fs.realpathSync.native(p);
  } catch {
    return p;
  }
}

/**
 * The folder under which each srt run gets its own scratch folder.
 *
 * - CODEMODE_TMPDIR, when set, is used on every system. It must be an
 *   absolute path (on Windows with a drive letter or a \\server\share root),
 *   because srt's settings name the run folder and a relative path would
 *   mean a different folder to each process.
 * - Otherwise, outside Windows: the system temp folder.
 * - Otherwise, on Windows: <ProgramData>\srt\tmp. Reported from one Windows
 *   11 laptop: without srt's profile read grant the sandbox account cannot
 *   read %TEMP%, which lives inside the user's profile, and the bridge
 *   refuses to run code while that grant is in place
 *   (SANDBOX_HOME_READABLE).
 *
 * A folder that cannot be created is an error (SCRATCH_DIR_UNUSABLE, exit 2
 * from the command line), never a silent move to another folder: on Windows
 * the other folder is the one the sandbox account cannot read.
 *
 * platform, env, tmpdir and mkdir are arguments so that the Windows branch
 * can be tested on any system; each defaults to the real one.
 */
export function sandboxScratchBase({
  platform = process.platform,
  env = process.env,
  tmpdir = os.tmpdir,
  mkdir = (dir) => fs.mkdirSync(dir, { recursive: true }),
} = {}) {
  const isWin = platform === "win32";
  const p = isWin ? path.win32 : path.posix;
  const create = (dir, hint) => {
    try {
      mkdir(dir);
    } catch (err) {
      throw new BridgeError(
        "SCRATCH_DIR_UNUSABLE",
        `cannot create the sandbox scratch folder ${toPosix(dir)} (${(err && err.code) || "error"}); ${hint}, then run again`
      );
    }
    return dir;
  };
  const explicit = env.CODEMODE_TMPDIR;
  if (explicit) {
    const absolute = p.isAbsolute(explicit) && (!isWin || /^(?:[A-Za-z]:[\\/]|[\\/]{2})/.test(explicit));
    if (!absolute) {
      throw new BridgeError(
        "INVALID_TMPDIR",
        `CODEMODE_TMPDIR must be an absolute path${isWin ? " with a drive letter" : ""} (got ${toPosix(explicit)})`
      );
    }
    return create(explicit, "point CODEMODE_TMPDIR at a folder you can write to");
  }
  if (!isWin) return tmpdir();
  return create(
    p.join(env.ProgramData || "C:\\ProgramData", "srt", "tmp"),
    "set CODEMODE_TMPDIR to an absolute path of a folder outside your user profile that you can write to"
  );
}

function srtLaunch(srtPath, root, memoryMb, bootstrapSource, runPayload) {
  const work = fs.mkdtempSync(path.join(sandboxScratchBase(), "codemode-sbx-"));
  const bootFile = path.join(work, "boot.cjs");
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
  // Isolation check: the worker lists the real home folder and the project root
  // before it runs caller code and refuses to continue if either is readable.
  const targets = isolationTargets({
    home: realOrSame(home),
    root: realOrSame(root),
    allowRead: allowRead.map(realOrSame),
  });
  fs.writeFileSync(
    bootFile,
    bootstrapSource.replace("__ISOLATION_TARGETS__", () => JSON.stringify(targets)),
    "utf8"
  );
  // On Windows, srt-sandbox is a separate restricted user account. Passing denyRead
  // on Windows causes srt-win acl stamp to propagate inheriting ACEs across parent
  // directories (C:\Users, %TEMP%), stalling past the timeout, so no deny list is
  // passed there. That account does NOT get EPERM on the real profile by default:
  // srt's profile read grant makes the profile folder listable (measured on a
  // Windows 11 laptop on 11 Dec 2026: 241 entries of the real home were listed from
  // inside the sandbox). The isolation check above is what stops caller code in
  // that state. On Linux/macOS (bubblewrap/sandbox-exec), the sandbox shares the
  // caller's UID and requires explicit denyRead/denyWrite rules.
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

// --os-sandbox none used to start the worker as a plain Node process: the code
// could read any file, start child processes and start threads. It now runs
// under Node's permission model. Two processes' worth of care are needed:
//   - The memory watchdog must sit on another thread than the code, or a
//     synchronous loop starves it. A process that may start threads
//     (--allow-worker) can also start one with its own, empty flags, and
//     that thread is outside the permission model (seen on Node 22 and 24).
//   - So the process started here is a small supervisor that holds
//     --allow-worker and runs no caller code. It starts the worker source in
//     one thread whose own flags are the permission flag alone: no file
//     access, no child process, no further thread. The supervisor passes
//     stdin and stdout through and watches the memory.
//   - Node's permission model does not cover everything. Measured on Node
//     22.23 and 24.22: node:sqlite read and created files, process.kill sent
//     signals (a SIGUSR1 to the bridge opened the Node debugger on
//     127.0.0.1:9229, and the code then ran anything inside the bridge
//     through that port), v8.setFlagsFromString made V8 write trace files,
//     and a listen on a Unix-socket path left a socket file. So the worker
//     gets --no-experimental-sqlite where this Node knows the flag, and
//     NO_SANDBOX_LOCKDOWN runs in it before any caller code: it refuses to
//     go on when the permission model is off or node:sqlite still loads, and
//     it replaces process.kill, process._kill, v8.setFlagsFromString,
//     os.setPriority, the inspector session and the Unix-socket listen with
//     functions that throw ERR_ACCESS_DENIED. The bridge itself ignores
//     SIGUSR1 so that no signal can open its debugger.
// Not blocked: the network, including services on this machine. The code can
// also see the user name, home path and host name. Node documents the model
// as a seat belt for trusted code; the lockdown is the same kind of belt.
export function pickPermissionFlag(allowedFlags = process.allowedNodeEnvironmentFlags) {
  if (!allowedFlags.has("--allow-worker")) return null;
  if (allowedFlags.has("--permission")) return "--permission";
  if (allowedFlags.has("--experimental-permission")) return "--experimental-permission";
  return null;
}

// Runs in the worker thread before the worker source, under --os-sandbox none only.
export const NO_SANDBOX_LOCKDOWN = [
  '(() => {',
  '  const _stop = (why) => {',
  '    try { require("node:fs").writeSync(1, JSON.stringify({ type: "error", code: "NO_PERMISSION_MODEL", message: "--os-sandbox none refused to run the code: " + why }) + "\\n"); } catch {}',
  '    process.exit(2);',
  '  };',
  '  const _perm = process.permission;',
  '  if (!_perm || typeof _perm.has !== "function") _stop("Node\'s permission model is not on in the worker thread");',
  '  for (const _scope of ["fs.read", "fs.write", "child", "worker"]) {',
  '    if (_perm.has(_scope)) _stop("the worker thread still holds the " + _scope + " permission");',
  '  }',
  '  let _sqlite = false;',
  '  try { require("node:sqlite"); _sqlite = true; } catch {}',
  '  if (_sqlite) _stop("node:sqlite can still be loaded, and Node\'s permission model does not cover the files it opens");',
  '  const _deny = (what) => function denied() {',
  '    const e = new Error("Access to this API has been restricted: " + what + " is switched off under --os-sandbox none");',
  '    e.code = "ERR_ACCESS_DENIED";',
  '    throw e;',
  '  };',
  '  const _lock = (obj, name, fn) => {',
  '    Object.defineProperty(obj, name, { value: fn, writable: false, configurable: false, enumerable: true });',
  '  };',
  '  try {',
  '    _lock(process, "kill", _deny("process.kill"));',
  '    _lock(process, "_kill", _deny("process._kill"));',
  '    _lock(process, "_debugProcess", _deny("process._debugProcess"));',
  '    _lock(process, "_debugEnd", _deny("process._debugEnd"));',
  '    _lock(require("node:v8"), "setFlagsFromString", _deny("v8.setFlagsFromString"));',
  '    _lock(require("node:os"), "setPriority", _deny("os.setPriority"));',
  '    const _inspector = require("node:inspector");',
  '    for (const _name of ["open", "waitForDebugger"]) _lock(_inspector, _name, _deny("inspector." + _name));',
  '    for (const _name of ["connect", "connectToMainThread", "post"]) _lock(_inspector.Session.prototype, _name, _deny("an inspector session"));',
  '    const _net = require("node:net");',
  '    const _listen2 = _net.Server.prototype._listen2;',
  '    const _denySocketPath = _deny("a listen on a Unix-socket path");',
  '    _lock(_net.Server.prototype, "_listen2", function _listen2Guard(address, port, addressType, ...rest) {',
  '      if (typeof address === "string" && port === -1 && addressType === -1) _denySocketPath();',
  '      return _listen2.call(this, address, port, addressType, ...rest);',
  '    });',
  '    _lock(_net, "_createServerHandle", _deny("net._createServerHandle"));',
  '    require("node:module").syncBuiltinESMExports();',
  '  } catch (err) {',
  '    _stop("the lockdown could not be put in place (" + ((err && err.message) || err) + ")");',
  '  }',
  '})();',
].join("\n");

const NO_SANDBOX_SUPERVISOR = [
  '"use strict";',
  '// A SIGUSR1 would open the Node debugger in this process: ignore it.',
  'if (process.platform !== "win32") process.on("SIGUSR1", () => {});',
  'const { Worker } = require("node:worker_threads");',
  'const fs = require("node:fs");',
  'const MAX_RSS_BYTES = __MAX_RSS_BYTES__;',
  'const capError = (message) => JSON.stringify({ type: "error", code: "MEMORY_CAP_EXCEEDED", message }) + "\\n";',
  'const capMb = Math.floor(MAX_RSS_BYTES / 1048576);',
  'let exitCode = null;',
  'let watchdog = null;',
  'const worker = new Worker(__WORKER_SOURCE__, {',
  '  eval: true,',
  '  execArgv: __WORKER_FLAGS__,',
  '  stdin: true,',
  '  resourceLimits: { maxOldGenerationSizeMb: capMb },',
  '});',
  '// The worker cannot run caller code before it is handed stdin, so the base',
  '// is measured first: what the two threads use before any caller code.',
  'worker.once("online", () => {',
  '  const base = process.memoryUsage().rss;',
  '  watchdog = setInterval(() => {',
  '    if (process.memoryUsage().rss - base > MAX_RSS_BYTES) {',
  '      try { fs.writeSync(1, capError("MEMORY_CAP_EXCEEDED: sandbox RSS exceeded " + capMb + " MB cap")); } catch {}',
  '      process.kill(process.pid, "SIGKILL");',
  '    }',
  '  }, 20);',
  '  process.stdin.pipe(worker.stdin);',
  '});',
  'worker.on("error", (err) => {',
  '  if (err && err.code === "ERR_WORKER_OUT_OF_MEMORY") {',
  '    process.stdout.write(capError("MEMORY_CAP_EXCEEDED: sandbox heap exceeded " + capMb + " MB cap"));',
  '    exitCode = 2;',
  '  } else {',
  '    process.stderr.write(String((err && err.stack) || err) + "\\n");',
  '    exitCode = 1;',
  '  }',
  '});',
  'worker.on("exit", (code) => {',
  '  if (watchdog) clearInterval(watchdog);',
  '  try { process.stdin.unpipe(worker.stdin); process.stdin.pause(); process.stdin.unref(); } catch {}',
  '  // No process.exit(): let stdout drain, then end with the worker\'s code.',
  '  process.exitCode = exitCode === null ? code : exitCode;',
  '});',
].join("\n");

export function noSandboxLaunch({ memoryMb, workerSource, allowedFlags = process.allowedNodeEnvironmentFlags }) {
  const flag = pickPermissionFlag(allowedFlags);
  if (!flag) {
    throw new BridgeError(
      "NO_PERMISSION_MODEL",
      `this Node (${process.version}) has no permission model (--permission with --allow-worker), so --os-sandbox none would run the code with no limits at all; use Node 22 or later, or srt`
    );
  }
  // node:sqlite opens files past the permission model: switched off by flag
  // where this Node knows it, and checked again inside the worker either way.
  const workerFlags = [flag];
  if (allowedFlags.has("--experimental-sqlite")) workerFlags.push("--no-experimental-sqlite");
  const supervisor = NO_SANDBOX_SUPERVISOR.replace("__MAX_RSS_BYTES__", String(Math.floor(memoryMb) * 1024 * 1024))
    .replace("__WORKER_FLAGS__", () => JSON.stringify(workerFlags))
    .replace("__WORKER_SOURCE__", () => JSON.stringify(NO_SANDBOX_LOCKDOWN + "\n" + workerSource));
  return {
    cmd: process.execPath,
    // --no-warnings: Node warns on every start that --allow-worker needs care;
    // the comment above says how it is used here.
    args: [`--max-old-space-size=${Math.floor(memoryMb)}`, flag, "--allow-worker", "--no-warnings", "-e", supervisor],
    work: null,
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
    '// Isolation check, before any caller code: refuse to run when the sandbox',
    '// can list the real home folder or the project root. Names are counted only.',
    'for (const _t of __ISOLATION_TARGETS__) {',
    '  let _seen = 0;',
    '  try {',
    '    for (const _name of _fs.readdirSync(_t.path)) {',
    '      if (!_t.expected.includes(_t.fold ? _name.toLowerCase() : _name)) _seen += 1;',
    '    }',
    '  } catch {}',
    '  for (const _d of _t.dirs) {',
    '    try { if (_fs.readdirSync(_d).length > 0) _seen += 1; } catch {}',
    '  }',
    '  for (const _f of _t.files) {',
    '    try { _fs.closeSync(_fs.openSync(_f, "r")); _seen += 1; } catch {}',
    '  }',
    '  if (_seen > 0) {',
    '    try { _fs.writeSync(1, JSON.stringify({ type: "error", code: _t.code, message: _t.message.replace("{n}", String(_seen)) }) + "\\n"); } catch {}',
    '    process.exit(2);',
    '  }',
    '}',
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
    '// Under srt on Linux the sandbox has a process list of its own (/proc, process 1 is bwrap), and',
    '// srt sets no memory limit, so a child process could use any amount. Every process that was not',
    '// there when the worker started was started by the caller code: the watchdog adds their anonymous',
    '// memory (RssAnon) to the worker\'s own. Elsewhere (macOS, Windows, a /proc that is not the',
    '// sandbox\'s own) the list stays null and children are not counted.',
    'let _basePids = null;',
    'try {',
    '  if (process.platform === "linux" && _fs.readFileSync("/proc/1/comm", "utf8").trim() === "bwrap") {',
    '    _basePids = _fs.readdirSync("/proc").filter((n) => /^[0-9]+$/.test(n));',
    '  }',
    '} catch { _basePids = null; }',
    '',
    '// Watchdog on its own thread: the timer below cannot fire while user code',
    '// runs a synchronous loop, so typed arrays and ArrayBuffers got past the cap.',
    'try {',
    '  const { Worker: _Worker } = require("node:worker_threads");',
    '  const _wd = new _Worker(',
    '    "const { workerData: d } = require(\\"node:worker_threads\\");" +',
    '    "const fs = require(\\"node:fs\\");" +',
    '    "let tick = 0, kids = 0;" +',
    '    "const childBytes = () => {" +',
    '    "  let kb = 0;" +',
    '    "  try {" +',
    '    "    for (const n of fs.readdirSync(\\"/proc\\")) {" +',
    '    "      if (!/^[0-9]+$/.test(n) || d.basePids.includes(n)) continue;" +',
    '    "      try { const m = /RssAnon:\\\\s+([0-9]+) kB/.exec(fs.readFileSync(\\"/proc/\\" + n + \\"/status\\", \\"utf8\\")); if (m) kb += Number(m[1]); } catch {}" +',
    '    "    }" +',
    '    "  } catch {}" +',
    '    "  return kb * 1024;" +',
    '    "};" +',
    '    "setInterval(() => {" +',
    '    "  if (d.basePids && tick++ % 5 === 0) kids = childBytes();" +',
    '    "  if (process.memoryUsage().rss - d.base + kids > d.max) {" +',
    '    "    const where = kids > 0 ? \\" (\\" + Math.round(kids / 1048576) + \\" MB of it in child processes the code started)\\" : \\"\\";" +',
    '    "    try { fs.writeSync(1, JSON.stringify({ type: \\"error\\", code: \\"MEMORY_CAP_EXCEEDED\\", message: \\"MEMORY_CAP_EXCEEDED: sandbox RSS exceeded \\" + Math.floor(d.max / 1048576) + \\" MB cap\\" + where }) + \\"\\\\n\\"); } catch {}" +',
    '    "    process.kill(process.pid, \\"SIGKILL\\");" +',
    '    "  }" +',
    '    "}, 20);",',
    '    { eval: true, workerData: { base: _baseRss, max: MAX_RSS_BYTES, basePids: _basePids } }',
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
    'let _useFileIpc = false;',
    '// Under Node\'s permission model (--os-sandbox none) a file check is denied: no file IPC there.',
    'try { _useFileIpc = Boolean(_inputFile && _fs.existsSync(_inputFile)); } catch {}',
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
    '    process.stdout.write(JSON.stringify({ type: "done", result }) + "\\n", () => process.exit(0));',
    '    return;',
    '  } catch (err) {',
    '    const msg = err && err.message ? err.message : String(err);',
    '    const codeTag = msg.includes("MEMORY_CAP_EXCEEDED") ? "MEMORY_CAP_EXCEEDED" : "SANDBOX_SCRIPT_ERROR";',
    '    process.stdout.write(JSON.stringify({ type: "error", code: codeTag, message: msg }) + "\\n", () => process.exit(1));',
    '  }',
    '}',
    '',
    'if (_useFileIpc) {',
    '  const payload = JSON.parse(_fs.readFileSync(_inputFile, "utf8"));',
    '  execute(payload.code, payload.inputData);',
    '}',
  ].join("\n");
  const workerSource = workerBootstrap.replace("__MAX_RSS_BYTES__", String(memBytes));

  // Under srt the launcher fills in the isolation targets. With --os-sandbox none
  // (the one explicit, warned opt-out) there is no OS isolation to check: the
  // worker source runs in a thread under Node's permission model instead.
  const launch = srtPath
    ? srtLaunch(srtPath, root, memoryMb, workerSource, { code, inputData })
    : noSandboxLaunch({ memoryMb, workerSource: workerSource.replace("__ISOLATION_TARGETS__", "[]") });
  // Node lets a worker thread read its working folder even under the
  // permission model (seen on Node 22 and 24). Without srt the worker
  // therefore gets a fresh, empty folder of its own, never the caller's.
  const scratch = srtPath ? null : fs.mkdtempSync(path.join(os.tmpdir(), "codemode-none-"));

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
      cwd: launch.work || scratch || undefined,
      detached: process.platform !== "win32",
      env: srtPath ? buildSrtHostEnv() : buildKeylessEnv(),
    });

    let buf = "";
    let stderrBuf = "";
    let settled = false;

    const cleanup = () => {
      for (const dir of [launch.work, scratch]) {
        if (!dir) continue;
        try {
          fs.rmSync(dir, { recursive: true, force: true });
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
      finish(new BridgeError("SANDBOX_TIMEOUT", `sandbox exceeded time cap of ${timeoutMs}ms (${timeoutKillNote({ srt: Boolean(srtPath) })})`));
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
  // Read and check servers/.servers.json and --config before anything is
  // written, with or without --include-live: a bad file stops generate too.
  const { servers } = loadServerConfigs(root, configPath);
  const serversDir = path.join(root, "servers");
  // servers/ is made when the first tool file is written, not before: a run
  // that writes nothing leaves nothing behind. Something else in its place
  // (a file, a link that leads nowhere) is refused up front.
  let serversStat = null;
  try {
    serversStat = fs.lstatSync(serversDir);
  } catch (err) {
    if (!(err && err.code === "ENOENT")) {
      throw new BridgeError("INVALID_SERVERS_DIR", `cannot use ${toPosix(serversDir)} (${(err && err.code) || "error"})`);
    }
  }
  if (serversStat) {
    let isDir = false;
    try {
      isDir = fs.statSync(serversDir).isDirectory();
    } catch {
      isDir = false;
    }
    if (!isDir) {
      throw new BridgeError("INVALID_SERVERS_DIR", `${toPosix(serversDir)} is there but it is not a folder; move it aside, then run generate again`);
    }
  }
  const written = [];

  const agyMcpDir = path.join(os.homedir(), ".gemini", "antigravity", "mcp");
  if (fs.existsSync(agyMcpDir) && fs.statSync(agyMcpDir).isDirectory()) {
    for (const ent of fs.readdirSync(agyMcpDir, { withFileTypes: true })) {
      if (!ent.isDirectory()) continue;
      const sDir = path.join(agyMcpDir, ent.name);
      const jsonFiles = fs.readdirSync(sDir).filter((f) => f.endsWith(".json")).sort();
      if (jsonFiles.length === 0) continue;
      for (const jf of jsonFiles) {
        // A tool file here is a cache another program wrote, not a config:
        // one broken file is skipped, with a warning that names it, and the
        // rest are still written. Its content is not printed.
        const parsed = readJsonSafe(path.join(sDir, jf));
        if (parsed === null) {
          process.stderr.write(`WARNING: skipped ~/.gemini/antigravity/mcp/${`${ent.name}/${jf}`.replace(/[^\x20-\x7e]/g, "?")}: not valid JSON\n`);
          continue;
        }
        if (!parsed.name) continue;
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
    for (const serverName of includeLive) {
      if (!isSafeName(serverName)) {
        throw new BridgeError("UNSAFE_NAME", `refusing unsafe server name '${serverName}'`);
      }
      const cfg = findServer(servers, serverName);
      if (!cfg) {
        throw new BridgeError("UNKNOWN_SERVER", `cannot generate from unknown server '${serverName}'`);
      }
      let res;
      const transport = transportOf(cfg);
      if (transport === "http") {
        res = await httpMcpRequest(cfg, "tools/list", {}, timeoutMs);
      } else if (transport === "stdio") {
        res = await stdioMcpRequest(cfg, "tools/list", {}, timeoutMs);
      } else {
        // A mock server (or an entry with no transport) has no tool list to ask for.
        throw new BridgeError(
          "INVALID_SERVER",
          `cannot generate from server '${serverName}': --include-live asks a server for its tool list over an address or a command, and this entry has neither`
        );
      }
      const tools = (res && res.tools) || [];
      if (tools.length === 0) {
        process.stderr.write(`WARNING: server '${serverName}' listed no tools\n`);
      }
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

// Flags that take a value, and flags that are switches. A value flag with no
// value used to become `true` ("--args" alone ran the call with no arguments)
// and a flag the bridge does not know was dropped without a word ("--wher
// id=7" printed every row): both are usage errors now.
export const VALUE_FLAGS = Object.freeze([
  "root", "detail", "args", "timeout-ms", "memory-mb", "limit", "where", "index", "filter",
  "private-fields", "config", "os-sandbox", "code", "file", "include-live",
]);
export const SWITCH_FLAGS = Object.freeze(["json", "full", "help", "no-verify-pin"]);

export function parseArgs(argv) {
  const positional = [];
  const flags = {};
  const known = [...VALUE_FLAGS, ...SWITCH_FLAGS];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith("--")) {
      const key = a.slice(2);
      if (SWITCH_FLAGS.includes(key)) {
        flags[key] = true;
        continue;
      }
      if (!VALUE_FLAGS.includes(key)) {
        const hint = nearestKey(key, known);
        throw new BridgeError("USAGE", `unknown flag ${quoteKey(a).slice(1, -1)}${hint ? ` (did you mean --${hint}?)` : ""}; run with --help for the list`);
      }
      const next = argv[i + 1];
      // The next word is the value unless it is itself one of the bridge's flags.
      if (next === undefined || (next.startsWith("--") && known.includes(next.slice(2)))) {
        throw new BridgeError("USAGE", `${a} needs a value`);
      }
      flags[key] = next;
      i += 1;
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
    "Pins: call, and each callMCP in exec code, exit 2 when servers/.pins.json is missing or the tool they call has changed.",
    "list and search exit 2 when a pin file exists and a tool file is changed, unpinned or missing; before pin they print the files as they are.",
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
    refuseChangedCatalogue(root);
    const files = listToolFiles(root);
    if (files.length === 0) {
      throw new BridgeError("NO_TOOLS", `no .ts tool files found under ${toPosix(path.join(root, "servers"))}`);
    }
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
    refuseChangedCatalogue(root);
    const files = listToolFiles(root);
    if (files.length === 0) {
      throw new BridgeError("NO_TOOLS", `no .ts tool files found under ${toPosix(path.join(root, "servers"))}`);
    }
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
    if (written.length === 0) {
      // A run that wrote nothing has not built a catalogue: exit 2, not "generated 0".
      throw new BridgeError(
        "NOTHING_GENERATED",
        "generate wrote no tool file. It reads tools from two places: a server you name with --include-live <server> " +
          "(defined in servers/.servers.json, --config, ~/.claude.json or the Antigravity config) and the Antigravity tool cache under ~/.gemini/antigravity/mcp. " +
          (includeLive.length > 0 ? "The servers you named listed no tools, and no cache was found" : "No server was named and no cache was found")
      );
    }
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
      // MCP tool arguments are one JSON object. A list, a string, a number or null is not sent to the server.
      if (toolArgs === null || typeof toolArgs !== "object" || Array.isArray(toolArgs)) {
        throw new BridgeError("INVALID_ARGS", `--args must be a JSON object such as '{"id":"A-1"}', not a list, a string, a number or null`);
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
        process.stderr.write(`WARNING: call --filter ran with --os-sandbox none: ${NO_ISOLATION_LIMITS}\n`);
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
    if (flags.code && flags.file) {
      throw new BridgeError("USAGE", "exec takes --code <js> or --file <path>, not both");
    }
    if (flags.code) {
      code = String(flags.code);
    } else if (flags.file) {
      const fp = path.resolve(String(flags.file));
      if (!fs.existsSync(fp)) {
        throw new BridgeError("MISSING_FILE", `script file not found: ${toPosix(fp)}`);
      }
      if (!fs.statSync(fp).isFile()) {
        throw new BridgeError("INVALID_FILE", `--file must name a script file, and this is not a file: ${toPosix(fp)}`);
      }
      let bytes;
      try {
        bytes = fs.readFileSync(fp);
      } catch (err) {
        throw new BridgeError("INVALID_FILE", `script file cannot be read (${(err && err.code) || "read error"}): ${toPosix(fp)}`);
      }
      try {
        // Strict: a file in another encoding is refused, not run with replacement characters (test 119).
        code = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
      } catch {
        throw new BridgeError("INVALID_FILE", `script file is not UTF-8 text, so it was not run: ${toPosix(fp)}`);
      }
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
      process.stderr.write(`WARNING: exec ran with --os-sandbox none: ${NO_ISOLATION_LIMITS}\n`);
    }
    const scrubbed = tokeniser.scrubValue(result);
    const outStr = JSON.stringify(scrubbed, null, 2);
    if (outStr === undefined) {
      // undefined, a function and a symbol have no JSON form. Most often the code forgot its return.
      throw new BridgeError(
        "NO_RESULT",
        "the code returned no JSON value (undefined, a function or a symbol), so nothing was printed; exec code is a function body that must return its result"
      );
    }
    tokeniser.verifyClean(outStr);
    console.log(outStr);
    return 0;
  }

  throw new BridgeError("USAGE", `unknown command '${cmd}'.\n${usageText()}`);
}

const ERROR_LINE_MAX = 4000;

const isMain =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(__filename);

if (isMain) {
  // Node opens its debugger on 127.0.0.1:9229 when it gets SIGUSR1, and code
  // run with --os-sandbox none can reach that port. A listener of our own
  // takes the signal instead, in this process and in the one started below.
  if (process.platform !== "win32") process.on("SIGUSR1", () => {});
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

  // stdout on a pipe is non-blocking: process.exit() right after a large
  // write drops whatever the pipe has not taken yet (64 KB). Wait for stdout
  // to drain before exiting, and fail (not exit 0) if it cannot be written.
  let stdoutError = null;
  process.stdout.on("error", (err) => {
    stdoutError = stdoutError || err;
  });
  const exitAfterStdout = (code) => {
    const finish = (err) => {
      const e = err || stdoutError;
      if (e) {
        process.stderr.write(`OUTPUT_ERROR: stdout could not be fully written (${e.code || e.message})\n`);
        process.exit(code === 0 ? 2 : code);
      }
      process.exit(code);
    };
    if (stdoutError || process.stdout.destroyed) return finish(stdoutError);
    process.stdout.write("", finish);
  };

  runCli(process.argv.slice(2))
    .then((code) => {
      exitAfterStdout(code);
    })
    .catch((err) => {
      // A message that already starts with its own code (the memory-cap lines written inside the worker do)
      // is printed as it is, so the line never reads "CODE: CODE: ...".
      let msg =
        err instanceof BridgeError
          ? String(err.message).startsWith(`${err.code}: `)
            ? String(err.message)
            : `${err.code}: ${err.message}`
          : `INTERNAL_ERROR: ${err && err.message ? err.message : String(err)}`;
      if (err instanceof BridgeError && /^MCP_(TOOL|HTTP)_ERROR$/.test(err.code)) {
        // Server-controlled text: tokenise private data and cap the length before it reaches the model.
        msg = `${err.code}: ` + String(createPrivacyTokeniser().scrubValue(String(err.message))).slice(0, 300);
      }
      // One line, and not an endless one: text from sandboxed code or a server can be any length.
      msg = msg.replace(/\r?\n/g, " ");
      if (msg.length > ERROR_LINE_MAX) {
        msg = `${msg.slice(0, ERROR_LINE_MAX)}... (${msg.length - ERROR_LINE_MAX} more characters cut)`;
      }
      process.stderr.write(msg + "\n");
      process.exit(2);
    });
}
