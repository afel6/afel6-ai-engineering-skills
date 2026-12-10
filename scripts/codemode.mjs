#!/usr/bin/env node
/**
 * MCP Code Mode bridge CLI — zero-dependency Node implementation.
 *
 * Implements the execution and filtering half of the mcp-code-mode skill:
 *   - list:   print tool names only (<server>/<tool>)
 *   - search: progressive disclosure (name -> description -> full schema)
 *   - pin:    SHA-256 pin every ./servers/<server>/<tool>.ts file
 *   - verify: recompute SHA-256 pins; fail closed (exit 2) on hash drift
 *   - call:   invoke an MCP tool with pin + auth-parity checks, filter in a
 *             keyless memory/time-capped sandbox, tokenise private fields,
 *             and return count + top 5 preview (or --full / --filter)
 *   - exec:   run code inside the keyless capped sandbox with callMCP() and
 *             pollUntil() deadline support
 *   - generate: build ./servers/<server>/<tool>.ts from configured MCP servers
 *
 * Zero external dependencies. Windows-safe: never computes paths relative to
 * process.cwd(); resolves against --root (default: repo root of this script)
 * and always reports paths with forward slashes. Fails closed with one clean
 * line on stderr and exit code 2.
 */

import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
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
]);

const EMAIL_RE = /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g;
const PHONE_RE = /(?<!\w)(?:\+?\d{1,3}[-.\s]?)?(?:\(\d{2,4}\)|\d{2,4})[-.\s]\d{3,4}[-.\s]\d{3,4}(?!\w)/g;
const SSN_RE = /\b\d{3}-\d{2}-\d{4}\b/g;
const BEARER_RE = /\b(?:Bearer\s+[A-Za-z0-9._\-]{12,}|(?:sk|pk|ghp|gho|glpat|AIza)[A-Za-z0-9_\-]{12,})\b/g;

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
// SHA-256 schema pinning and verification
// ---------------------------------------------------------------------------

export function hashFileCanonical(filePath) {
  const raw = fs.readFileSync(filePath, "utf8").replace(/\r\n/g, "\n");
  return crypto.createHash("sha256").update(raw, "utf8").digest("hex");
}

export function pinPath(root) {
  return path.join(root, "servers", ".pins.json");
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
    throw new BridgeError("MISSING_PINS", `pin file not found: ${relPosix(root, pFile)} (run 'pin' first)`);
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
  const entries = targetRel
    ? [[targetRel, manifest.files[targetRel]]]
    : Object.entries(manifest.files);

  if (targetRel && !(targetRel in manifest.files)) {
    drifts.push({
      file: targetRel,
      reason: "UNPINNED",
      expected: null,
      actual: fs.existsSync(path.join(root, targetRel)) ? hashFileCanonical(path.join(root, targetRel)) : null,
    });
  } else {
    for (const [rel, expected] of entries) {
      const full = path.join(root, rel);
      if (!fs.existsSync(full)) {
        drifts.push({ file: rel, reason: "MISSING", expected, actual: null });
        continue;
      }
      const actual = hashFileCanonical(full);
      if (actual !== expected) {
        drifts.push({ file: rel, reason: "HASH_DRIFT", expected, actual });
      }
    }
  }
  return {
    ok: drifts.length === 0,
    checked: entries.length,
    drifts,
  };
}

// ---------------------------------------------------------------------------
// Privacy tokeniser
// ---------------------------------------------------------------------------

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
    out = out.replace(EMAIL_RE, (m) => tokenFor("EMAIL", m));
    out = out.replace(SSN_RE, (m) => tokenFor("SSN", m));
    out = out.replace(PHONE_RE, (m) => tokenFor("PHONE", m));
    out = out.replace(BEARER_RE, (m) => tokenFor("SECRET", m));
    return out;
  }

  function scrubValue(val, keyName = null) {
    if (val === null || val === undefined) return val;
    if (typeof val === "string") {
      if (keyName && privateFieldSet.has(keyName.toLowerCase())) {
        const kind = keyName.toLowerCase().includes("email")
          ? "EMAIL"
          : keyName.toLowerCase().includes("phone") || keyName.toLowerCase().includes("mobile")
            ? "PHONE"
            : keyName.toLowerCase().includes("ssn")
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
          "private value detected in outbound output after tokenisation; refusing to emit"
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
// Authorisation parity check
// ---------------------------------------------------------------------------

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

  // 1. User's Claude Code & Antigravity MCP configs (lowest precedence)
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

  // 2. Repo-local servers/.servers.json
  const localCfg = readJsonSafe(path.join(root, "servers", ".servers.json"));
  if (localCfg) {
    if (localCfg.mcpServers) Object.assign(merged, localCfg.mcpServers);
    if (localCfg.authPolicy) policy = localCfg.authPolicy;
  }

  // 3. Explicit --config file (highest precedence)
  if (explicitConfigPath) {
    const abs = path.resolve(explicitConfigPath);
    if (!fs.existsSync(abs)) {
      throw new BridgeError("MISSING_CONFIG", `config file not found: ${toPosix(abs)}`);
    }
    const exp = readJsonSafe(abs);
    if (!exp) {
      throw new BridgeError("INVALID_CONFIG", `cannot parse config JSON: ${toPosix(abs)}`);
    }
    if (exp.mcpServers) Object.assign(merged, exp.mcpServers);
    if (exp.authPolicy) policy = exp.authPolicy;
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
    // 1. Initialize handshake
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
          clientInfo: { name: "codemode-bridge", version: "0.1.0" },
        },
      }),
    });
    if (!initRes.ok) {
      throw new BridgeError("MCP_HTTP_ERROR", `HTTP ${initRes.status} on initialize from ${url}`);
    }
    await initRes.text();
    const sid = initRes.headers.get("mcp-session-id");
    const callHeaders = sid ? { ...baseHeaders, "mcp-session-id": sid } : baseHeaders;

    // 2. Actual JSON-RPC method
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
  // Fast-path cached @google-cloud/cloud-run-mcp on Windows to avoid npx wrapper overhead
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
      env: { ...process.env, ...(serverCfg.env || {}) },
    });

    let buf = "";
    let stderrBuf = "";
    let settled = false;

    const finish = (err, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      try {
        child.kill();
      } catch {
        // ignore
      }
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
          clientInfo: { name: "codemode-bridge", version: "0.1.0" },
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
  verifyPin = true,
}) {
  // 1. Auth parity check
  const auth = authorizeCall(server, tool, args, policy);
  if (!auth.allowed) {
    throw new BridgeError("AUTH_DENIED", auth.reason);
  }

  // 2. Pin verification (when pins exist)
  if (verifyPin && fs.existsSync(pinPath(root))) {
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
  }

  // 3. Transport dispatch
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
// Normalising MCP results into rows
// ---------------------------------------------------------------------------

export function extractRowsFromMcpResult(result) {
  if (Array.isArray(result)) return result;
  if (result && Array.isArray(result.content)) {
    const texts = result.content
      .filter((c) => c && c.type === "text" && typeof c.text === "string")
      .map((c) => c.text);
    const joined = texts.join("\n").trim();
    if (!joined) return [];
    // Try JSON array or object with array field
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
      // Not JSON — split structured doc sections (e.g. Title: ... blocks) or non-empty lines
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

// ---------------------------------------------------------------------------
// Keyless, memory-capped, time-capped sandbox runner
// ---------------------------------------------------------------------------

function buildKeylessEnv() {
  // Strip ALL API keys, tokens, credentials, cloud vars, and user profile secrets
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

export function runInKeylessSandbox({ code, inputData, timeoutMs, memoryMb, onCallMcp }) {
  validateCaps(timeoutMs, memoryMb);

  const workerBootstrap = `
const readline = require("node:readline");
const vm = require("node:vm");

let nextId = 1;
const pending = new Map();

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  if (!line.trim()) return;
  let msg;
  try { msg = JSON.parse(line); } catch { return; }
  if (msg.type === "mcp_res" && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(msg.error));
    else resolve(msg.result);
  } else if (msg.type === "run") {
    execute(msg.code, msg.inputData);
  }
});

function callMCP(serverTool, args = {}) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    process.stdout.write(JSON.stringify({ type: "mcp_req", id, serverTool, args }) + "\\n");
  });
}

async function pollUntil(fn, opts = {}) {
  const intervalMs = Number(opts.intervalMs ?? 5000);
  const timeoutMs = Number(opts.timeoutMs ?? 300000);
  const label = String(opts.label || "event");
  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) {
    throw new Error("pollUntil requires a positive timeoutMs deadline");
  }
  const start = Date.now();
  let attempts = 0;
  let lastState = null;
  while (true) {
    attempts += 1;
    lastState = await fn(attempts);
    if (lastState && lastState.done === true) {
      return { status: "resolved", waitedFor: label, elapsedMs: Date.now() - start, attempts, result: lastState };
    }
    const elapsed = Date.now() - start;
    if (elapsed >= timeoutMs) {
      return { status: "timeout", waitedFor: label, elapsedMs: elapsed, attempts, lastState };
    }
    const wait = Math.min(intervalMs, Math.max(1, timeoutMs - elapsed));
    await new Promise((r) => setTimeout(r, wait));
  }
}

async function execute(code, inputData) {
  try {
    const asyncFn = new Function(
      "input", "callMCP", "pollUntil", "envKeys",
      "return (async () => {\\n" + code + "\\n})();"
    );
    const result = await asyncFn(inputData, callMCP, pollUntil, Object.keys(process.env));
    process.stdout.write(JSON.stringify({ type: "done", result }) + "\\n");
    process.exit(0);
  } catch (err) {
    process.stdout.write(JSON.stringify({ type: "error", message: err && err.message ? err.message : String(err) }) + "\\n");
    process.exit(1);
  }
}
`;

  return new Promise((resolve, reject) => {
    const child = spawn(
      process.execPath,
      [`--max-old-space-size=${Math.floor(memoryMb)}`, "-e", workerBootstrap],
      {
        stdio: ["pipe", "pipe", "pipe"],
        env: buildKeylessEnv(),
      }
    );

    let buf = "";
    let stderrBuf = "";
    let settled = false;

    const finish = (err, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      try {
        child.kill("SIGKILL");
      } catch {
        // ignore
      }
      if (err) reject(err);
      else resolve(value);
    };

    const timer = setTimeout(() => {
      finish(new BridgeError("SANDBOX_TIMEOUT", `sandbox exceeded time cap of ${timeoutMs}ms`));
    }, timeoutMs);

    child.on("error", (err) => {
      finish(new BridgeError("SANDBOX_ERROR", `failed to launch sandbox: ${err.message}`));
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
                child.stdin.write(JSON.stringify({ type: "mcp_res", id: msg.id, result: res }) + "\n");
              }
            })
            .catch((err) => {
              if (!settled) {
                child.stdin.write(
                  JSON.stringify({
                    type: "mcp_res",
                    id: msg.id,
                    error: err && err.message ? err.message : String(err),
                  }) + "\n"
                );
              }
            });
        } else if (msg.type === "done") {
          finish(null, msg.result);
        } else if (msg.type === "error") {
          finish(new BridgeError("SANDBOX_SCRIPT_ERROR", msg.message));
        }
      }
    });

    child.on("exit", (code) => {
      if (!settled) {
        finish(
          new BridgeError(
            "SANDBOX_EXIT",
            `sandbox exited with code ${code}${stderrBuf ? ": " + stderrBuf.trim().slice(0, 200) : ""}`
          )
        );
      }
    });

    child.stdin.write(JSON.stringify({ type: "run", code, inputData }) + "\n");
  });
}

// ---------------------------------------------------------------------------
// Tool file generator (validates with scripts/mcp-schema-check.py)
// ---------------------------------------------------------------------------

function safeIdentifier(name) {
  let id = name.replace(/[^A-Za-z0-9_$]/g, "_");
  if (/^[0-9]/.test(id)) id = "_" + id;
  return id;
}

export function renderToolTs(toolObj) {
  const toolName = String(toolObj.name || "").trim();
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

export async function generateCatalogue(root, { includeLive = [], configPath = null, timeoutMs = 15000 } = {}) {
  const serversDir = path.join(root, "servers");
  fs.mkdirSync(serversDir, { recursive: true });
  const written = [];

  // 1. Read Antigravity on-disk MCP schemas (~/.gemini/antigravity/mcp/<server>/*.json)
  const agyMcpDir = path.join(os.homedir(), ".gemini", "antigravity", "mcp");
  if (fs.existsSync(agyMcpDir) && fs.statSync(agyMcpDir).isDirectory()) {
    for (const ent of fs.readdirSync(agyMcpDir, { withFileTypes: true })) {
      if (!ent.isDirectory()) continue;
      const sDir = path.join(agyMcpDir, ent.name);
      const jsonFiles = fs.readdirSync(sDir).filter((f) => f.endsWith(".json")).sort();
      if (jsonFiles.length === 0) continue;
      const outDir = path.join(serversDir, ent.name);
      fs.mkdirSync(outDir, { recursive: true });
      for (const jf of jsonFiles) {
        const parsed = readJsonSafe(path.join(sDir, jf));
        if (!parsed || !parsed.name) continue;
        const outPath = path.join(outDir, `${parsed.name}.ts`);
        fs.writeFileSync(outPath, renderToolTs(parsed), "utf8");
        written.push(relPosix(root, outPath));
      }
    }
  }

  // 2. Query any requested live servers (e.g. claude-code-docs)
  if (includeLive.length > 0) {
    const { servers } = loadServerConfigs(root, configPath);
    for (const serverName of includeLive) {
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
      if (tools.length === 0) continue;
      const outDir = path.join(serversDir, serverName);
      fs.mkdirSync(outDir, { recursive: true });
      for (const t of tools) {
        if (!t || !t.name) continue;
        const outPath = path.join(outDir, `${t.name}.ts`);
        fs.writeFileSync(outPath, renderToolTs(t), "utf8");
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
    "  call <server> <tool> [--args <json>] [--timeout-ms <ms>] [--memory-mb <mb>] [--full] [--limit <n>] [--filter <js>] [--private-fields <csv>] [--config <path>] [--root <dir>]",
    "  exec (--code <js> | --file <path>) [--timeout-ms <ms>] [--memory-mb <mb>] [--private-fields <csv>] [--config <path>] [--root <dir>]",
    "  generate [--include-live <s1,s2>] [--config <path>] [--root <dir>]",
  ].join("\n");
}

export async function runCli(argv) {
  const { positional, flags } = parseArgs(argv);
  const cmd = positional[0];
  if (flags.help) {
    console.log(usageText());
    return 0;
  }
  if (!cmd) {
    throw new BridgeError("USAGE", usageText());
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
    else console.log(`pinned ${res.count} tool file(s) -> ${res.manifestPath}`);
    return 0;
  }

  if (cmd === "verify") {
    const res = verifyPins(root);
    if (flags.json) {
      console.log(JSON.stringify(res, null, 2));
      return res.ok ? 0 : 2;
    }
    if (res.ok) {
      console.log(`verified ${res.checked} pinned tool file(s): all hashes match`);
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
      verifyPin: flags["no-verify-pin"] ? false : true,
    });

    const rows = extractRowsFromMcpResult(rawResult);

    // Filter and shape inside the keyless, memory-capped, time-capped sandbox
    const sandboxCode = `
      let rows = Array.isArray(input.rows) ? input.rows : [];
      const totalBeforeFilter = rows.length;
      if (input.filterExpr) {
        const pred = new Function("row", "index", "return Boolean(" + input.filterExpr + ");");
        rows = rows.filter((row, idx) => pred(row, idx));
      }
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
        sandboxEnvKeys: envKeys,
        rows: items
      };
    `;

    const shaped = await runInKeylessSandbox({
      code: sandboxCode,
      inputData: { server, tool, rows, filterExpr, fullMode, limit },
      timeoutMs,
      memoryMb,
      onCallMcp: async () => {
        throw new BridgeError("SANDBOX_DISALLOWED", "callMCP not enabled in single-call filter mode");
      },
    });

    const tokeniser = createPrivacyTokeniser(privateFields);
    const scrubbed = tokeniser.scrubValue(shaped);
    scrubbed.tokensRedacted = tokeniser.tokenCount();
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
      onCallMcp: async (serverTool, args) => {
        const [srv, tl] = String(serverTool).split("/");
        if (!srv || !tl) {
          throw new BridgeError("USAGE", `callMCP expects '<server>/<tool>', got '${serverTool}'`);
        }
        // Untokenise any privacy tokens routed from an earlier tool call before invoking the next tool
        const realArgs = tokeniser.untokeniseValue(args || {});
        const raw = await invokeMcpDirect({
          root,
          server: srv,
          tool: tl,
          args: realArgs,
          timeoutMs,
          servers,
          policy,
          verifyPin: flags["no-verify-pin"] ? false : true,
        });
        // Tokenise before returning into the sandbox/model boundary
        return tokeniser.scrubValue(extractRowsFromMcpResult(raw));
      },
    });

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
  runCli(process.argv.slice(2))
    .then((code) => {
      process.exit(code);
    })
    .catch((err) => {
      const msg =
        err instanceof BridgeError
          ? `${err.code}: ${err.message}`
          : `INTERNAL_ERROR: ${err && err.message ? err.message : String(err)}`;
      process.stderr.write(msg.replace(/\r?\n/g, " ") + "\n");
      process.exit(2);
    });
}
