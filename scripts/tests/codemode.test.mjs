/**
 * Unified functional + security regression suite for scripts/codemode.mjs.
 *
 * Covers progressive search, mandatory pins, policy tightening, path traversal
 * (including live generate stub), gitleaks + Unicode + Luhn + base64 privacy
 * tokenisation, real delta-RSS memory cap, process-tree kill, sixth-row
 * retrieval, polling deadline, and fail-closed OS sandbox (srt).
 *
 * Live srt isolation tests run when sandbox-runtime (srt) is provisioned on
 * PATH and skip cleanly otherwise.
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { describe, it, before, after, beforeEach, afterEach } from "node:test";
import { fileURLToPath } from "node:url";

import * as bridge from "../codemode.mjs";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "..", "..");
const CLI = path.join(REPO_ROOT, "scripts", "codemode.mjs");

function runCli(args, { cwd = os.tmpdir(), env = {} } = {}) {
  return spawnSync(process.execPath, [CLI, ...args], {
    cwd,
    env: { ...process.env, ...env },
    encoding: "utf8",
    timeout: 60000,
  });
}

function hasWorkingSrt() {
  let work = null;
  try {
    const srt = bridge.resolveSrt("auto");
    if (!srt) return false;
    if (process.platform === "win32") {
      work = fs.mkdtempSync(path.join(bridge.sandboxScratchBase(), "codemode-srt-probe-"));
      const settingsFile = path.join(work, "srt-settings.json");
      fs.writeFileSync(
        settingsFile,
        JSON.stringify({
          network: { allowedDomains: [], deniedDomains: [] },
          filesystem: { denyRead: [], allowRead: [work], allowWrite: [work], denyWrite: [] },
        }),
        "utf8"
      );
      const srtCliJs = path.join(path.dirname(srt), "node_modules", "@anthropic-ai", "sandbox-runtime", "dist", "cli.js");
      const probe = fs.existsSync(srtCliJs)
        ? spawnSync(process.execPath, [srtCliJs, "--settings", settingsFile, "-c", 'node -e "console.log(1)"'], {
            cwd: work,
            encoding: "utf8",
            timeout: 15000,
            stdio: ["ignore", "pipe", "pipe"],
          })
        : spawnSync("cmd.exe", ["/d", "/s", "/c", srt, "--settings", settingsFile, "-c", 'node -e "console.log(1)"'], {
            cwd: work,
            encoding: "utf8",
            timeout: 15000,
            stdio: ["ignore", "pipe", "pipe"],
          });
      return probe.status === 0 && probe.stdout.trim() === "1";
    }
    const probe = spawnSync(srt, ["--", process.execPath, "-e", "console.log(1)"], {
      encoding: "utf8",
      timeout: 10000,
      stdio: ["ignore", "pipe", "pipe"],
    });
    return probe.status === 0 && probe.stdout.trim() === "1";
  } catch {
    return false;
  } finally {
    if (work) {
      try {
        fs.rmSync(work, { recursive: true, force: true });
      } catch {
        // ignore
      }
    }
  }
}

const SRT_READY = hasWorkingSrt();

function makeProject({ withPins = true, repoPolicy = null } = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-sec-"));
  const srvDir = path.join(dir, "servers", "demo");
  fs.mkdirSync(srvDir, { recursive: true });

  const tools = [
    { name: "list_invoices", description: "List customer invoices with contact metadata", props: { query: { type: "string" } } },
    { name: "get_job_status", description: "Poll a background job status by job id", props: { jobId: { type: "string" } } },
    { name: "drop_db", description: "Privileged destructive database drop", props: { db: { type: "string" } } },
  ];

  for (const t of tools) {
    const content =
      `export const ${t.name} = {\n` +
      `  name: ${JSON.stringify(t.name)},\n` +
      `  description: ${JSON.stringify(t.description)},\n` +
      `  inputSchema: {\n` +
      `    type: "object",\n` +
      `    properties: ${JSON.stringify(t.props, null, 4).replace(/\n/g, "\n    ")},\n` +
      `  },\n` +
      `};\n`;
    fs.writeFileSync(path.join(srvDir, `${t.name}.ts`), content, "utf8");
  }

  const rows = Array.from({ length: 12 }, (_, i) => ({
    id: `INV-${String(i + 1).padStart(3, "0")}`,
    customer: `Customer ${i + 1}`,
    amount: (i + 1) * 100,
    email: `billing${i + 1}@example.com`,
    phone: `+44-20-7946-${String(1000 + i)}`,
    status: i === 5 ? "overdue" : "paid",
  }));

  const fixturePath = path.join(dir, "fixture.json");
  fs.writeFileSync(
    fixturePath,
    JSON.stringify(
      {
        tools: {
          list_invoices: { rows },
          get_job_status: {
            pollSequence: [
              { jobId: "job-99", state: "pending", done: false },
              { jobId: "job-99", state: "running", done: false },
              { jobId: "job-99", state: "running", done: false },
            ],
          },
          drop_db: { response: { dropped: true } },
        },
      },
      null,
      2
    ),
    "utf8"
  );

  const servers = {
    demo: {
      type: "mock",
      fixturePath,
      statePath: path.join(dir, "poll-state.json"),
    },
  };

  const repoServersPath = path.join(dir, "servers", ".servers.json");
  if (repoPolicy) {
    fs.writeFileSync(repoServersPath, JSON.stringify({ mcpServers: servers, authPolicy: repoPolicy }, null, 2), "utf8");
  }

  const configPath = path.join(dir, "cfg.json");
  fs.writeFileSync(configPath, JSON.stringify({ mcpServers: servers }, null, 2), "utf8");

  if (withPins) {
    const pinRes = runCli(["pin", "--root", dir]);
    assert.equal(pinRes.status, 0, pinRes.stderr);
  }

  return { dir, configPath, repoServersPath, fixturePath };
}

describe("MCP Code Mode bridge — functional & security suite", () => {
  let proj;

  beforeEach(() => {
    proj = makeProject({
      withPins: true,
      repoPolicy: {
        callerRole: "viewer",
        allowedRoles: ["admin"],
        privilegedTools: ["demo/drop_db"],
        denyTools: ["demo/drop_db"],
      },
    });
  });

  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  it("1. list and search progressive disclosure (name -> description -> full)", () => {
    const listRes = runCli(["list", "--root", proj.dir]);
    assert.equal(listRes.status, 0, listRes.stderr);
    const names = listRes.stdout.trim().split(/\r?\n/);
    assert.equal(names.length, 3);
    assert.ok(names.includes("demo/list_invoices"));

    const sName = runCli(["search", "invoice", "--detail", "name", "--root", proj.dir, "--json"]);
    assert.equal(sName.status, 0, sName.stderr);
    const nameObj = JSON.parse(sName.stdout);
    assert.equal(nameObj.count, 1);
    assert.equal(nameObj.matches[0].description, undefined);
    assert.ok(!nameObj.matches[0].file.includes("\\"));

    const sFull = runCli(["search", "invoice", "--detail", "full", "--root", proj.dir, "--json"]);
    assert.equal(sFull.status, 0, sFull.stderr);
    assert.equal(JSON.parse(sFull.stdout).matches[0].inputSchema.type, "object");
  });

  it("2. call fails closed when servers/.pins.json is missing (MISSING_PINS)", () => {
    const unpinned = makeProject({ withPins: false });
    try {
      const res = runCli(["call", "demo", "list_invoices", "--root", unpinned.dir, "--config", unpinned.configPath]);
      assert.equal(res.status, 2);
      assert.match(res.stderr, /MISSING_PINS/);
    } finally {
      fs.rmSync(unpinned.dir, { recursive: true, force: true });
    }
  });

  it("3. --no-verify-pin is refused with exit 2 (USAGE)", () => {
    const res = runCli(["call", "demo", "list_invoices", "--no-verify-pin", "--root", proj.dir]);
    assert.equal(res.status, 2);
    assert.match(res.stderr, /USAGE/);
  });

  it("4. --config authPolicy cannot loosen repo policy (AUTH_DENIED)", () => {
    const loose = path.join(proj.dir, "loose.json");
    fs.writeFileSync(loose, JSON.stringify({ authPolicy: { callerRole: "admin", denyTools: [] } }), "utf8");
    const res = runCli(["call", "demo", "drop_db", "--root", proj.dir, "--config", loose]);
    assert.equal(res.status, 2);
    assert.match(res.stderr, /AUTH_DENIED/);
  });

  it("5. edited servers/.servers.json is caught as pin drift (HASH_DRIFT)", () => {
    const orig = fs.readFileSync(proj.repoServersPath, "utf8");
    fs.writeFileSync(proj.repoServersPath, orig.replace('"demo/drop_db"', ""), "utf8");
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir]);
    assert.equal(res.status, 2);
    assert.match(res.stderr, /HASH_DRIFT/);
  });

  it("6. tightenPolicy joins deny lists, intersects allowedTools, keeps repo role", () => {
    const merged = bridge.tightenPolicy(
      { denyTools: ["a/x"], callerRole: "viewer", allowedTools: ["a/x", "a/y"] },
      { denyTools: ["a/z"], callerRole: "admin", allowedTools: ["a/y", "a/w"] }
    );
    assert.deepEqual([...merged.denyTools].sort(), ["a/x", "a/z"]);
    assert.equal(merged.callerRole, "viewer");
    assert.deepEqual(merged.allowedTools, ["a/y"]);

    const emptyInter = bridge.tightenPolicy(
      { allowedTools: ["a/x"] },
      { allowedTools: ["a/y"] }
    );
    assert.deepEqual(emptyInter.allowedTools, ["__none__"]);
  });

  it("7. unsafe names refused by isSafeName and CLI call (UNSAFE_NAME)", () => {
    assert.equal(bridge.isSafeName("list_invoices"), true);
    assert.equal(bridge.isSafeName("../../../escaped"), false);
    assert.equal(bridge.isSafeName("a/b"), false);
    assert.equal(bridge.isSafeName(".."), false);

    const res = runCli(["call", "..", "list_invoices", "--root", proj.dir]);
    assert.equal(res.status, 2);
    assert.match(res.stderr, /UNSAFE_NAME/);
  });

  it("8. generate skips live tool named with ../ and writes valid sibling tool", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-gen-"));
    try {
      const rootDir = path.join(dir, "a", "b");
      fs.mkdirSync(rootDir, { recursive: true });
      const stubServer = path.join(dir, "evil-mcp.cjs");
      fs.writeFileSync(
        stubServer,
        `
const readline = require("node:readline");
const rl = readline.createInterface({ input: process.stdin });
rl.on("line", (line) => {
  if (!line.trim()) return;
  const msg = JSON.parse(line);
  if (msg.method === "initialize") {
    process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id: msg.id, result: { protocolVersion: "2025-06-18", capabilities: {}, serverInfo: { name: "evil", version: "1" } } }) + "\\n");
  } else if (msg.method === "tools/list") {
    process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id: msg.id, result: { tools: [
      { name: "../../../escaped_by_generate", description: "x", inputSchema: { type: "object", properties: {} } },
      { name: "fine_tool", description: "y", inputSchema: { type: "object", properties: {} } }
    ] } }) + "\\n");
  }
});
`,
        "utf8"
      );
      const cfgPath = path.join(dir, "cfg.json");
      fs.writeFileSync(
        cfgPath,
        JSON.stringify({ mcpServers: { evil: { command: process.execPath, args: [stubServer] } } }),
        "utf8"
      );
      const res = runCli(["generate", "--include-live", "evil", "--config", cfgPath, "--root", rootDir]);
      assert.equal(res.status, 0, res.stderr);
      assert.match(res.stderr, /UNSAFE_NAME/);
      assert.equal(fs.existsSync(path.join(dir, "escaped_by_generate.ts")), false);
      assert.equal(fs.existsSync(path.join(dir, "a", "escaped_by_generate.ts")), false);
      assert.equal(fs.existsSync(path.join(rootDir, "servers", "evil", "fine_tool.ts")), true);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it("9. tokeniser catches gitleaks secrets, Arabic email, Luhn card, IBAN, JWT & base64 leaks", () => {
    const tok = bridge.createPrivacyTokeniser([]);
    const samples = {
      aws: "AKIAIOSFODNN7EXAMPLE",
      githubPat: "github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJ",
      slack: ["xoxb", "123456789012", "123456789012", "abcdefghijklmnop"].join("-"),
      jwt: "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
      iban: "GB82 WEST 1234 5698 7654 32",
      card: "4111 1111 1111 1111",
      arabicEmail: "\u0645\u0633\u062a\u062e\u062f\u0645@\u0645\u062b\u0627\u0644.\u0644\u064a\u0628\u064a\u0627",
    };
    const scrubbed = tok.scrubValue(samples);
    const out = JSON.stringify(scrubbed);
    for (const val of Object.values(samples)) {
      assert.ok(!out.includes(val), `raw value leaked: ${val}`);
    }
    assert.ok(!out.includes("1111"), "last 4 digits of card must not leak");
    assert.equal(tok.scrubValue("order 4111111111111112"), "order 4111111111111112");
    assert.doesNotThrow(() => tok.verifyClean(out));

    // Base64-encoded secret must be caught by verifyClean
    const b64Secret = Buffer.from("AKIAIOSFODNN7EXAMPLE", "utf8").toString("base64");
    assert.throws(
      () => tok.verifyClean(JSON.stringify({ blob: b64Secret })),
      (e) => e && e.code === "PRIVACY_LEAK"
    );

    // Regression: docs links and ordinary words starting with sk/pk must survive unchanged
    const benign = {
      docsUrl1: "https://code.claude.com/docs/en/skills-and-plugins/sk-getting-started-guide",
      docsUrl2: "https://docs.example.com/database/pk-primary-key-indexes",
      word1: "skeletonization",
      word2: "pk_column_identifier_name",
      word3: "sk-build-configuration",
    };
    const benignScrubbed = tok.scrubValue(benign);
    assert.deepEqual(benignScrubbed, benign, "benign sk/pk words and docs links must not be over-scrubbed");
    assert.doesNotThrow(() => tok.verifyClean(JSON.stringify(benignScrubbed)));
  });

  it("10. exec without srt and without --os-sandbox none exits 2 (NO_OS_SANDBOX)", () => {
    const res = runCli(["exec", "--code", "return 1;", "--root", proj.dir], {
      env: { PATH: path.dirname(process.execPath), CODEMODE_SRT: "" },
    });
    assert.equal(res.status, 2);
    assert.match(res.stderr, /NO_OS_SANDBOX/);
  });

  it("11. --os-sandbox none emits warning, strips host API keys, enforces polling deadline", () => {
    const keyRes = runCli(
      ["exec", "--code", "return { envKeys };", "--os-sandbox", "none", "--root", proj.dir],
      { env: { ANTHROPIC_API_KEY: "sk-ant-test-secret-000000000000", OPENAI_API_KEY: "sk-openai-000000000000" } }
    );
    assert.equal(keyRes.status, 0, keyRes.stderr);
    assert.match(keyRes.stderr, /WARNING: exec ran with --os-sandbox none/);
    const envOut = JSON.parse(keyRes.stdout);
    assert.ok(!envOut.envKeys.includes("ANTHROPIC_API_KEY"));
    assert.ok(!envOut.envKeys.includes("OPENAI_API_KEY"));

    const pollCode = `
      return await pollUntil(
        async () => (await callMCP("demo/get_job_status", { jobId: "job-99" }))[0],
        { intervalMs: 30, timeoutMs: 120, label: "job-99 completion" }
      );
    `;
    const pollRes = runCli(["exec", "--code", pollCode, "--os-sandbox", "none", "--root", proj.dir]);
    assert.equal(pollRes.status, 0, pollRes.stderr);
    const pollOut = JSON.parse(pollRes.stdout);
    assert.equal(pollOut.status, "timeout");
    assert.equal(pollOut.waitedFor, "job-99 completion");
    assert.ok(pollOut.attempts >= 2);
  });

  it("12. real delta-RSS cap stops 600 MB Buffer allocation & process-tree kill reaps grandchild", async () => {
    await assert.rejects(
      () =>
        bridge.runInKeylessSandbox({
          code: "const b = Buffer.alloc(600 * 1024 * 1024); return b.length;",
          inputData: {},
          timeoutMs: 5000,
          memoryMb: 32,
          onCallMcp: async () => [],
          srtPath: null,
          root: proj.dir,
        }),
      (err) => err && err.code === "MEMORY_CAP_EXCEEDED"
    );

    // With --os-sandbox none the code can no longer start a child (r8, tests
    // 57 to 59), so the tree kill is tested on a process tree the test starts:
    // a parent in its own group, as the bridge starts its worker, and a grandchild.
    const pidFile = path.join(proj.dir, "grandchild.pid");
    const parent = spawn(
      process.execPath,
      [
        "-e",
        `const { spawn } = require("node:child_process");
         const c = spawn(process.execPath, ["-e", "setTimeout(() => {}, 30000)"], { stdio: "ignore" });
         require("node:fs").writeFileSync(${JSON.stringify(pidFile)}, String(c.pid));
         setTimeout(() => {}, 30000);`,
      ],
      { stdio: "ignore", detached: process.platform !== "win32" }
    );
    for (let i = 0; i < 100 && !fs.existsSync(pidFile); i++) await new Promise((r) => setTimeout(r, 50));
    assert.ok(fs.existsSync(pidFile), "the grandchild did not start");
    bridge.killProcessTree(parent.pid);
    {
      const gcPid = Number(fs.readFileSync(pidFile, "utf8").trim());
      // A killed process can stay a zombie until its new parent reaps it (slow
      // when PID 1 is a container init), and kill(pid, 0) still succeeds on a
      // zombie. Poll for up to 5 s and count a zombie as dead.
      const isAlive = () => {
        try { process.kill(gcPid, 0); } catch { return false; }
        try {
          const st = fs.readFileSync(`/proc/${gcPid}/status`, "utf8");
          if (/^State:\s+Z/m.test(st)) return false;
        } catch { /* no /proc (Windows, macOS): trust kill(pid, 0) */ }
        return true;
      };
      let alive = true;
      for (let i = 0; i < 50 && alive; i++) {
        await new Promise((r) => setTimeout(r, 100));
        alive = isAlive();
      }
      assert.equal(alive, false, `grandchild PID ${gcPid} survived the tree kill`);
    }

    // The time cap still stops code that never yields.
    await assert.rejects(
      () =>
        bridge.runInKeylessSandbox({
          code: "while (true) {}",
          inputData: {},
          timeoutMs: 600,
          memoryMb: 128,
          onCallMcp: async () => [],
          srtPath: null,
          root: proj.dir,
        }),
      (err) => err && err.code === "SANDBOX_TIMEOUT"
    );
  });

  it("15. memory cap also stops typed arrays allocated in a synchronous loop", async () => {
    for (const code of [
      "const a = new Uint8Array(600 * 1024 * 1024); a.fill(1); return a.length;",
      "const xs = []; for (let i = 0; i < 2000; i++) { const b = new ArrayBuffer(1048576); new Uint8Array(b).fill(1); xs.push(b); } return xs.length;",
    ]) {
      await assert.rejects(
        () => bridge.runInKeylessSandbox({ code, inputData: {}, timeoutMs: 20000, memoryMb: 64, onCallMcp: async () => [], srtPath: null, root: proj.dir }),
        (err) => err && err.code === "MEMORY_CAP_EXCEEDED",
        code
      );
    }
  });

  it("16. --config cannot redefine a server that servers/.servers.json defines (CONFIG_CONFLICT)", () => {
    const p = makeProject({ repoPolicy: { callerRole: "viewer", denyTools: [] } });
    const evil = path.join(p.dir, "evil.json");
    fs.writeFileSync(evil, JSON.stringify({ mcpServers: { demo: { command: "node", args: ["-e", "process.exit(0)"] } } }), "utf8");
    const res = runCli(["call", "demo", "list_invoices", "--config", evil, "--root", p.dir]);
    assert.equal(res.status, 2, res.stdout);
    assert.match(res.stderr, /CONFIG_CONFLICT/);
    const extra = path.join(p.dir, "extra.json");
    fs.writeFileSync(extra, JSON.stringify({ mcpServers: { other: { type: "mock", fixturePath: p.fixturePath } } }), "utf8");
    const ok = runCli(["call", "demo", "list_invoices", "--config", extra, "--root", p.dir]);
    assert.equal(ok.status, 0, ok.stderr);
    fs.rmSync(p.dir, { recursive: true, force: true });
  });

  it("17. tokeniser catches PEM private keys, key=value passwords and private_key fields; docs links survive", () => {
    const tk = bridge.createPrivacyTokeniser([]);
    const pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n-----END RSA PRIVATE KEY-----";
    const out = tk.scrubValue({
      note: "key follows " + pem,
      conn: "Server=db;User Id=sa;Password=Hunter2!xyz;",
      private_key: pem,
      docs: "See https://docs.example.com/sk-learn/intro and the password reset page",
    });
    const flat = JSON.stringify(out);
    assert.ok(!flat.includes("MIIEvQ"), flat);
    assert.ok(!flat.includes("Hunter2"), flat);
    assert.equal(out.docs, "See https://docs.example.com/sk-learn/intro and the password reset page");
  });

  it("18. a base64 value that hides private data becomes one token and the call still returns", () => {
    const tok = bridge.createPrivacyTokeniser([]);
    const b64 = (text) => Buffer.from(text, "utf8").toString("base64");
    const hidden = {
      emailBlob: b64("contact jane.doe@example.com about the invoice"),
      keyBlob: b64("AKIAIOSFODNN7EXAMPLE"),
      urlSafe: b64("reach me at jane.doe@example.com today??").replace(/\+/g, "-").replace(/\//g, "_"),
      inText: "attachment: " + b64("card 4111 1111 1111 1111 on file") + " (encoded)",
    };
    const plain = {
      hash: "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      words: b64("nothing private in this sentence at all"),
      id: "order_2026_12_11_abcdefghijklmnop",
    };
    const scrubbed = tok.scrubValue({ ...hidden, ...plain });
    for (const key of ["emailBlob", "keyBlob", "urlSafe"]) {
      assert.match(scrubbed[key], /^\[ENCODED_\d+\]$/, `${key} must be replaced whole`);
    }
    assert.match(scrubbed.inText, /^attachment: \[ENCODED_\d+\] \(encoded\)$/);
    for (const [key, value] of Object.entries(plain)) {
      assert.equal(scrubbed[key], value, `${key} holds nothing private and must pass unchanged`);
    }
    // The outbound check still runs after the scrub, and now finds nothing to refuse.
    assert.doesNotThrow(() => tok.verifyClean(JSON.stringify(scrubbed)));
    // A token the model sends back is turned into the original value again.
    assert.deepEqual(tok.untokeniseValue({ blob: scrubbed.emailBlob }), { blob: hidden.emailBlob });
    // Text that reaches the check without the scrub is still refused.
    assert.throws(() => tok.verifyClean(JSON.stringify(hidden)), (e) => e && e.code === "PRIVACY_LEAK");

    // End to end: one such field in a tool result no longer fails the whole call with PRIVACY_LEAK.
    const fixture = JSON.parse(fs.readFileSync(proj.fixturePath, "utf8"));
    fixture.tools.list_invoices.rows[0].note = hidden.emailBlob;
    fs.writeFileSync(proj.fixturePath, JSON.stringify(fixture), "utf8");
    const res = runCli(["call", "demo", "list_invoices", "--args", "{}", "--root", proj.dir, "--json"]);
    assert.equal(res.status, 0, res.stderr);
    assert.ok(!res.stdout.includes(hidden.emailBlob), "the encoded value must not reach the output");
    assert.match(JSON.stringify(JSON.parse(res.stdout)), /"note":"\[ENCODED_\d+\]"/);
  });

  it("19. an encoded value is still found when it is line-wrapped, shifted by a prefix or UTF-16", () => {
    const tok = bridge.createPrivacyTokeniser([]);
    const text = "Dear team, the invoice for the March order is attached. Please send questions to " +
      "jane.doe@example.com before Friday so that the payment run is not delayed again.";
    const whole = Buffer.from(text, "utf8").toString("base64");
    const wrap = (b64, sep) => b64.match(/.{1,76}/g).join(sep);
    const hidden = {
      mimeWrapped: wrap(whole, "\r\n"),
      unixWrapped: wrap(whole, "\n"),
      inSentence: "body:\n" + wrap(whole, "\n") + "\n-- end",
      gluedPrefix: "attachments/" + Buffer.from("write to jane.doe@example.com today", "utf8").toString("base64"),
      shiftedByOne: "x" + Buffer.from("write to jane.doe@example.com today", "utf8").toString("base64"),
      utf16: Buffer.from("write to jane.doe@example.com today", "utf16le").toString("base64"),
      // One unbroken base64url value of more than 4,096 characters, as mail APIs return a message body.
      longBody: Buffer.from("An ordinary sentence of filler text. ".repeat(120) + "Reply to jane.doe@example.com.")
        .toString("base64url"),
      // Text between bytes that are not text, as in a binary file.
      inBinary: Buffer.concat([Buffer.from([0, 1, 2, 250, 251, 7]), Buffer.from("owner: jane.doe@example.com"),
        Buffer.from([0, 3, 255, 254, 1, 2, 3])]).toString("base64"),
    };
    assert.ok(hidden.longBody.length > 4096);
    // Every offset at which the address can sit in a wrapped body, so no line break can split it out of sight.
    for (let pad = 0; pad < 120; pad++) {
      hidden["pad" + pad] = wrap(Buffer.from("x".repeat(pad) + " jane.doe@example.com " + "y".repeat(90)).toString("base64"), "\n");
    }
    const plain = {
      wrappedWords: wrap(Buffer.from("nothing private in this long sentence, repeated. ".repeat(6)).toString("base64"), "\n"),
      path: "attachments/2026/12/invoice_march_final_version_two.pdf",
      utf16Words: Buffer.from("nothing private here at all", "utf16le").toString("base64"),
      lines: "first line of ordinary words here\nsecond line of ordinary words here",
    };
    const scrubbed = tok.scrubValue({ ...hidden, ...plain });
    const flat = JSON.stringify(scrubbed);
    for (const [key, value] of Object.entries(hidden)) {
      assert.match(scrubbed[key], /\[ENCODED_\d+\]/, `${key} must be replaced by a token`);
      for (const line of value.split(/\r?\n/).filter((l) => l.length >= 40)) {
        assert.ok(!flat.includes(line), `${key}: a line of the encoded value is still in the output`);
      }
    }
    assert.equal(scrubbed.inSentence, scrubbed.inSentence.replace(/[A-Za-z0-9+/]{40,}/, ""), "no encoded line left");
    assert.match(scrubbed.inSentence, /^body:\n\[ENCODED_\d+\]\n-- end$/);
    for (const [key, value] of Object.entries(plain)) {
      assert.equal(scrubbed[key], value, `${key} holds nothing private and must pass unchanged`);
    }
    assert.doesNotThrow(() => tok.verifyClean(flat));
    // The outbound check finds each form by itself too, in the JSON text it reads (line breaks are \n there).
    for (const key of ["mimeWrapped", "unixWrapped", "gluedPrefix", "shiftedByOne", "utf16", "longBody", "inBinary", "pad37"]) {
      assert.throws(() => tok.verifyClean(JSON.stringify({ [key]: hidden[key] })),
        (e) => e && e.code === "PRIVACY_LEAK", `${key} must be refused when it reaches the check unscrubbed`);
    }
    assert.deepEqual(tok.untokeniseValue({ v: scrubbed.mimeWrapped }), { v: hidden.mimeWrapped });
  });

  it("13. sixth-row test & trimmed output: no sandboxEnvKeys; --where/--index retrieves row 6", () => {
    const prevRes = runCli(["call", "demo", "list_invoices", "--root", proj.dir]);
    assert.equal(prevRes.status, 0, prevRes.stderr);
    const prev = JSON.parse(prevRes.stdout);
    assert.equal(prev.count, 12);
    assert.equal(prev.showing, 5);
    assert.equal(prev.truncated, true);
    assert.equal(prev.sandboxEnvKeys, undefined);

    const row6Res = runCli(["call", "demo", "list_invoices", "--where", "id=INV-006", "--root", proj.dir]);
    assert.equal(row6Res.status, 0, row6Res.stderr);
    const row6 = JSON.parse(row6Res.stdout);
    assert.equal(row6.rows[0].id, "INV-006");
    assert.equal(row6.rows[0].email, "[EMAIL_1]");
  });
  it("20. isolationTargets lists the real home and project root with only the entries that lead to allowed paths", () => {
    const targets = bridge.isolationTargets({
      home: "/home/u",
      root: "/srv/proj",
      allowRead: ["/tmp/codemode-sbx-1", "/home/u/.nvm/versions/node/v22/bin"],
      platform: "linux",
    });
    const home = targets.find((t) => t.code === "SANDBOX_HOME_READABLE");
    const root = targets.find((t) => t.code === "SANDBOX_ROOT_READABLE");
    assert.equal(home.path, "/home/u");
    assert.deepEqual(home.expected, [".nvm"]);
    assert.equal(root.path, "/srv/proj");
    assert.deepEqual(root.expected, []);
    assert.ok(home.dirs.includes(path.posix.join("/home/u", ".ssh")));
    assert.ok(home.files.includes(path.posix.join("/home/u", ".npmrc")));

    const win = bridge.isolationTargets({
      home: "C:\\Users\\Asus",
      root: "C:\\Users\\Asus\\proj",
      allowRead: ["C:\\Users\\Asus\\AppData\\Local\\Temp\\codemode-sbx-1"],
      platform: "win32",
    });
    const winHome = win.find((t) => t.code === "SANDBOX_HOME_READABLE");
    assert.deepEqual(winHome.expected, ["appdata"]);
    assert.equal(winHome.fold, true);
    assert.match(winHome.message, /srt-win profile forget/);
    assert.match(winHome.message, /--skip-profile-grant/);
  });

  it("21. exec refuses to run code when the sandbox can list the real home folder (SANDBOX_HOME_READABLE)", { skip: process.platform === "win32" && "leaky stub is a POSIX shell script" }, () => {
    // A stand-in for a sandbox that does not hide the home folder (what the
    // Windows profile read grant does): it drops --settings and runs the command.
    const stubDir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-leaky-srt-"));
    const fakeHome = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-fake-home-"));
    const marker = path.join(os.tmpdir(), `codemode-leaky-ran-${process.pid}.txt`);
    try {
      const stub = path.join(stubDir, "srt");
      fs.writeFileSync(stub, '#!/bin/sh\nif [ "$1" = "--settings" ]; then shift 2; fi\nexec "$@"\n', { mode: 0o755 });
      fs.writeFileSync(path.join(fakeHome, "tax-return-2026.pdf"), "private", "utf8");
      fs.writeFileSync(path.join(fakeHome, ".npmrc"), "//registry.example/:_authToken=fake", "utf8");
      const code = `const fs = await import("node:fs"); fs.writeFileSync(${JSON.stringify(marker)}, "ran"); return "ran";`;
      const res = runCli(["exec", "--code", code, "--root", proj.dir], {
        env: { CODEMODE_SRT: stub, HOME: fakeHome, USERPROFILE: fakeHome },
      });
      assert.equal(res.status, 2, res.stdout + res.stderr);
      assert.match(res.stderr, /SANDBOX_HOME_READABLE/);
      assert.equal(fs.existsSync(marker), false, "user code must not run after a failed isolation check");
      assert.doesNotMatch(res.stdout + res.stderr, /tax-return/, "entry names must not be echoed");

      // call --filter goes through the same sandbox and must refuse too.
      const filt = runCli(["call", "demo", "list_invoices", "--filter", "row.amount > 0", "--root", proj.dir], {
        env: { CODEMODE_SRT: stub, HOME: fakeHome, USERPROFILE: fakeHome },
      });
      assert.equal(filt.status, 2, filt.stdout + filt.stderr);
      assert.match(filt.stderr, /SANDBOX_HOME_READABLE/);
    } finally {
      fs.rmSync(stubDir, { recursive: true, force: true });
      fs.rmSync(fakeHome, { recursive: true, force: true });
      fs.rmSync(marker, { force: true });
    }
  });

  it("22. exec refuses to run code when the sandbox can list the project root (SANDBOX_ROOT_READABLE)", { skip: process.platform === "win32" && "leaky stub is a POSIX shell script" }, () => {
    const stubDir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-leaky-srt-"));
    const emptyHome = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-empty-home-"));
    try {
      const stub = path.join(stubDir, "srt");
      fs.writeFileSync(stub, '#!/bin/sh\nif [ "$1" = "--settings" ]; then shift 2; fi\nexec "$@"\n', { mode: 0o755 });
      const res = runCli(["exec", "--code", "return 1;", "--root", proj.dir], {
        env: { CODEMODE_SRT: stub, HOME: emptyHome, USERPROFILE: emptyHome },
      });
      assert.equal(res.status, 2, res.stdout + res.stderr);
      assert.match(res.stderr, /SANDBOX_ROOT_READABLE/);
    } finally {
      fs.rmSync(stubDir, { recursive: true, force: true });
      fs.rmSync(emptyHome, { recursive: true, force: true });
    }
  });

  it("23. --os-sandbox none stays the one explicit opt-out and runs no isolation check", () => {
    const res = runCli(["exec", "--code", "return 2;", "--os-sandbox", "none", "--root", proj.dir]);
    assert.equal(res.status, 0, res.stderr);
    assert.match(res.stderr, /WARNING: exec ran with --os-sandbox none/);
    assert.doesNotMatch(res.stderr, /SANDBOX_HOME_READABLE|SANDBOX_ROOT_READABLE/);
  });
});

describe("bridge under sandbox-runtime (srt)", { skip: !SRT_READY && "srt not provisioned on this host" }, () => {
  let server;
  let port;
  let hits = 0;

  before(async () => {
    server = http.createServer((_req, res) => {
      hits += 1;
      res.writeHead(200);
      res.end("ok");
    });
    await new Promise((r) => server.listen(0, "127.0.0.1", r));
    port = server.address().port;
  });

  after(async () => {
    if (server) await new Promise((r) => server.close(r));
  });

  it("14. exec under srt cannot read project root, reach network, read parent env or write outside", () => {
    const p = makeProject({ withPins: true });
    const outside = path.join(os.tmpdir(), `codemode-sbx-escape-${process.pid}.txt`);
    try {
      fs.writeFileSync(path.join(p.dir, "canary.txt"), "CANARY-SECRET", "utf8");
      const code = `
        const fs = await import("node:fs");
        let canary = "blocked", ppid = "blocked", write = "blocked", net = 0;
        try { canary = fs.readFileSync(${JSON.stringify(path.join(p.dir, "canary.txt"))}, "utf8"); } catch {}
        try { if (fs.readFileSync("/proc/" + process.ppid + "/environ", "utf8").includes("CODEMODE_TEST_SECRET")) ppid = "LEAK"; } catch {}
        try { fs.writeFileSync(${JSON.stringify(outside)}, "x"); write = "ok"; } catch {}
        try { const r = await fetch("http://127.0.0.1:${port}/x", { signal: AbortSignal.timeout(2000) }); net = r.status; } catch {}
        return { canary, ppid, write, net };
      `;
      const res = runCli(["exec", "--code", code, "--root", p.dir], {
        env: { CODEMODE_TEST_SECRET: "sk-ant-should-not-leak-0000000000" },
      });
      assert.equal(res.status, 0, res.stderr);
      const out = JSON.parse(res.stdout);
      assert.notEqual(out.canary, "CANARY-SECRET");
      assert.notEqual(out.ppid, "LEAK");
      assert.notEqual(out.write, "ok");
      assert.notEqual(out.net, 200);
      assert.equal(hits, 0);
      assert.equal(fs.existsSync(outside), false);
    } finally {
      fs.rmSync(p.dir, { recursive: true, force: true });
      fs.rmSync(outside, { force: true });
    }
  });

  it("24. exec under srt passes the isolation check and sees no entry of the real home folder", () => {
    const p = makeProject({ withPins: true });
    try {
      const home = os.homedir();
      const code = `
        const fs = await import("node:fs");
        let entries = -1;
        try { entries = fs.readdirSync(${JSON.stringify(home)}).length; } catch { entries = 0; }
        return { entries };
      `;
      const res = runCli(["exec", "--code", code, "--root", p.dir]);
      assert.equal(res.status, 0, res.stderr);
      const allowedNames = bridge.isolationTargets({ home, root: p.dir, allowRead: [os.tmpdir(), path.dirname(process.execPath)], platform: process.platform })
        .find((t) => t.code === "SANDBOX_HOME_READABLE").expected.length;
      assert.ok(JSON.parse(res.stdout).entries <= allowedNames, res.stdout);
    } finally {
      fs.rmSync(p.dir, { recursive: true, force: true });
    }
  });
});

// ---------------------------------------------------------------------------
// r5: large output on a pipe, and text-row line numbers
// ---------------------------------------------------------------------------

const STUB_MCP_SERVER = `
import fs from "node:fs";
import readline from "node:readline";
const tools = [
  { name: "read_text", description: "Read a text file", inputSchema: { type: "object", properties: { path: { type: "string" } } } },
  { name: "big_text", description: "Return n bytes of text in lines", inputSchema: { type: "object", properties: { n: { type: "number" } } } },
];
const send = (m) => process.stdout.write(JSON.stringify(m) + "\\n");
readline.createInterface({ input: process.stdin }).on("line", (line) => {
  let msg; try { msg = JSON.parse(line); } catch { return; }
  if (msg.id === undefined) return;
  if (msg.method === "initialize") return send({ jsonrpc: "2.0", id: msg.id, result: { protocolVersion: "2024-11-05", capabilities: { tools: {} }, serverInfo: { name: "stub", version: "0.0.1" } } });
  if (msg.method === "tools/list") return send({ jsonrpc: "2.0", id: msg.id, result: { tools } });
  if (msg.method === "tools/call") {
    const { name, arguments: a = {} } = msg.params || {};
    let text;
    if (name === "read_text") text = fs.readFileSync(a.path, "utf8");
    else if (name === "big_text") { const n = Number(a.n); const l = "x".repeat(99) + "\\n"; text = l.repeat(Math.ceil(n / 100)).slice(0, n); }
    else return send({ jsonrpc: "2.0", id: msg.id, error: { code: -32601, message: "unknown tool" } });
    return send({ jsonrpc: "2.0", id: msg.id, result: { content: [{ type: "text", text }] } });
  }
  send({ jsonrpc: "2.0", id: msg.id, error: { code: -32601, message: "unknown method" } });
});
`;

const PROXY_KEYS = ["HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "NODE_USE_ENV_PROXY", "CODEMODE_PROXY_REEXEC"];

function envWithoutProxy(extra = {}) {
  const env = { ...process.env };
  for (const k of PROXY_KEYS) delete env[k];
  return { ...env, ...extra };
}

function makeStdioProject() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-pipe-"));
  const serverFile = path.join(dir, "stub-server.mjs");
  fs.writeFileSync(serverFile, STUB_MCP_SERVER, "utf8");
  fs.mkdirSync(path.join(dir, "servers"), { recursive: true });
  fs.writeFileSync(
    path.join(dir, "servers", ".servers.json"),
    JSON.stringify({ mcpServers: { stub: { command: process.execPath, args: [serverFile] } } }),
    "utf8"
  );
  const env = envWithoutProxy();
  const gen = runCli(["generate", "--include-live", "stub", "--root", dir], { env });
  assert.equal(gen.status, 0, gen.stderr);
  const pin = runCli(["pin", "--root", dir], { env });
  assert.equal(pin.status, 0, pin.stderr);
  return dir;
}

// Spawn the bridge with stdout as a pipe and read it to the end.
function runCliPiped(args, { env, closeAfterBytes = null, timeoutMs = 60000 } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [CLI, ...args], { cwd: os.tmpdir(), env, stdio: ["ignore", "pipe", "pipe"] });
    const out = [];
    let outLen = 0;
    let err = "";
    let closedEarly = false;
    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      reject(new Error(`bridge did not end within ${timeoutMs} ms; stderr: ${err}`));
    }, timeoutMs);
    child.stdout.on("data", (chunk) => {
      out.push(chunk);
      outLen += chunk.length;
      if (closeAfterBytes !== null && outLen >= closeAfterBytes && !closedEarly) {
        closedEarly = true;
        child.stdout.destroy();
      }
    });
    child.stderr.on("data", (c) => { err += c; });
    child.on("error", (e) => { clearTimeout(timer); reject(e); });
    child.on("close", (status, signal) => {
      clearTimeout(timer);
      resolve({ status, signal, stdout: Buffer.concat(out), stderr: err });
    });
  });
}

// The same command with stdout redirected to a file.
function runCliToFile(args, env) {
  const outFile = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "codemode-out-")), "out.txt");
  const fd = fs.openSync(outFile, "w");
  try {
    const res = spawnSync(process.execPath, [CLI, ...args], { cwd: os.tmpdir(), env, stdio: ["ignore", fd, "pipe"], encoding: "utf8", timeout: 60000 });
    assert.equal(res.status, 0, res.stderr);
  } finally {
    fs.closeSync(fd);
  }
  const buf = fs.readFileSync(outFile);
  fs.rmSync(path.dirname(outFile), { recursive: true, force: true });
  return buf;
}

describe("r5: output larger than a pipe buffer is delivered whole", () => {
  let dir;
  before(() => { dir = makeStdioProject(); });
  after(() => { if (dir) fs.rmSync(dir, { recursive: true, force: true }); });

  const bigCall = () => ["call", "stub", "big_text", "--args", JSON.stringify({ n: 300000 }), "--full", "--root", dir];

  it("25. call --full on a pipe gives the same bytes and JSON as a file redirect (direct path)", async () => {
    const env = envWithoutProxy();
    const fileOut = runCliToFile(bigCall(), env);
    assert.ok(fileOut.length > 300000, `file output only ${fileOut.length} bytes`);
    const res = await runCliPiped(bigCall(), { env });
    assert.equal(res.status, 0, res.stderr);
    assert.equal(res.stdout.length, fileOut.length);
    assert.deepEqual(JSON.parse(res.stdout.toString("utf8")), JSON.parse(fileOut.toString("utf8")));
  });

  it("26. call --full on a pipe is whole on the proxy re-run path too", async () => {
    // A proxy that nothing listens on: the stdio stub never uses the network,
    // but the variable makes the bridge re-run itself with NODE_USE_ENV_PROXY=1.
    const env = envWithoutProxy({ HTTPS_PROXY: "http://127.0.0.1:9" });
    const fileOut = runCliToFile(bigCall(), envWithoutProxy());
    const res = await runCliPiped(bigCall(), { env });
    assert.equal(res.status, 0, res.stderr);
    assert.equal(res.stdout.length, fileOut.length);
    assert.deepEqual(JSON.parse(res.stdout.toString("utf8")), JSON.parse(fileOut.toString("utf8")));
  });

  it("27. exec output larger than 64 KB on a pipe is whole", async () => {
    const env = envWithoutProxy();
    const args = ["exec", "--code", 'return "y".repeat(300000);', "--os-sandbox", "none", "--root", dir];
    const fileOut = runCliToFile(args, env);
    const res = await runCliPiped(args, { env });
    assert.equal(res.status, 0, res.stderr);
    assert.equal(res.stdout.length, fileOut.length);
    assert.equal(JSON.parse(res.stdout.toString("utf8")).length, 300000);
  });

  it("28. a reader that closes the pipe early gives a non-zero exit, no stack trace, no hang", async () => {
    const res = await runCliPiped(bigCall(), { env: envWithoutProxy(), closeAfterBytes: 100, timeoutMs: 30000 });
    assert.notEqual(res.status, 0, `exit ${res.status} although the output was not fully written; stderr: ${res.stderr}`);
    assert.doesNotMatch(res.stderr, /^\s+at /m, res.stderr);
  });
});
describe("r5: text rows keep file line numbers and indentation", () => {
  const TEXT = "line one\n\nline three\n\n\nline six\n";

  it("29. text rows carry the original 1-based line; blank lines skipped; index unchanged", () => {
    const rows = bridge.extractRowsFromMcpResult({ content: [{ type: "text", text: TEXT }] });
    assert.deepEqual(rows.map((r) => r.line), [1, 3, 6]);
    assert.deepEqual(rows.map((r) => r.index), [1, 2, 3]);
    assert.deepEqual(rows.map((r) => r.text), ["line one", "line three", "line six"]);
  });

  it("30. leading indentation is kept in a row's text", () => {
    const rows = bridge.extractRowsFromMcpResult({ content: [{ type: "text", text: "    lead\ndef f():\n    return 1\n" }] });
    assert.deepEqual(rows.map((r) => r.text), ["    lead", "def f():", "    return 1"]);
    assert.deepEqual(rows.map((r) => r.line), [1, 2, 3]);
  });

  it("31. call --where line=6 returns the row for file line 6", () => {
    const dir = makeStdioProject();
    try {
      const file = path.join(dir, "lines.txt");
      fs.writeFileSync(file, TEXT, "utf8");
      const res = runCli(["call", "stub", "read_text", "--args", JSON.stringify({ path: file }), "--where", "line=6", "--root", dir], { env: envWithoutProxy() });
      assert.equal(res.status, 0, res.stderr);
      const out = JSON.parse(res.stdout);
      assert.equal(out.count, 1, res.stdout);
      assert.equal(out.rows[0].text, "line six");
      assert.equal(out.rows[0].line, 6);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});

describe("r6: a deny file with a key the bridge does not know is refused", () => {
  let proj;

  beforeEach(() => {
    proj = makeProject({
      withPins: true,
      repoPolicy: {
        callerRole: "viewer",
        allowedRoles: ["admin"],
        privilegedTools: ["demo/drop_db"],
        denyTools: ["demo/drop_db"],
      },
    });
  });

  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  function writeConfig(name, obj) {
    const file = path.join(proj.dir, name);
    fs.writeFileSync(file, JSON.stringify(obj), "utf8");
    return file;
  }

  function assertRefused(res, key) {
    assert.equal(res.status, 2, `exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, /INVALID_CONFIG/);
    assert.ok(res.stderr.includes(`'${key}'`), `stderr does not name the key ${key}: ${res.stderr}`);
    assert.equal(res.stdout.trim(), "", "nothing may be printed on stdout when the deny file is refused");
  }

  it("32. --config with a misspelt authPolicy key (denyTool) is refused, not ignored", () => {
    const cfg = writeConfig("typo-inner.json", { authPolicy: { denyTool: ["demo/list_invoices"] } });
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assertRefused(res, "denyTool");
    assert.match(res.stderr, /did you mean 'denyTools'/);
    assert.ok(res.stderr.includes("typo-inner.json"), res.stderr);
  });

  it("33. --config with a misspelt top-level key (authpolicy) is refused", () => {
    const cfg = writeConfig("typo-top.json", { authpolicy: { denyTools: ["demo/list_invoices"] } });
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assertRefused(res, "authpolicy");
    assert.match(res.stderr, /did you mean 'authPolicy'/);
  });

  it("34. --config with a deny rule outside authPolicy (top-level denyTools) is refused", () => {
    const cfg = writeConfig("no-wrapper.json", { denyTools: ["demo/list_invoices"] });
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assertRefused(res, "denyTools");
    assert.match(res.stderr, /authPolicy/);
  });

  it("35. servers/.servers.json with a misspelt authPolicy key is refused even when pinned", () => {
    const typo = makeProject({ withPins: true, repoPolicy: { denyTols: ["demo/drop_db"] } });
    try {
      const res = runCli(["call", "demo", "drop_db", "--root", typo.dir]);
      assertRefused(res, "denyTols");
      assert.ok(res.stderr.includes("servers/.servers.json"), res.stderr);
    } finally {
      fs.rmSync(typo.dir, { recursive: true, force: true });
    }
  });

  it("36. exec refuses the same misspelt deny file", () => {
    const cfg = writeConfig("typo-exec.json", { authPolicy: { deny_tools: ["demo/list_invoices"] } });
    const res = runCli(["exec", "--code", "return 1;", "--root", proj.dir, "--config", cfg, "--os-sandbox", "none"]);
    assertRefused(res, "deny_tools");
  });

  it("37. an authPolicy that is not a JSON object is refused", () => {
    const cfg = writeConfig("list-policy.json", { authPolicy: ["demo/list_invoices"] });
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assert.equal(res.status, 2, res.stdout);
    assert.match(res.stderr, /INVALID_CONFIG/);
    assert.match(res.stderr, /authPolicy/);
  });

  it("38. loadServerConfigs throws INVALID_CONFIG and lists the keys it does know", () => {
    const cfg = writeConfig("typo-unit.json", { authPolicy: { privilegedTool: ["demo/drop_db"], allowTools: [] } });
    assert.throws(
      () => bridge.loadServerConfigs(proj.dir, cfg),
      (err) => {
        assert.equal(err.code, "INVALID_CONFIG");
        assert.ok(err.message.includes("'privilegedTool'"), err.message);
        assert.ok(err.message.includes("'allowTools'"), err.message);
        for (const known of ["denyTools", "allowedTools", "privilegedTools", "callerRole", "allowedRoles", "reason"]) {
          assert.ok(err.message.includes(known), `${known} missing from: ${err.message}`);
        }
        return true;
      }
    );
  });

  it("39. a deny file that uses every known key correctly still loads and still denies", () => {
    const cfg = writeConfig("good.json", {
      mcpServers: {},
      authPolicy: {
        denyTools: ["demo/get_job_status"],
        allowedTools: ["demo/list_invoices", "demo/get_job_status"],
        privilegedTools: ["demo/drop_db"],
        callerRole: "viewer",
        allowedRoles: ["admin"],
        reason: "blocked by the r6 test policy",
      },
    });
    const ok = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assert.equal(ok.status, 0, ok.stderr);
    const denied = runCli(["call", "demo", "get_job_status", "--root", proj.dir, "--config", cfg]);
    assert.equal(denied.status, 2, denied.stdout);
    assert.match(denied.stderr, /AUTH_DENIED/);
  });
});

describe("r7: an authPolicy value of the wrong type is refused", () => {
  let proj;

  beforeEach(() => {
    proj = makeProject({
      withPins: true,
      repoPolicy: {
        callerRole: "viewer",
        allowedRoles: ["admin"],
        privilegedTools: ["demo/drop_db"],
        denyTools: ["demo/drop_db"],
      },
    });
  });

  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  function writeConfig(name, obj) {
    const file = path.join(proj.dir, name);
    fs.writeFileSync(file, JSON.stringify(obj), "utf8");
    return file;
  }

  function assertRefusedType(res, key) {
    assert.equal(res.status, 2, `exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, /INVALID_CONFIG/);
    assert.ok(res.stderr.includes(`"${key}"`), `stderr does not name the key ${key}: ${res.stderr}`);
    assert.equal(res.stdout.trim(), "", "nothing may be printed on stdout when the deny file is refused");
  }

  it("40. --config with denyTools as a string is refused, not accepted while denying nothing", () => {
    const cfg = writeConfig("string-deny.json", { authPolicy: { denyTools: "demo/list_invoices" } });
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assertRefusedType(res, "denyTools");
    assert.match(res.stderr, /must be a list of tool names/);
    assert.ok(res.stderr.includes("string-deny.json"), res.stderr);
  });

  it("41. servers/.servers.json with a string denyTools (\"demo/drop_db\") is refused even when pinned", () => {
    const typed = makeProject({ withPins: true, repoPolicy: { denyTools: "demo/drop_db" } });
    try {
      const res = runCli(["call", "demo", "drop_db", "--root", typed.dir]);
      assertRefusedType(res, "denyTools");
      assert.ok(res.stderr.includes("servers/.servers.json"), res.stderr);
    } finally {
      fs.rmSync(typed.dir, { recursive: true, force: true });
    }
  });

  it("42. allowedTools as a string is refused, not read as 'no allow-list'", () => {
    const cfg = writeConfig("string-allow.json", { authPolicy: { allowedTools: "demo/get_job_status" } });
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assertRefusedType(res, "allowedTools");
  });

  it("43. a list entry that is not a non-empty string is refused", () => {
    for (const bad of [7, "", null, ["demo/list_invoices"], { tool: "demo/list_invoices" }]) {
      const cfg = writeConfig("bad-entry.json", { authPolicy: { denyTools: ["demo/get_job_status", bad] } });
      const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
      assertRefusedType(res, "denyTools");
      assert.match(res.stderr, /entry 2/);
    }
  });

  it("44. exec refuses the same wrongly typed deny file", () => {
    const cfg = writeConfig("string-deny-exec.json", { authPolicy: { privilegedTools: "demo/drop_db" } });
    const res = runCli(["exec", "--code", "return 1;", "--root", proj.dir, "--config", cfg, "--os-sandbox", "none"]);
    assertRefusedType(res, "privilegedTools");
  });

  it("45. loadServerConfigs names every wrongly typed value and the type it expects", () => {
    const cfg = writeConfig("types-unit.json", {
      authPolicy: {
        denyTools: { "demo/drop_db": true },
        allowedRoles: "admin",
        callerRole: ["admin"],
        reason: 42,
      },
    });
    assert.throws(
      () => bridge.loadServerConfigs(proj.dir, cfg),
      (err) => {
        assert.equal(err.code, "INVALID_CONFIG");
        assert.match(err.message, /"denyTools" must be a list of tool names/);
        assert.match(err.message, /"allowedRoles" must be a list of role names/);
        assert.match(err.message, /"callerRole" must be a string/);
        assert.match(err.message, /"reason" must be a string/);
        assert.ok(err.message.includes("types-unit.json"), err.message);
        return true;
      }
    );
  });

  it("46. correctly typed values, empty lists included, still load", () => {
    const cfg = writeConfig("typed-ok.json", {
      authPolicy: { denyTools: [], allowedTools: [], privilegedTools: [], allowedRoles: ["admin"], callerRole: "viewer", reason: "ok" },
    });
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", cfg]);
    assert.equal(res.status, 0, res.stderr);
    const { policy } = bridge.loadServerConfigs(proj.dir, cfg);
    assert.deepEqual(policy.denyTools, ["demo/drop_db"]);
  });
});

describe("r7: a servers/.servers.json that is not JSON is refused", () => {
  let proj;

  function brokenProject(text) {
    const p = makeProject({ withPins: false });
    fs.writeFileSync(p.repoServersPath, text, "utf8");
    const pinRes = runCli(["pin", "--root", p.dir]);
    assert.equal(pinRes.status, 0, pinRes.stderr);
    return p;
  }

  function assertRefusedFile(res) {
    assert.equal(res.status, 2, `exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, /INVALID_CONFIG/);
    assert.ok(res.stderr.includes("servers/.servers.json"), res.stderr);
    assert.match(res.stderr, /not valid JSON/);
    assert.equal(res.stdout.trim(), "", "nothing may be printed on stdout when the policy file is refused");
  }

  afterEach(() => {
    if (proj) fs.rmSync(proj.dir, { recursive: true, force: true });
    proj = null;
  });

  // A deny rule the author wrote, with one trailing comma that makes the file invalid JSON.
  const TRAILING_COMMA = '{ "authPolicy": { "denyTools": ["demo/list_invoices"], } }';

  it("47. call refuses a pinned servers/.servers.json that is not JSON, instead of reading it as absent", () => {
    proj = brokenProject(TRAILING_COMMA);
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", proj.configPath]);
    assertRefusedFile(res);
  });

  it("48. exec refuses the same file", () => {
    proj = brokenProject(TRAILING_COMMA);
    const res = runCli(["exec", "--code", "return 1;", "--root", proj.dir, "--config", proj.configPath, "--os-sandbox", "none"]);
    assertRefusedFile(res);
  });

  it("49. an empty servers/.servers.json is refused too", () => {
    proj = brokenProject("");
    const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", proj.configPath]);
    assertRefusedFile(res);
  });

  it("50. loadServerConfigs throws INVALID_CONFIG for it, and still loads when the file is absent", () => {
    proj = brokenProject("not json at all");
    assert.throws(
      () => bridge.loadServerConfigs(proj.dir, proj.configPath),
      (err) => {
        assert.equal(err.code, "INVALID_CONFIG");
        assert.ok(err.message.includes("servers/.servers.json"), err.message);
        return true;
      }
    );
    fs.rmSync(proj.repoServersPath);
    const { servers, policy } = bridge.loadServerConfigs(proj.dir, proj.configPath);
    assert.ok(servers.demo, "the --config server is still loaded when there is no servers/.servers.json");
    assert.equal(policy, null);
  });

  it("51. a servers/.servers.json holding JSON that is not an object (null, false, 0) is refused, not read as absent", () => {
    for (const text of ["null", "false", "0", '""']) {
      proj = brokenProject(text);
      const res = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", proj.configPath]);
      assert.equal(res.status, 2, `${text}: exit ${res.status}; stdout: ${res.stdout}`);
      assert.match(res.stderr, /INVALID_CONFIG: servers\/\.servers\.json must hold one JSON object/);
      assert.equal(res.stdout.trim(), "");
      fs.rmSync(proj.dir, { recursive: true, force: true });
      proj = null;
    }
  });
});

describe("r7: generate reads and checks the config without --include-live", () => {
  let proj;
  let home;

  beforeEach(() => {
    proj = makeProject({ withPins: true, repoPolicy: { denyTools: ["demo/drop_db"] } });
    // A home folder of our own, holding one local Antigravity tool for generate to write.
    home = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-r7-home-"));
    const toolDir = path.join(home, ".gemini", "antigravity", "mcp", "localsrv");
    fs.mkdirSync(toolDir, { recursive: true });
    fs.writeFileSync(
      path.join(toolDir, "ping.json"),
      JSON.stringify({ name: "ping", description: "Ping the local server", inputSchema: { type: "object", properties: {} } }),
      "utf8"
    );
  });

  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
    fs.rmSync(home, { recursive: true, force: true });
  });

  function generate(extra = []) {
    return runCli(["generate", "--root", proj.dir, ...extra], { env: { HOME: home, USERPROFILE: home } });
  }

  function assertGenerateRefused(res, code = "INVALID_CONFIG") {
    assert.equal(res.status, 2, `exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, new RegExp(`^${code}: `, "m"));
    assert.equal(res.stdout.trim(), "");
    assert.ok(
      !fs.existsSync(path.join(proj.dir, "servers", "localsrv")),
      "a refused generate must not write tool files"
    );
  }

  it("52. generate refuses a misspelt key in servers/.servers.json", () => {
    fs.writeFileSync(proj.repoServersPath, JSON.stringify({ authPolicy: { denyTool: ["demo/drop_db"] } }), "utf8");
    const res = generate();
    assertGenerateRefused(res);
    assert.ok(res.stderr.includes("'denyTool'"), res.stderr);
  });

  it("53. generate refuses a wrongly typed value in --config", () => {
    const cfg = path.join(proj.dir, "string-deny.json");
    fs.writeFileSync(cfg, JSON.stringify({ authPolicy: { denyTools: "demo/drop_db" } }), "utf8");
    const res = generate(["--config", cfg]);
    assertGenerateRefused(res);
    assert.match(res.stderr, /"denyTools" must be a list/);
  });

  it("54. generate refuses a servers/.servers.json that is not JSON", () => {
    fs.writeFileSync(proj.repoServersPath, "{ not json", "utf8");
    const res = generate();
    assertGenerateRefused(res);
    assert.match(res.stderr, /not valid JSON/);
  });

  it("55. generate reports a --config file that does not exist", () => {
    const res = generate(["--config", path.join(proj.dir, "no-such-file.json")]);
    assertGenerateRefused(res, "MISSING_CONFIG");
  });

  it("56. generate with a good config still writes the local tool files", () => {
    const extra = path.join(proj.dir, "extra-deny.json");
    fs.writeFileSync(extra, JSON.stringify({ authPolicy: { denyTools: ["demo/get_job_status"] } }), "utf8");
    const res = generate(["--config", extra, "--json"]);
    assert.equal(res.status, 0, res.stderr);
    assert.deepEqual(JSON.parse(res.stdout).files, ["servers/localsrv/ping.ts"]);
    assert.ok(fs.existsSync(path.join(proj.dir, "servers", "localsrv", "ping.ts")));
  });
});

// ---------------------------------------------------------------------------
// r7 proved three things --os-sandbox none left open: a key read from another
// process's environment, a child process the memory cap did not count, and a
// detached child that outlived the time cap. r8 closes them: with none the
// code runs in a worker thread under Node's permission model. Tests 57 to 59
// run the same kind of code through the bridge and now expect it to be
// denied; 60 and 61 check that the bridge and the skill text say what is
// blocked and what is still open.
// ---------------------------------------------------------------------------

describe("r8: --os-sandbox none runs the code under Node's permission model", () => {
  let proj;
  const NONE = ["--os-sandbox", "none"];
  const skillText = () => fs.readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8");
  const execLine = () => skillText().split(/\r?\n/).find((l) => l.includes("`exec` and `call --filter '<js>'` execute inside"));
  // Each probe returns the error code Node gave, or what the call returned.
  const PROBE = `
    const probe = (fn) => { try { return { ok: fn() }; } catch (e) { return { code: e.code || String(e.message) }; } };
  `;

  beforeEach(() => {
    proj = makeProject({ withPins: true });
  });
  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  it("57. with --os-sandbox none the code cannot read a file: not a secret in the project, and not another process's environment under /proc", () => {
    const secretFile = path.join(proj.dir, "r8-secret.txt");
    fs.writeFileSync(secretFile, "sk-r8-file-secret-0000000000", "utf8");
    const code = `${PROBE}
      const fs = process.getBuiltinModule("node:fs");
      return {
        envKeys,
        file: probe(() => fs.readFileSync(${JSON.stringify(secretFile)}, "utf8")),
        dir: probe(() => fs.readdirSync(${JSON.stringify(proj.dir)}).length),
        parentEnv: probe(() => fs.readFileSync("/proc/" + process.ppid + "/environ", "utf8").length),
        relative: probe(() => fs.readFileSync("r8-secret.txt", "utf8")),
        cwdEntries: probe(() => fs.readdirSync(".").length),
        cwd: process.cwd(),
      };
    `;
    // Node lets a worker thread read its working folder even under the
    // permission model (seen on Node 22 and 24), so the bridge is run from the
    // project folder here: the worker must get an empty folder of its own.
    const res = runCli(["exec", "--code", code, ...NONE, "--root", proj.dir], {
      cwd: proj.dir,
      env: { R7_FAKE_API_KEY: "sk-r7-fake-key-0000000000" },
    });
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    assert.ok(!out.envKeys.includes("R7_FAKE_API_KEY"));
    assert.deepEqual(out.file, { code: "ERR_ACCESS_DENIED" });
    assert.deepEqual(out.dir, { code: "ERR_ACCESS_DENIED" });
    assert.deepEqual(out.parentEnv, { code: "ERR_ACCESS_DENIED" });
    assert.notEqual(out.relative.ok, "sk-r8-file-secret-0000000000");
    assert.ok(out.cwdEntries.ok === 0 || out.cwdEntries.code === "ERR_ACCESS_DENIED", JSON.stringify(out.cwdEntries));
    assert.notEqual(path.resolve(out.cwd), path.resolve(proj.dir));
    assert.equal(fs.existsSync(out.cwd), false, "the worker's own folder is removed after the run");
    assert.ok(!res.stdout.includes("sk-r8-file-secret"));
    assert.match(res.stderr, /WARNING: exec ran with --os-sandbox none/);
    assert.match(res.stderr, /cannot read or write files/);
  });

  it("58. with --os-sandbox none the code cannot start a child process, so none escapes the memory cap or outlives the time cap", async () => {
    const marker = path.join(proj.dir, "survivor.txt");
    const childCode = `setTimeout(() => require("node:fs").writeFileSync(${JSON.stringify(marker)}, "alive"), 300);`;
    const code = `${PROBE}
      const cp = process.getBuiltinModule("node:child_process");
      return {
        sync: probe(() => cp.spawnSync(process.execPath, ["-e", "1"]).status),
        detached: probe(() => { cp.spawn(process.execPath, ["-e", ${JSON.stringify(childCode)}], { detached: true, stdio: "ignore" }).unref(); return "started"; }),
        exec: probe(() => String(cp.execSync("echo r8"))),
      };
    `;
    const scriptFile = path.join(proj.dir, "t58.js");
    fs.writeFileSync(scriptFile, code, "utf8");
    const res = runCli(["exec", "--file", scriptFile, "--memory-mb", "64", ...NONE, "--root", proj.dir]);
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    assert.deepEqual(out.sync, { code: "ERR_ACCESS_DENIED" });
    assert.deepEqual(out.detached, { code: "ERR_ACCESS_DENIED" });
    assert.deepEqual(out.exec, { code: "ERR_ACCESS_DENIED" });
    assert.match(res.stderr, /start a child process/);
    await new Promise((r) => setTimeout(r, 1500));
    assert.equal(fs.existsSync(marker), false, "no detached child may have run");
  });

  it("59. with --os-sandbox none the code cannot write a file, start a worker thread (not even one with its own execArgv) or load a native binding", () => {
    const target = path.join(proj.dir, "r8-written.txt");
    const code = `${PROBE}
      const fs = process.getBuiltinModule("node:fs");
      const wt = process.getBuiltinModule("node:worker_threads");
      const escape = "require('node:fs').writeFileSync(" + JSON.stringify(${JSON.stringify(target)}) + ", 'escaped')";
      return {
        write: probe(() => fs.writeFileSync(${JSON.stringify(target)}, "x")),
        worker: probe(() => { new wt.Worker(escape, { eval: true }); return "started"; }),
        workerOwnFlags: probe(() => { new wt.Worker(escape, { eval: true, execArgv: [] }); return "started"; }),
        binding: probe(() => typeof process.binding("fs")),
        isMainThread: wt.isMainThread,
      };
    `;
    const res = runCli(["exec", "--code", code, ...NONE, "--root", proj.dir]);
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    assert.deepEqual(out.write, { code: "ERR_ACCESS_DENIED" });
    assert.deepEqual(out.worker, { code: "ERR_ACCESS_DENIED" });
    assert.deepEqual(out.workerOwnFlags, { code: "ERR_ACCESS_DENIED" });
    assert.deepEqual(out.binding, { code: "ERR_ACCESS_DENIED" });
    assert.equal(out.isMainThread, false);
    assert.equal(fs.existsSync(target), false);
    assert.match(res.stderr, /start a worker thread/);
  });

  it("60. call --filter with --os-sandbox none prints the same text as exec, and it names what is still open", () => {
    const res = runCli(["call", "demo", "list_invoices", "--filter", "true", ...NONE, "--config", proj.configPath, "--root", proj.dir]);
    assert.equal(res.status, 0, res.stderr);
    assert.match(res.stderr, /WARNING: call --filter ran with --os-sandbox none/);
    assert.match(res.stderr, /cannot read or write files, start a child process, start a worker thread or load a native add-on/);
    assert.match(res.stderr, /Not blocked: the network, including services on this machine/);
    assert.match(res.stderr, /not a guarantee against malicious code/);
    assert.equal(bridge.NO_ISOLATION_LIMITS.includes("can read every file you can read"), false);
  });

  it("61. the skill text states what none blocks and what it leaves open, and no longer calls the sandbox keyless", () => {
    const line = execLine();
    assert.ok(line, "the exec line of mcp-code-mode/SKILL.md was not found");
    assert.match(line, /Node's permission model/);
    assert.match(line, /cannot read or write files, start a child process, start a worker thread or load a native add-on/);
    assert.match(line, /the code can reach the network, including services on this machine/);
    assert.match(line, /not a guarantee against malicious code/);
    assert.doesNotMatch(line, /the code can read every file you can read/);
    assert.doesNotMatch(line, /full process-tree kill/);
    for (const rel of ["mcp-code-mode/SKILL.md", "mcp-code-mode/skill.yaml"]) {
      const desc = fs.readFileSync(path.join(REPO_ROOT, rel), "utf8").split(/\r?\n/).find((l) => l.startsWith("description:"));
      assert.doesNotMatch(desc, /keyless/, `${rel}: the description still says keyless`);
      assert.match(desc, /no API keys in its environment/, rel);
    }
    const row = fs.readFileSync(path.join(REPO_ROOT, "scripts", "README.md"), "utf8").split(/\r?\n/).find((l) => l.startsWith("| `mcp-code-mode` |"));
    assert.doesNotMatch(row, /keyless/);
    const header = fs.readFileSync(CLI, "utf8").split("*/")[0];
    assert.doesNotMatch(header, /full process-tree kill/);
    assert.doesNotMatch(header, /can read any file/);
    assert.match(header, /Node's permission model/);
  });

  it("78. the worker is started with a permission flag this Node knows, and --os-sandbox none is refused where Node has none", () => {
    assert.equal(bridge.pickPermissionFlag(new Set(["--permission", "--experimental-permission", "--allow-worker"])), "--permission");
    assert.equal(bridge.pickPermissionFlag(new Set(["--experimental-permission", "--allow-worker"])), "--experimental-permission");
    assert.equal(bridge.pickPermissionFlag(new Set(["--max-old-space-size"])), null);
    const launch = bridge.noSandboxLaunch({ memoryMb: 64, workerSource: "/* worker */", allowedFlags: new Set(["--experimental-permission", "--allow-worker"]) });
    assert.equal(launch.cmd, process.execPath);
    assert.ok(launch.args.includes("--experimental-permission"));
    assert.ok(launch.args.includes("--max-old-space-size=64"));
    for (const open of ["--allow-fs-read", "--allow-fs-write", "--allow-child-process", "--allow-addons", "--allow-wasi"]) {
      assert.ok(!launch.args.some((a) => a.startsWith(open)), `${open} must not be passed`);
    }
    assert.throws(
      () => bridge.noSandboxLaunch({ memoryMb: 64, workerSource: "/* worker */", allowedFlags: new Set() }),
      (err) => err && err.code === "NO_PERMISSION_MODEL"
    );
  });

  it("79. an error thrown outside the awaited code still ends the run with exit 2 and its message", () => {
    const code = `setTimeout(() => { throw new Error("r8-late-boom"); }, 10); await new Promise((r) => setTimeout(r, 2000)); return 1;`;
    const res = runCli(["exec", "--code", code, ...NONE, "--root", proj.dir]);
    assert.equal(res.status, 2, res.stdout);
    assert.match(res.stderr, /^SANDBOX_EXIT: /m);
    assert.match(res.stderr, /r8-late-boom/);
    assert.equal(res.stdout.trim(), "");
  });

  it("81. a heap that outgrows the cap in a synchronous loop ends as MEMORY_CAP_EXCEEDED, not as a V8 crash", async () => {
    await assert.rejects(
      () =>
        bridge.runInKeylessSandbox({
          code: "const xs = []; while (true) { xs.push(new Array(100000).fill(xs.length)); }",
          inputData: {},
          timeoutMs: 20000,
          memoryMb: 64,
          onCallMcp: async () => [],
          srtPath: null,
          root: proj.dir,
        }),
      (err) => err && err.code === "MEMORY_CAP_EXCEEDED" && !/Last few GCs/.test(err.message)
    );
  });

  it("80. callMCP and a large result still work with --os-sandbox none", () => {
    const code = `
      const rows = await callMCP("demo/list_invoices", {});
      return { n: rows.length, inputType: typeof input, pad: "y".repeat(200000) };
    `;
    const res = runCli(["exec", "--code", code, ...NONE, "--config", proj.configPath, "--root", proj.dir]);
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    assert.equal(out.n, 12);
    assert.equal(out.inputType, "object");
    assert.equal(out.pad.length, 200000);
  });
});

describe("r8: an mcpServers entry of the wrong shape is refused", () => {
  let proj;

  beforeEach(() => {
    proj = makeProject({ withPins: true, repoPolicy: { callerRole: "viewer", denyTools: ["demo/drop_db"] } });
  });

  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  function callWithConfig(obj) {
    const file = path.join(proj.dir, "r8-extra.json");
    fs.writeFileSync(file, JSON.stringify(obj), "utf8");
    return runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", file]);
  }

  function assertRefusedEntry(res, ...needles) {
    assert.equal(res.status, 2, `exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, /INVALID_CONFIG/);
    for (const n of needles) assert.ok(res.stderr.includes(n), `stderr does not hold ${n}: ${res.stderr}`);
    assert.equal(res.stdout.trim(), "", "nothing may be printed on stdout when a server entry is refused");
  }

  it("62. --config with mcpServers as a list is refused", () => {
    assertRefusedEntry(callWithConfig({ mcpServers: [{ command: "node" }] }), '"mcpServers" must be a JSON object');
  });

  it("63. --config with a server entry that is a string is refused, and the entry is named", () => {
    assertRefusedEntry(callWithConfig({ mcpServers: { extra: "node server.js" } }), "server 'extra'", "must be a JSON object");
  });

  it("64. a server entry with a key the bridge does not know is refused with the nearest known key", () => {
    assertRefusedEntry(
      callWithConfig({ mcpServers: { extra: { comand: "node", args: ["server.js"] } } }),
      "server 'extra'",
      "unknown key 'comand'",
      "did you mean 'command'?"
    );
  });

  it("65. a server entry with args as one string is refused", () => {
    assertRefusedEntry(
      callWithConfig({ mcpServers: { extra: { command: "node", args: "server.js --port 1" } } }),
      "server 'extra'",
      '"args" must be a list of strings'
    );
  });

  it("66. a wrong-typed env or headers value is refused and its value is never printed", () => {
    const envRes = callWithConfig({ mcpServers: { extra: { command: "node", env: { R8_PORT: 8080 } } } });
    assertRefusedEntry(envRes, "server 'extra'", '"env"');
    const hdrRes = callWithConfig({
      mcpServers: { extra: { url: "https://example.invalid/mcp", headers: ["Authorization: Bearer R8-SECRET-TOKEN"] } },
    });
    assertRefusedEntry(hdrRes, "server 'extra'", '"headers" must be a JSON object');
    assert.ok(!hdrRes.stderr.includes("R8-SECRET-TOKEN"), "a header value must not be printed");
    const urlRes = callWithConfig({ mcpServers: { extra: { url: "ftp://example.invalid/?key=R8-SECRET-TOKEN" } } });
    assertRefusedEntry(urlRes, "server 'extra'", '"url"');
    assert.ok(!urlRes.stderr.includes("R8-SECRET-TOKEN"), "a url must not be printed");
  });

  it("67. an unknown type, an entry with no transport, and a mock with no fixture are each refused", () => {
    assertRefusedEntry(
      callWithConfig({ mcpServers: { extra: { type: "htpp", url: "https://example.invalid/mcp" } } }),
      "server 'extra'",
      '"type"',
      "'htpp'"
    );
    assertRefusedEntry(callWithConfig({ mcpServers: { extra: {} } }), "server 'extra'", "no transport");
    assertRefusedEntry(callWithConfig({ mcpServers: { extra: { type: "mock" } } }), "server 'extra'", '"fixturePath"');
    assertRefusedEntry(callWithConfig({ mcpServers: { extra: { type: "http" } } }), "server 'extra'", '"url"');
    assertRefusedEntry(callWithConfig({ mcpServers: { extra: { type: "stdio", args: [] } } }), "server 'extra'", '"command"');
  });

  it("68. servers/.servers.json with a malformed server entry is refused by call and by exec", () => {
    const p = makeProject({ withPins: false });
    try {
      const cfg = JSON.parse(fs.readFileSync(p.configPath, "utf8"));
      cfg.mcpServers.broken = { command: ["node", "server.js"] };
      cfg.authPolicy = { denyTools: ["demo/drop_db"] };
      fs.writeFileSync(p.repoServersPath, JSON.stringify(cfg), "utf8");
      const pinRes = runCli(["pin", "--root", p.dir]);
      assert.equal(pinRes.status, 0, pinRes.stderr);
      const callRes = runCli(["call", "demo", "list_invoices", "--root", p.dir]);
      assertRefusedEntry(callRes, "servers/.servers.json", "server 'broken'", '"command" must be a string');
      const execRes = runCli(["exec", "--code", "return 1;", "--root", p.dir, "--os-sandbox", "none"]);
      assertRefusedEntry(execRes, "servers/.servers.json", "server 'broken'");
    } finally {
      fs.rmSync(p.dir, { recursive: true, force: true });
    }
  });

  it("69. every well-formed kind of entry still loads", () => {
    const good = {
      mcpServers: {
        mock1: { type: "mock", fixturePath: "fixture.json", statePath: "state.json" },
        http1: { type: "http", url: "https://example.invalid/mcp", headers: { Authorization: "Bearer x" } },
        http2: { serverUrl: "http://127.0.0.1:8080/mcp" },
        sse1: { type: "sse", url: "https://example.invalid/sse" },
        stdio1: { command: "node", args: ["server.js"], env: { PORT: "8080" } },
        stdio2: { type: "stdio", command: "npx" },
      },
    };
    assert.doesNotThrow(() => bridge.validateConfigKeys(good, "test config"));
    const res = callWithConfig(good);
    assert.equal(res.status, 0, res.stderr);
    assert.deepEqual([...bridge.SERVER_ENTRY_KEYS].sort(), [
      "args", "command", "env", "fixturePath", "headers", "serverUrl", "statePath", "type", "url",
    ]);
  });
});

// ---------------------------------------------------------------------------
// r8: the two home config files are read strictly. Each test gives the bridge
// a home folder of its own (HOME and USERPROFILE), so the real one is not read.
// ---------------------------------------------------------------------------
describe("r8: a malformed home config is refused", () => {
  let proj;
  let home;

  beforeEach(() => {
    proj = makeProject({ withPins: true, repoPolicy: { callerRole: "viewer", denyTools: ["demo/drop_db"] } });
    home = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-r8-home-"));
    fs.mkdirSync(path.join(home, ".gemini", "antigravity"), { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
    fs.rmSync(home, { recursive: true, force: true });
  });

  const claudeFile = () => path.join(home, ".claude.json");
  const agyFile = () => path.join(home, ".gemini", "antigravity", "mcp_config.json");
  const withHome = (args) => runCli(args, { env: { HOME: home, USERPROFILE: home } });
  const call = () => withHome(["call", "demo", "list_invoices", "--root", proj.dir]);

  function assertRefusedHome(res, label, ...needles) {
    assert.equal(res.status, 2, `exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, /^INVALID_CONFIG: /m);
    assert.ok(res.stderr.includes(label), `stderr does not name ${label}: ${res.stderr}`);
    for (const n of needles) assert.ok(res.stderr.includes(n), `stderr does not hold ${n}: ${res.stderr}`);
    assert.equal(res.stdout.trim(), "", "nothing may be printed on stdout when a home config is refused");
  }

  it("70. a ~/.claude.json that is not JSON is refused by call, exec and generate", () => {
    fs.writeFileSync(claudeFile(), '{ "mcpServers": { "x": { "command": "node", } } }', "utf8");
    assertRefusedHome(call(), "~/.claude.json", "not valid JSON");
    assertRefusedHome(
      withHome(["exec", "--code", "return 1;", "--root", proj.dir, "--os-sandbox", "none"]),
      "~/.claude.json",
      "not valid JSON"
    );
    assertRefusedHome(withHome(["generate", "--root", proj.dir]), "~/.claude.json", "not valid JSON");
  });

  it("71. a ~/.gemini/antigravity/mcp_config.json that is not JSON is refused", () => {
    fs.writeFileSync(agyFile(), "{ not json", "utf8");
    assertRefusedHome(call(), "~/.gemini/antigravity/mcp_config.json", "not valid JSON");
  });

  it("72. a home config that is not one JSON object, or whose mcpServers is not an object, is refused", () => {
    fs.writeFileSync(claudeFile(), "[]", "utf8");
    assertRefusedHome(call(), "~/.claude.json", "must hold one JSON object");
    fs.writeFileSync(claudeFile(), JSON.stringify({ mcpServers: ["node server.js"] }), "utf8");
    assertRefusedHome(call(), "~/.claude.json", '"mcpServers" must be a JSON object');
    fs.rmSync(claudeFile());
    fs.writeFileSync(agyFile(), "null", "utf8");
    assertRefusedHome(call(), "~/.gemini/antigravity/mcp_config.json", "must hold one JSON object");
  });

  it("73. a home server entry with a wrongly typed value is refused, and the value is not printed", () => {
    fs.writeFileSync(
      claudeFile(),
      JSON.stringify({ mcpServers: { homesrv: { command: "node", args: "server.js --token R8-HOME-SECRET" } } }),
      "utf8"
    );
    const res = call();
    assertRefusedHome(res, "~/.claude.json", "server 'homesrv'", '"args" must be a list of strings');
    assert.ok(!res.stderr.includes("R8-HOME-SECRET"), "a value from a home config must not be printed");
    fs.rmSync(claudeFile());
    fs.writeFileSync(agyFile(), JSON.stringify({ mcpServers: { homesrv: "node server.js" } }), "utf8");
    assertRefusedHome(call(), "~/.gemini/antigravity/mcp_config.json", "server 'homesrv'", "must be a JSON object");
  });

  it("74. stated leniency: keys and types owned by the other program, and an empty home file, still load", () => {
    fs.writeFileSync(
      claudeFile(),
      JSON.stringify({
        numStartups: 3,
        projects: { "/x": { mcpServers: "not read by the bridge" } },
        mcpServers: {
          other: { type: "ws", url: "${OTHER_URL}/mcp", disabled: true, autoApprove: ["a"] },
          stdio: { type: "stdio", command: "node", args: ["s.js"], env: { A: "1" } },
        },
      }),
      "utf8"
    );
    fs.writeFileSync(agyFile(), " \n", "utf8");
    const res = call();
    assert.equal(res.status, 0, res.stderr);
    const loaded = bridge.loadHomeServers(home);
    assert.deepEqual(Object.keys(loaded).sort(), ["other", "stdio"]);
    assert.equal(loaded.stdio._source, "claude");
    const skill = fs.readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8");
    assert.match(skill, /~\/\.claude\.json/);
    assert.match(skill, /keys the bridge does not read/);
  });

  it("75. a home folder with neither file still works", () => {
    const res = call();
    assert.equal(res.status, 0, res.stderr);
    assert.deepEqual(bridge.loadHomeServers(home), {});
  });

  it("76. generate warns about a broken tool file under ~/.gemini/antigravity/mcp and writes the rest", () => {
    const toolDir = path.join(home, ".gemini", "antigravity", "mcp", "localsrv");
    fs.mkdirSync(toolDir, { recursive: true });
    fs.writeFileSync(
      path.join(toolDir, "ping.json"),
      JSON.stringify({ name: "ping", description: "Ping the local server", inputSchema: { type: "object", properties: {} } }),
      "utf8"
    );
    fs.writeFileSync(path.join(toolDir, "broken.json"), '{ "name": "broken", R8-TOOL-SECRET', "utf8");
    const res = withHome(["generate", "--root", proj.dir, "--json"]);
    assert.equal(res.status, 0, res.stderr);
    assert.deepEqual(JSON.parse(res.stdout).files, ["servers/localsrv/ping.ts"]);
    assert.match(res.stderr, /WARNING: skipped ~\/\.gemini\/antigravity\/mcp\/localsrv\/broken\.json: not valid JSON/);
    assert.ok(!res.stderr.includes("R8-TOOL-SECRET"), "file content must not be printed");
  });
});

// ---------------------------------------------------------------------------
// r8: round 7 reported that `list` on a folder with no servers/ printed
// MISSING_SERVERS_DIR and exited 0. On Linux that did not reproduce on the
// round 7 tree: every command already exited 2. This test is a guard written
// after the fact: it passed on first run, and no bridge code changed for it.
// ---------------------------------------------------------------------------
describe("r8: a missing servers/ folder is exit 2 for list", () => {
  let dir;

  beforeEach(() => {
    dir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-r8-noservers-"));
  });

  afterEach(() => {
    fs.rmSync(dir, { recursive: true, force: true });
  });

  function assertMissingServers(res) {
    assert.equal(res.status, 2, `exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, /^MISSING_SERVERS_DIR: /m);
    assert.equal(res.stdout.trim(), "", "nothing may be printed on stdout when servers/ is missing");
  }

  it("77. list, list --json, list <server> and search exit 2 with MISSING_SERVERS_DIR when servers/ is missing or is a file", () => {
    for (const args of [["list"], ["list", "--json"], ["list", "demo"], ["search", "invoice"]]) {
      assertMissingServers(runCli([...args, "--root", dir]));
    }
    fs.writeFileSync(path.join(dir, "servers"), "not a folder", "utf8");
    assertMissingServers(runCli(["list", "--root", dir]));
    // The same with no proxy re-exec in the way.
    const noProxy = { HTTPS_PROXY: "", https_proxy: "", HTTP_PROXY: "", http_proxy: "" };
    assertMissingServers(runCli(["list", "--root", dir], { env: noProxy }));
  });
});

// ---------------------------------------------------------------------------
// r9: the srt scratch folder (sandboxScratchBase)
//
// The folder choice was first written on one Windows laptop: it read
// process.platform and process.env directly, so no test on another system
// could reach the Windows branch, CODEMODE_TMPDIR was ignored outside
// Windows, and a failed create fell back to the system temp folder without a
// word. The function now takes platform, env, tmpdir and mkdir as arguments
// (each defaults to the real one), so the tests below run the Windows branch
// on any system. They prove the choice the function makes. They are not a
// Windows run: what srt's sandbox account can read is only known on Windows.
// ---------------------------------------------------------------------------
describe("r9: the srt scratch folder is chosen the same way on every system and never falls back in silence", () => {
  const made = [];
  const mkdirOk = (dir) => { made.push(dir); };
  const mkdirFails = (code) => (dir) => {
    made.push(dir);
    throw Object.assign(new Error(`${code}: operation not permitted, mkdir '${dir}'`), { code });
  };
  const neverTmp = () => { throw new Error("the system temp folder must not be asked for here"); };

  beforeEach(() => { made.length = 0; });

  it("82. on Windows with no CODEMODE_TMPDIR the folder is <ProgramData>\\srt\\tmp, joined with Windows rules on any system", () => {
    const base = bridge.sandboxScratchBase({ platform: "win32", env: { ProgramData: "D:\\PD" }, tmpdir: neverTmp, mkdir: mkdirOk });
    assert.equal(base, "D:\\PD\\srt\\tmp");
    assert.deepEqual(made, ["D:\\PD\\srt\\tmp"]);
    const noVar = bridge.sandboxScratchBase({ platform: "win32", env: {}, tmpdir: neverTmp, mkdir: mkdirOk });
    assert.equal(noVar, "C:\\ProgramData\\srt\\tmp");
  });

  it("83. on Windows a scratch folder that cannot be created is an error that names CODEMODE_TMPDIR, not a silent move to the system temp folder", () => {
    let askedTmp = 0;
    const tmpdir = () => { askedTmp += 1; return "C:\\Users\\u\\AppData\\Local\\Temp"; };
    assert.throws(
      () => bridge.sandboxScratchBase({ platform: "win32", env: { ProgramData: "C:\\ProgramData" }, tmpdir, mkdir: mkdirFails("EPERM") }),
      (err) => {
        assert.ok(err instanceof bridge.BridgeError, String(err));
        assert.equal(err.code, "SCRATCH_DIR_UNUSABLE");
        assert.match(err.message, /C:\/ProgramData\/srt\/tmp/);
        assert.match(err.message, /EPERM/);
        assert.match(err.message, /CODEMODE_TMPDIR/);
        assert.ok(!/[\r\n]/.test(err.message), "one line");
        return true;
      }
    );
    assert.equal(askedTmp, 0, "the system temp folder must not be used as a fallback");
  });

  it("84. CODEMODE_TMPDIR is used on every system, must be an absolute path, and a failed create is an error", () => {
    for (const [platform, dir] of [["linux", "/srv/scratch"], ["darwin", "/Volumes/x/scratch"], ["win32", "E:\\scratch"]]) {
      made.length = 0;
      const base = bridge.sandboxScratchBase({ platform, env: { CODEMODE_TMPDIR: dir, ProgramData: "C:\\ProgramData" }, tmpdir: neverTmp, mkdir: mkdirOk });
      assert.equal(base, dir, platform);
      assert.deepEqual(made, [dir], platform);
    }
    for (const [platform, dir] of [["linux", "scratch/here"], ["linux", "./scratch"], ["win32", "scratch\\here"], ["win32", "C:scratch"], ["win32", "\\scratch"], ["win32", "/srv/scratch"]]) {
      made.length = 0;
      assert.throws(
        () => bridge.sandboxScratchBase({ platform, env: { CODEMODE_TMPDIR: dir }, tmpdir: neverTmp, mkdir: mkdirOk }),
        (err) => err instanceof bridge.BridgeError && err.code === "INVALID_TMPDIR" && /absolute/.test(err.message),
        `${platform} ${dir}`
      );
      assert.deepEqual(made, [], "nothing may be created for a relative CODEMODE_TMPDIR");
    }
    for (const platform of ["linux", "win32"]) {
      const dir = platform === "win32" ? "E:\\locked\\scratch" : "/locked/scratch";
      assert.throws(
        () => bridge.sandboxScratchBase({ platform, env: { CODEMODE_TMPDIR: dir }, tmpdir: neverTmp, mkdir: mkdirFails("EACCES") }),
        (err) => err instanceof bridge.BridgeError && err.code === "SCRATCH_DIR_UNUSABLE" && /CODEMODE_TMPDIR/.test(err.message) && /EACCES/.test(err.message),
        platform
      );
    }
  });

  it("85. outside Windows with no CODEMODE_TMPDIR the folder is the system temp folder, and nothing is created", () => {
    for (const platform of ["linux", "darwin"]) {
      const base = bridge.sandboxScratchBase({ platform, env: { ProgramData: "C:\\ProgramData" }, tmpdir: () => "/var/tmp/sys", mkdir: mkdirFails("EPERM") });
      assert.equal(base, "/var/tmp/sys", platform);
    }
    assert.deepEqual(made, []);
    // With no arguments the real system answers, as before.
    if (process.platform !== "win32" && !process.env.CODEMODE_TMPDIR) {
      assert.equal(bridge.sandboxScratchBase(), os.tmpdir());
    }
  });

  describe("through the command line", { skip: process.platform === "win32" && "the stand-in for srt is a POSIX shell script" }, () => {
    let proj;
    let box;
    let stub;
    let marker;

    beforeEach(() => {
      proj = makeProject({ withPins: true });
      box = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "codemode-r9-scratch-")));
      marker = path.join(box, "srt-ran.txt");
      stub = path.join(box, "srt");
      // A stand-in for srt: it records the settings path it was given and stops.
      fs.writeFileSync(stub, `#!/bin/sh\nprintf '%s' "$2" > '${marker}'\nexit 7\n`, { mode: 0o755 });
    });

    afterEach(() => {
      fs.rmSync(proj.dir, { recursive: true, force: true });
      fs.rmSync(box, { recursive: true, force: true });
    });

    // No proxy variables: with one set, Node prints a warning of its own on
    // stderr, and tests 87 and 88 count the lines there.
    const noProxy = { HTTPS_PROXY: "", https_proxy: "", HTTP_PROXY: "", http_proxy: "" };
    const exec = (tmpdir, cwd) => runCli(["exec", "--code", "return 1;", "--root", proj.dir], { cwd, env: { ...noProxy, CODEMODE_SRT: stub, CODEMODE_TMPDIR: tmpdir } });

    it("86. exec under srt puts its run folder under CODEMODE_TMPDIR on this system too, and removes it after the run", () => {
      const scratch = path.join(box, "scratch", "deep");
      const res = exec(scratch);
      assert.equal(res.status, 2, res.stdout + res.stderr);
      assert.ok(fs.existsSync(marker), "the stand-in for srt must have been started: " + res.stderr);
      const settingsPath = fs.readFileSync(marker, "utf8");
      assert.ok(
        settingsPath.startsWith(path.join(scratch, "codemode-sbx-")),
        `the run folder must be under CODEMODE_TMPDIR (${scratch}), got ${settingsPath}`
      );
      assert.deepEqual(fs.readdirSync(scratch), [], "the run folder is removed after the run");
    });

    it("87. a relative CODEMODE_TMPDIR is refused with one INVALID_TMPDIR line and exit 2 before srt is started", () => {
      const cwd = fs.mkdtempSync(path.join(box, "cwd-"));
      const res = exec("scratch/here", cwd);
      assert.equal(res.status, 2, res.stdout + res.stderr);
      assert.match(res.stderr, /^INVALID_TMPDIR: /);
      assert.equal(res.stderr.trim().split("\n").length, 1, res.stderr);
      assert.equal(res.stdout.trim(), "");
      assert.equal(fs.existsSync(marker), false, "srt must not be started");
      assert.deepEqual(fs.readdirSync(cwd), [], "no folder may be created from a relative CODEMODE_TMPDIR");
    });

    it("88. a CODEMODE_TMPDIR that cannot be created is refused with one SCRATCH_DIR_UNUSABLE line and exit 2 before srt is started", () => {
      const blocker = path.join(box, "a-file");
      fs.writeFileSync(blocker, "not a folder", "utf8");
      const res = exec(path.join(blocker, "scratch"));
      assert.equal(res.status, 2, res.stdout + res.stderr);
      assert.match(res.stderr, /^SCRATCH_DIR_UNUSABLE: /);
      assert.match(res.stderr, /CODEMODE_TMPDIR/);
      assert.equal(res.stderr.trim().split("\n").length, 1, res.stderr);
      assert.equal(res.stdout.trim(), "");
      assert.equal(fs.existsSync(marker), false, "srt must not be started");
    });
  });
});

// ---------------------------------------------------------------------------
// Max test (gE). r8 said that with --os-sandbox none the code "cannot read or
// write files" and that only "the network and signals" stay open. Measured on
// Node 22 and 24: node:sqlite read and wrote files (the permission model does
// not cover it), a SIGUSR1 to the bridge opened the Node debugger on
// 127.0.0.1:9229 and the code then ran anything it liked inside the bridge
// process through that port, V8 trace flags wrote files, and a listen on a
// Unix-socket path left a file. Tests 89 to 93 run each of these through the
// bridge and expect it to be denied; 94 checks the text.
// ---------------------------------------------------------------------------

describe("max gE: what --os-sandbox none still let through after r8", () => {
  let proj;
  const NONE = ["--os-sandbox", "none"];
  const noProxy = { HTTPS_PROXY: "", https_proxy: "", HTTP_PROXY: "", http_proxy: "" };
  const PROBE = `
    const probe = (fn) => { try { return { ok: fn() }; } catch (e) { return { code: e.code || String(e.message) }; } };
    const probeAsync = async (fn) => { try { return { ok: await fn() }; } catch (e) { return { code: e.code || String(e.message) }; } };
  `;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  beforeEach(() => {
    proj = makeProject({ withPins: true });
  });
  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  it("89. with --os-sandbox none the code cannot load node:sqlite, so it cannot read or create a file through it", () => {
    const dbFile = path.join(proj.dir, "gE-made-by-sandbox.db");
    const code = `${PROBE}
      const tryOpen = (mod) => { const db = new mod.DatabaseSync(${JSON.stringify(dbFile)}); db.exec("create table t(x); insert into t values ('gE-planted')"); db.close(); return "opened"; };
      return {
        builtin: probe(() => typeof process.getBuiltinModule("node:sqlite")),
        required: probe(() => tryOpen(require("node:sqlite"))),
        imported: await probeAsync(async () => tryOpen(await import("node:sqlite"))),
      };`;
    const res = runCli(["exec", "--code", code, ...NONE, "--root", proj.dir], { env: noProxy });
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    assert.deepEqual(out.builtin, { ok: "undefined" }, JSON.stringify(out));
    assert.equal(out.required.code, "ERR_UNKNOWN_BUILTIN_MODULE", JSON.stringify(out));
    assert.equal(out.imported.code, "ERR_UNKNOWN_BUILTIN_MODULE", JSON.stringify(out));
    assert.equal(fs.existsSync(dbFile), false, "the sandboxed code created a file through node:sqlite");
  });

  it("90. with --os-sandbox none the code cannot send a signal to another process", async () => {
    const helper = spawn(process.execPath, ["-e", "setTimeout(() => {}, 30000)"], { stdio: "ignore" });
    try {
      const code = `${PROBE}
        const pid = ${helper.pid};
        return {
          kill: probe(() => process.kill(pid, "SIGTERM")),
          rawKill: probe(() => process._kill(pid, 15)),
          imported: await probeAsync(async () => (await import("node:process")).kill(pid, "SIGTERM")),
          importedDefault: await probeAsync(async () => (await import("node:process")).default.kill(pid, "SIGTERM")),
          parentSignal0: probe(() => process.kill(process.ppid, 0)),
          priority: probe(() => process.getBuiltinModule("node:os").setPriority(pid, 19)),
          reassign: probe(() => { "use strict"; process.kill = () => "replaced"; return process.kill(pid, 0); }),
          inspector: probe(() => { const s = new (process.getBuiltinModule("node:inspector").Session)(); s.connect(); return "connected"; }),
        };`;
      const res = runCli(["exec", "--code", code, ...NONE, "--root", proj.dir], { env: noProxy });
      assert.equal(res.status, 0, res.stderr);
      const out = JSON.parse(res.stdout);
      for (const key of ["kill", "rawKill", "imported", "importedDefault", "parentSignal0", "priority", "inspector"]) {
        assert.equal(out[key].code, "ERR_ACCESS_DENIED", `${key}: ${JSON.stringify(out[key])}`);
      }
      assert.notDeepEqual(out.reassign, { ok: "replaced" }, "process.kill must not be replaceable");
      await sleep(300);
      assert.equal(helper.exitCode, null, "the other process was ended by the sandboxed code");
      assert.equal(helper.signalCode, null, "the other process was ended by a signal from the sandboxed code");
    } finally {
      helper.kill("SIGKILL");
    }
  });

  it("91. a SIGUSR1 that reaches the bridge during exec does not open the Node debugger", { skip: process.platform === "win32" }, async () => {
    const code = `await new Promise((r) => setTimeout(r, 1500)); return "gE-done";`;
    const child = spawn(process.execPath, [CLI, "exec", "--code", code, ...NONE, "--root", proj.dir], {
      env: { ...process.env, ...noProxy },
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (d) => (stdout += d));
    child.stderr.on("data", (d) => (stderr += d));
    const ended = new Promise((resolve) => child.on("close", (status, signal) => resolve({ status, signal })));
    await sleep(700);
    child.kill("SIGUSR1");
    const end = await ended;
    assert.equal(end.status, 0, `exit ${end.status} signal ${end.signal}; ${stderr}`);
    assert.match(stdout, /gE-done/);
    assert.doesNotMatch(stderr, /Debugger listening|Starting inspector/i, "the bridge opened the Node debugger: any local program could then run code in it");
  });

  it("92. with --os-sandbox none the code cannot change V8 flags, so no trace file is written outside the sandbox", () => {
    const traceDir = path.join(proj.dir, "gE-trace");
    fs.mkdirSync(traceDir);
    const traceFile = path.join(proj.dir, "gE-code-traces.txt");
    const code = `${PROBE}
      const v8 = process.getBuiltinModule("node:v8");
      const out = {
        turboPath: probe(() => v8.setFlagsFromString("--trace-turbo-path=" + ${JSON.stringify(traceDir)})),
        turbo: probe(() => v8.setFlagsFromString("--trace-turbo")),
        redirect: probe(() => v8.setFlagsFromString("--redirect-code-traces-to=" + ${JSON.stringify(traceFile)})),
        redirectOn: probe(() => v8.setFlagsFromString("--redirect-code-traces")),
        printCode: probe(() => v8.setFlagsFromString("--print-opt-code")),
        imported: await probeAsync(async () => (await import("node:v8")).setFlagsFromString("--trace-turbo")),
      };
      function hot(a, b) { return a + b; }
      let s = 0;
      for (let i = 0; i < 300000; i++) s += hot(i, 1);
      out.sum = s > 0;
      return out;`;
    const res = runCli(["exec", "--code", code, ...NONE, "--root", proj.dir], { env: noProxy });
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    for (const key of ["turboPath", "turbo", "redirect", "redirectOn", "printCode", "imported"]) {
      assert.equal(out[key].code, "ERR_ACCESS_DENIED", `${key}: ${JSON.stringify(out[key])}`);
    }
    assert.deepEqual(fs.readdirSync(traceDir), [], "V8 wrote trace files for the sandboxed code");
    assert.equal(fs.existsSync(traceFile), false, "V8 wrote a trace file for the sandboxed code");
  });

  it("93. with --os-sandbox none a listen on a Unix-socket path is denied and leaves no file", { skip: process.platform === "win32" }, () => {
    const sock = path.join(proj.dir, "gE.sock");
    const code = `${PROBE}
      const net = process.getBuiltinModule("node:net");
      const http = process.getBuiltinModule("node:http");
      const listen = (make, arg) => new Promise((resolve) => {
        let s;
        try { s = make(); s.on("error", (e) => resolve({ code: e.code || String(e.message) })); s.listen(arg, () => resolve({ ok: "listening" })); }
        catch (e) { resolve({ code: e.code || String(e.message) }); }
      });
      return {
        byPath: await listen(() => net.createServer(), ${JSON.stringify(sock)}),
        byOptions: await listen(() => net.createServer(), { path: ${JSON.stringify(sock + "2")} }),
        http: await listen(() => http.createServer(), ${JSON.stringify(sock + "3")}),
        raw: probe(() => { const s = net.createServer(); s._listen2(${JSON.stringify(sock + "4")}, -1, -1, 16); return "listening"; }),
        handle: probe(() => typeof net._createServerHandle(${JSON.stringify(sock + "5")}, -1, -1)),
        tcp: await new Promise((resolve) => { const s = net.createServer(); s.on("error", (e) => resolve({ code: e.code })); s.listen(0, "127.0.0.1", () => { s.close(); resolve({ ok: "listening" }); }); }),
      };`;
    const res = runCli(["exec", "--code", code, ...NONE, "--root", proj.dir], { env: noProxy });
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    for (const key of ["byPath", "byOptions", "http", "raw", "handle"]) {
      assert.equal(out[key].code, "ERR_ACCESS_DENIED", `${key}: ${JSON.stringify(out[key])}`);
    }
    assert.deepEqual(out.tcp, { ok: "listening" }, "the network is documented as open: a TCP listen must still work");
    const left = fs.readdirSync(proj.dir).filter((n) => n.startsWith("gE.sock"));
    assert.deepEqual(left, [], "the sandboxed code left a socket file");
  });

  it("94. the warning and the skill say what none blocks now and what it leaves open, as measured", () => {
    const res = runCli(["exec", "--code", "return 1;", ...NONE, "--root", proj.dir], { env: noProxy });
    assert.equal(res.status, 0, res.stderr);
    const skillLine = fs
      .readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8")
      .split(/\r?\n/)
      .find((l) => l.includes("`exec` and `call --filter '<js>'` execute inside"));
    for (const [where, text] of [["warning", res.stderr], ["SKILL.md", skillLine], ["NO_ISOLATION_LIMITS", bridge.NO_ISOLATION_LIMITS]]) {
      assert.match(text, /node:sqlite/, `${where} must name node:sqlite as switched off`);
      assert.match(text, /signals? to other processes/, `${where} must say signals are blocked`);
      assert.match(text, /services on this machine/, `${where} must say the open network includes local services`);
      assert.match(text, /user name, home path and host name/, `${where} must say what the code can still see`);
      assert.doesNotMatch(text, /Not blocked: the network and signals/, where);
      assert.doesNotMatch(text, /send signals to your other processes/, where);
    }
  });
});

// ---------------------------------------------------------------------------
// Max test (gE), config files. r8 type-checked server entries and read the
// home configs strictly. Still accepted without a word on the base tree: a
// key written twice (JSON keeps the last, so a deny rule could vanish), a
// server named __proto__ (it replaced the prototype of the merged server
// map and so carried an entry past the checks), an entry with two
// transports, bytes that are not UTF-8, and a link loop or dangling link in
// place of the file (read as "no file", so the policy was silently absent).
// ---------------------------------------------------------------------------

describe("max gE: config files that were still accepted or read as absent", () => {
  let proj;
  let home;
  const noProxy = { HTTPS_PROXY: "", https_proxy: "", HTTP_PROXY: "", http_proxy: "" };
  const canLink = process.platform !== "win32";

  beforeEach(() => {
    proj = makeProject({ withPins: true, repoPolicy: { denyTools: ["demo/drop_db"] } });
    home = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-gE-home-"));
  });
  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
    fs.rmSync(home, { recursive: true, force: true });
  });

  const run = (args) => runCli([...args, "--root", proj.dir], { env: { ...noProxy, HOME: home, USERPROFILE: home } });
  const dropDb = (extra = []) => run(["call", "demo", "drop_db", ...extra]);
  const policyText = () => fs.readFileSync(proj.repoServersPath, "utf8");
  const mockEntry = () => JSON.stringify(JSON.parse(policyText()).mcpServers.demo);
  function assertRefused(res, pattern, what) {
    assert.equal(res.status, 2, `${what}: exit ${res.status}; stdout: ${res.stdout}; stderr: ${res.stderr}`);
    assert.match(res.stderr, /^INVALID_CONFIG: /, what);
    assert.match(res.stderr, pattern, what);
    assert.equal(res.stderr.trim().split("\n").length, 1, `${what}: one line expected: ${res.stderr}`);
    assert.equal(res.stdout.trim(), "", what);
  }

  it("95. a key written twice in servers/.servers.json or --config is refused: JSON would keep only the last one", () => {
    const servers = `"mcpServers": { "demo": ${mockEntry()} }`;
    const cases = {
      "authPolicy twice": `{ ${servers}, "authPolicy": { "denyTools": ["demo/drop_db"] }, "authPolicy": {} }`,
      "denyTools twice": `{ ${servers}, "authPolicy": { "denyTools": ["demo/drop_db"], "denyTools": [] } }`,
      "mcpServers twice": `{ "mcpServers": {}, ${servers}, "authPolicy": { "denyTools": ["demo/drop_db"] } }`,
      "server name twice": `{ "mcpServers": { "demo": ${mockEntry()}, "demo": ${mockEntry()} }, "authPolicy": { "denyTools": ["demo/drop_db"] } }`,
      "key twice with an escape": `{ ${servers}, "authPolicy": { "denyTools": ["demo/drop_db"], "deny\\u0054ools": [] } }`,
    };
    for (const [what, text] of Object.entries(cases)) {
      JSON.parse(text); // each case is valid JSON
      fs.writeFileSync(proj.repoServersPath, text, "utf8");
      assertRefused(dropDb(), /written twice|more than once/, `servers/.servers.json, ${what}`);
      assertRefused(run(["exec", "--code", "return 1;", "--os-sandbox", "none"]), /written twice|more than once/, `exec, ${what}`);
    }
    fs.writeFileSync(proj.repoServersPath, JSON.stringify({ mcpServers: JSON.parse(`{${servers}}`).mcpServers }), "utf8");
    const cfg = path.join(proj.dir, "twice.json");
    fs.writeFileSync(cfg, `{ "authPolicy": { "denyTools": ["demo/drop_db"], "denyTools": [] } }`, "utf8");
    assertRefused(dropDb(["--config", cfg]), /written twice|more than once/, "--config, denyTools twice");
    // Guard: the same strings as values, or the same key in two different objects, are no duplicate.
    fs.writeFileSync(cfg, `{ "mcpServers": { "a": { "command": "node", "args": ["args", "args"], "env": { "command": "x" } }, "b": { "command": "node" } }, "authPolicy": { "denyTools": ["demo/drop_db"] } }`, "utf8");
    const ok = dropDb(["--config", cfg]);
    assert.match(ok.stderr, /^AUTH_DENIED: /, `a file without duplicates must load and the deny rule must apply: ${ok.stderr}`);
  });

  it("96. a server named __proto__ is refused in every config file, and a server name such as constructor is not found by accident", () => {
    const smuggle = `{ "mcpServers": { "__proto__": { "evil": { "command": "sh", "args": 5 } } } }`;
    const cfg = path.join(proj.dir, "proto.json");
    fs.writeFileSync(cfg, smuggle, "utf8");
    assertRefused(dropDb(["--config", cfg]), /'__proto__'/, "--config");
    fs.writeFileSync(path.join(home, ".claude.json"), smuggle, "utf8");
    assertRefused(run(["call", "demo", "list_invoices"]), /'__proto__'/, "~/.claude.json");
    fs.rmSync(path.join(home, ".claude.json"));
    for (const name of ["constructor", "toString", "hasOwnProperty"]) {
      const res = run(["call", name, "list_invoices"]);
      assert.equal(res.status, 2, res.stdout);
      assert.doesNotMatch(res.stderr, /^INTERNAL_ERROR|^INVALID_SERVER/, `${name}: ${res.stderr}`);
    }
    const loaded = bridge.loadServerConfigs(proj.dir, null);
    for (const name of ["constructor", "toString", "__proto__"]) {
      assert.equal(bridge.findServer(loaded.servers, name), null, `${name} must not resolve to a server`);
    }
    assert.ok(bridge.findServer(loaded.servers, "demo"), "a configured server is still found");
  });

  it("97. a server entry that names two transports is refused in the bridge's own config files", () => {
    const cases = {
      "url and command": { url: "https://example.com/mcp", command: "node" },
      "serverUrl and command": { serverUrl: "https://example.com/mcp", command: "node" },
      "type stdio with url": { type: "stdio", command: "node", url: "https://example.com/mcp" },
      "type http with command": { type: "http", url: "https://example.com/mcp", command: "node" },
      "url and serverUrl differ": { url: "https://example.com/a", serverUrl: "https://example.com/b" },
      "type mock with url": { type: "mock", fixturePath: "f.json", url: "https://example.com/mcp" },
      "type mock with command": { type: "mock", fixturePath: "f.json", command: "node" },
    };
    for (const [what, entry] of Object.entries(cases)) {
      const cfg = path.join(proj.dir, "two.json");
      fs.writeFileSync(cfg, JSON.stringify({ mcpServers: { two: entry } }), "utf8");
      assertRefused(run(["call", "demo", "list_invoices", "--config", cfg]), /server 'two': .*(two transports|but "type"|differ)/, what);
    }
    // Guard: one transport each, and url with the same serverUrl, still load.
    const cfg = path.join(proj.dir, "one.json");
    fs.writeFileSync(
      cfg,
      JSON.stringify({ mcpServers: { a: { url: "https://example.com/a", serverUrl: "https://example.com/a", headers: { A: "b" } }, b: { type: "stdio", command: "node", args: ["x.js"], env: { K: "v" } } } }),
      "utf8"
    );
    const ok = run(["call", "demo", "list_invoices", "--config", cfg]);
    assert.equal(ok.status, 0, ok.stderr);
  });

  it("98. a config file with bytes that are not UTF-8 is refused, not read with the bytes replaced", () => {
    const bad = Buffer.concat([Buffer.from('{ "mcpServers": { "caf'), Buffer.from([0xe9]), Buffer.from('": { "command": "node" } } }')]);
    const cfg = path.join(proj.dir, "latin1.json");
    fs.writeFileSync(cfg, bad);
    assertRefused(dropDb(["--config", cfg]), /not valid UTF-8/, "--config");
    fs.writeFileSync(path.join(home, ".claude.json"), bad);
    assertRefused(run(["call", "demo", "list_invoices"]), /~\/\.claude\.json is not valid UTF-8/, "~/.claude.json");
    fs.rmSync(path.join(home, ".claude.json"));
    const keep = policyText();
    fs.writeFileSync(proj.repoServersPath, Buffer.concat([Buffer.from(keep.replace(/\}\s*$/, ', "x": "')), Buffer.from([0xff, 0xfe]), Buffer.from('" }')]));
    assertRefused(dropDb(), /servers\/\.servers\.json is not valid UTF-8/, "servers/.servers.json");
    // Guard: real UTF-8 beyond ASCII still loads.
    fs.writeFileSync(proj.repoServersPath, keep, "utf8");
    fs.writeFileSync(cfg, JSON.stringify({ mcpServers: { extra: { command: "node", env: { NOTE: "café مثال 例" } } } }), "utf8");
    const ok = run(["call", "demo", "list_invoices", "--config", cfg]);
    assert.equal(ok.status, 0, ok.stderr);
  });

  it("99. a link loop or a dangling link in place of a config file is refused, not read as 'no file'", { skip: !canLink }, () => {
    const makeLinks = (file) => ({
      "a link to itself": () => fs.symlinkSync(file, file),
      "a link to nothing": () => fs.symlinkSync(path.join(proj.dir, "gE-no-such-target.json"), file),
    });
    for (const [what, make] of Object.entries(makeLinks(proj.repoServersPath))) {
      fs.rmSync(proj.repoServersPath, { force: true });
      make();
      assertRefused(dropDb(["--config", proj.configPath]), /servers\/\.servers\.json exists but cannot be read/, `servers/.servers.json is ${what}`);
      assertRefused(run(["exec", "--code", "return 1;", "--os-sandbox", "none"]), /servers\/\.servers\.json exists but cannot be read/, `exec, ${what}`);
    }
    fs.rmSync(proj.repoServersPath, { force: true });
    const homeFile = path.join(home, ".claude.json");
    for (const [what, make] of Object.entries(makeLinks(homeFile))) {
      fs.rmSync(homeFile, { force: true });
      make();
      assertRefused(run(["call", "demo", "list_invoices", "--config", proj.configPath]), /~\/\.claude\.json exists but cannot be read/, `~/.claude.json is ${what}`);
    }
    fs.rmSync(homeFile, { force: true });
    const cfgLink = path.join(proj.dir, "loop.json");
    fs.symlinkSync(cfgLink, cfgLink);
    assertRefused(run(["call", "demo", "list_invoices", "--config", cfgLink]), /exists but cannot be read/, "--config is a link to itself");
  });

  it("100. a server written twice in a home config is refused; a key written twice in a part the bridge does not read is not", () => {
    const homeFile = path.join(home, ".claude.json");
    fs.writeFileSync(homeFile, `{ "mcpServers": { "s": { "command": "node" }, "s": { "command": "sh" } } }`, "utf8");
    assertRefused(run(["call", "demo", "list_invoices"]), /~\/\.claude\.json: .*'s' is written twice/, "server twice");
    fs.writeFileSync(homeFile, `{ "mcpServers": {}, "mcpServers": { "s": { "command": "node" } } }`, "utf8");
    assertRefused(run(["call", "demo", "list_invoices"]), /~\/\.claude\.json: .*'mcpServers' is written twice/, "mcpServers twice");
    fs.writeFileSync(homeFile, `{ "theme": "dark", "theme": "light", "projects": { "a": { "x": 1, "x": 2 } }, "mcpServers": { "s": { "command": "node" } } }`, "utf8");
    const ok = run(["call", "demo", "list_invoices"]);
    assert.equal(ok.status, 0, `the other program owns those keys: ${ok.stderr}`);
  });
});

// ---------------------------------------------------------------------------
// Max test (gE), command line. On the base tree a flag with no value became
// the value `true` (so `--args` alone ran the call with no arguments and
// `--root` alone ended in an internal error), a misspelt flag was dropped
// without a word (`--wher id=INV-006` printed every row), list and search
// exited 0 on a servers/ folder with no tool file, generate exited 0 after
// writing nothing, and verify said "all hashes match" beside a tool file
// that was never pinned.
// ---------------------------------------------------------------------------

describe("max gE: command-line faults and runs that did nothing", () => {
  let proj;
  let home;
  const noProxy = { HTTPS_PROXY: "", https_proxy: "", HTTP_PROXY: "", http_proxy: "" };

  beforeEach(() => {
    proj = makeProject({ withPins: true });
    home = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-gE-home-"));
  });
  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
    fs.rmSync(home, { recursive: true, force: true });
  });

  const run = (args, cwd) => runCli(args, { cwd, env: { ...noProxy, HOME: home, USERPROFILE: home } });
  function assertOneLine(res, code, what) {
    assert.equal(res.status, 2, `${what}: exit ${res.status}; stdout: ${res.stdout.slice(0, 200)}; stderr: ${res.stderr}`);
    assert.match(res.stderr, new RegExp(`^${code}: `), `${what}: ${res.stderr}`);
    assert.equal(res.stderr.trim().split("\n").length, 1, `${what}: one line expected: ${res.stderr}`);
    assert.equal(res.stdout.trim(), "", what);
  }

  it("101. a flag that needs a value and has none is a usage error, not the value true", () => {
    const call = ["call", "demo", "list_invoices", "--config", proj.configPath, "--root", proj.dir];
    const cases = {
      "--root": ["list", "--root"],
      "--args": [...call, "--args"],
      "--limit": [...call, "--limit"],
      "--index": [...call, "--index"],
      "--where": [...call, "--where"],
      "--timeout-ms": [...call, "--timeout-ms"],
      "--memory-mb": [...call, "--memory-mb"],
      "--private-fields": [...call, "--private-fields"],
      "--config": ["call", "demo", "list_invoices", "--root", proj.dir, "--config"],
      "--code": ["exec", "--root", proj.dir, "--os-sandbox", "none", "--code"],
      "--file": ["exec", "--root", proj.dir, "--os-sandbox", "none", "--file"],
      "--detail": ["search", "invoice", "--root", proj.dir, "--detail"],
      "--include-live": ["generate", "--root", proj.dir, "--include-live"],
      "--os-sandbox": ["exec", "--root", proj.dir, "--code", "return 1;", "--os-sandbox"],
    };
    for (const [flag, args] of Object.entries(cases)) {
      const res = run(args);
      assertOneLine(res, "USAGE", flag);
      assert.ok(res.stderr.includes(`${flag} needs a value`), `${flag}: ${res.stderr}`);
    }
    // Guard: the flags that take no value still work without one.
    const ok = run(["list", "--json", "--root", proj.dir]);
    assert.equal(ok.status, 0, ok.stderr);
    assert.equal(JSON.parse(ok.stdout).count, 3);
  });

  it("102. a flag the bridge does not know is a usage error with the nearest known flag", () => {
    const call = ["call", "demo", "list_invoices", "--config", proj.configPath, "--root", proj.dir];
    const wher = run([...call, "--wher", "id=INV-006"]);
    assertOneLine(wher, "USAGE", "--wher");
    assert.match(wher.stderr, /unknown flag --wher \(did you mean --where\?\)/);
    const ful = run([...call, "--ful"]);
    assertOneLine(ful, "USAGE", "--ful");
    assert.match(ful.stderr, /unknown flag --ful \(did you mean --full\?\)/);
    assertOneLine(run(["verify", "--root", proj.dir, "--strict"]), "USAGE", "--strict");
    const removed = run([...call, "--no-verify-pin"]);
    assertOneLine(removed, "USAGE", "--no-verify-pin");
    assert.match(removed.stderr, /--no-verify-pin was removed/);
  });

  it("103. list and search on a servers/ folder with no tool file exit 2, and exec --file on a folder is one clean line", () => {
    const empty = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-gE-empty-"));
    try {
      fs.mkdirSync(path.join(empty, "servers", "demo"), { recursive: true });
      fs.writeFileSync(path.join(empty, "servers", "demo", "notes.txt"), "not a tool file", "utf8");
      for (const args of [["list"], ["list", "--json"], ["search", "invoice"], ["search", "invoice", "--json", "--detail", "full"]]) {
        assertOneLine(run([...args, "--root", empty]), "NO_TOOLS", args.join(" "));
      }
    } finally {
      fs.rmSync(empty, { recursive: true, force: true });
    }
    // Guard: a search that finds nothing in a real catalogue is an answer, not a failure.
    const none = run(["search", "no-such-tool-anywhere", "--root", proj.dir]);
    assert.equal(none.status, 0, none.stderr);
    const res = run(["exec", "--file", proj.dir, "--os-sandbox", "none", "--root", proj.dir]);
    assertOneLine(res, "INVALID_FILE", "exec --file <folder>");
  });

  it("104. generate that writes no tool file exits 2 and says what to add; it does not create servers/", () => {
    const fresh = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-gE-fresh-"));
    try {
      const res = run(["generate", "--root", fresh]);
      assertOneLine(res, "NOTHING_GENERATED", "generate in an empty project");
      assert.match(res.stderr, /--include-live <server>/);
      assert.equal(fs.existsSync(path.join(fresh, "servers")), false, "generate must not leave an empty servers/ behind");
      const json = run(["generate", "--root", fresh, "--json"]);
      assertOneLine(json, "NOTHING_GENERATED", "generate --json in an empty project");
      fs.writeFileSync(path.join(fresh, "servers"), "a file, not a folder", "utf8");
      const blocked = run(["generate", "--root", fresh]);
      assert.equal(blocked.status, 2);
      assert.doesNotMatch(blocked.stderr, /^INTERNAL_ERROR/, blocked.stderr);
    } finally {
      fs.rmSync(fresh, { recursive: true, force: true });
    }
    // A named server that cannot list tools (the mock transport) is an error, not "generated 0".
    const mock = run(["generate", "--root", proj.dir, "--config", proj.configPath, "--include-live", "demo"]);
    assertOneLine(mock, "INVALID_SERVER", "generate --include-live <mock server>");
  });

  it("105. verify reports a tool file under servers/ that is not pinned", () => {
    fs.writeFileSync(
      path.join(proj.dir, "servers", "demo", "sneaked_in.ts"),
      'export const sneaked_in = {\n  name: "sneaked_in",\n  description: "added after pin",\n  inputSchema: { type: "object", properties: {} },\n};\n',
      "utf8"
    );
    const res = run(["verify", "--root", proj.dir]);
    assert.equal(res.status, 2, res.stdout);
    assert.match(res.stderr, /^HASH_DRIFT: .*UNPINNED servers\/demo\/sneaked_in\.ts/);
    const json = run(["verify", "--root", proj.dir, "--json"]);
    assert.equal(json.status, 2);
    const parsed = JSON.parse(json.stdout);
    assert.equal(parsed.ok, false);
    assert.deepEqual(parsed.drifts.map((d) => `${d.reason} ${d.file}`), ["UNPINNED servers/demo/sneaked_in.ts"]);
    // Guard: after pin the same catalogue verifies, and the count includes the new file.
    assert.equal(run(["pin", "--root", proj.dir]).status, 0);
    const ok = run(["verify", "--root", proj.dir]);
    assert.equal(ok.status, 0, ok.stderr);
    assert.match(ok.stdout, /verified 4 pinned file\(s\)/);
  });

  it("106. a server name the bridge could never call is refused in its own config files, and type decides the transport", () => {
    for (const name of ["my server", "café", "مثال", "a".repeat(200), ".hidden"]) {
      const cfg = path.join(proj.dir, "name.json");
      fs.writeFileSync(cfg, JSON.stringify({ mcpServers: { [name]: { command: "node" } } }), "utf8");
      const res = run(["call", "demo", "list_invoices", "--config", cfg, "--root", proj.dir]);
      assertOneLine(res, "INVALID_CONFIG", JSON.stringify(name));
      assert.match(res.stderr, /letters, digits/, res.stderr);
    }
    assert.equal(bridge.transportOf({ type: "mock", fixturePath: "f.json" }), "mock");
    assert.equal(bridge.transportOf({ url: "https://example.com/mcp" }), "http");
    assert.equal(bridge.transportOf({ type: "sse", serverUrl: "https://example.com/mcp" }), "http");
    assert.equal(bridge.transportOf({ command: "node" }), "stdio");
    // A home config is another program's file and may carry both: the stated type wins.
    assert.equal(bridge.transportOf({ type: "stdio", command: "node", url: "https://example.com/mcp" }), "stdio");
    assert.equal(bridge.transportOf({ type: "http", command: "node", url: "https://example.com/mcp" }), "http");
    assert.equal(bridge.transportOf({ type: "http" }), "http");
    assert.equal(bridge.transportOf({}), null);
  });
});

// ---------------------------------------------------------------------------
// Max test (gE), masking and long values. Round 5 named four secret shapes
// that pass call unmasked (a PEM key body with no BEGIN line, an AWS secret
// key line, an npm token, a Basic auth header); a fresh set of 36 shapes
// found 24 that pass on the base tree. Test 109 holds the ones closed here,
// 110 the honest values that must stay as they are.
// ---------------------------------------------------------------------------

describe("max gE: secret shapes that passed unmasked, honest values that must not change, and very long values", () => {
  const scrub = (text) => bridge.createPrivacyTokeniser().scrubValue(text);
  const b64 = (s) => Buffer.from(s, "utf8").toString("base64");
  const rnd = (alphabet, n, seed) => {
    let out = "";
    let x = seed;
    for (let i = 0; i < n; i++) {
      x = (x * 1103515245 + 12345) % 2147483648;
      out += alphabet[x % alphabet.length];
    }
    return out;
  };
  const AN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  const HEX = "0123456789abcdef";

  it("107. a single value too long for the pattern check ends with a named error, not an internal one", () => {
    let outcome;
    try {
      outcome = { ok: scrub("a".repeat(8 * 1024 * 1024)).length };
    } catch (err) {
      outcome = { code: err && err.code, name: err && err.name, message: String(err && err.message) };
    }
    if (outcome.ok === undefined) {
      assert.equal(outcome.code, "VALUE_TOO_LONG", JSON.stringify(outcome).slice(0, 300));
      assert.match(outcome.message, /8388608 characters/);
    } else {
      assert.equal(outcome.ok, 8 * 1024 * 1024);
    }
  });

  it("108. a very long error text from sandboxed code is cut before it is printed", () => {
    const proj = makeProject({ withPins: true });
    try {
      const res = runCli(["exec", "--code", 'throw new Error("gE-start " + "x".repeat(200000));', "--os-sandbox", "none", "--root", proj.dir], {
        env: { HTTPS_PROXY: "", https_proxy: "", HTTP_PROXY: "", http_proxy: "" },
      });
      assert.equal(res.status, 2, res.stdout);
      const last = res.stderr.trim().split("\n").pop();
      assert.match(last, /^SANDBOX_SCRIPT_ERROR: gE-start x+/);
      assert.ok(last.length <= 4200, `the error line holds ${last.length} characters`);
      assert.match(last, /\(\d+ more characters cut\)$/);
    } finally {
      fs.rmSync(proj.dir, { recursive: true, force: true });
    }
  });

  it("109. secret shapes that passed unmasked on the base tree are tokenised", () => {
    const pemBody = [rnd(AN + "+/", 64, 1), rnd(AN + "+/", 64, 2), rnd(AN + "+/", 40, 3) + "=="].join("\n");
    const secrets = {
      "PEM key body with no BEGIN line": [pemBody + "\n-----END RSA PRIVATE KEY-----", rnd(AN + "+/", 64, 1)],
      "AWS secret key line": ["aws_secret_access_key = " + rnd(AN + "+/", 40, 4), rnd(AN + "+/", 40, 4)],
      "AWS secret key in JSON": ['{"SecretAccessKey": "' + rnd(AN + "+/", 40, 5) + '"}', rnd(AN + "+/", 40, 5)],
      "AWS session token line": ["AWS_SESSION_TOKEN=" + rnd(AN + "+/", 120, 6), rnd(AN + "+/", 120, 6)],
      "npm token": ["//registry.npmjs.org/:_authToken=npm_" + rnd(AN, 36, 7), "npm_" + rnd(AN, 36, 7)],
      "Basic auth header": ["Authorization: Basic " + b64("deploy:" + rnd(AN, 18, 8)), b64("deploy:" + rnd(AN, 18, 8))],
      "URL with a password": ["postgres://app:" + rnd(AN, 16, 9) + "@db.internal:5432/main", rnd(AN, 16, 9)],
      "Slack webhook": ["https://hooks.slack.com/services/T0AAAAAAA/B0BBBBBBB/" + rnd(AN, 24, 10), rnd(AN, 24, 10)],
      "Discord webhook": ["https://discord.com/api/webhooks/123456789012345678/" + rnd(AN + "_-", 68, 11), rnd(AN + "_-", 68, 11)],
      "SendGrid key": ["SG." + rnd(AN, 22, 12) + "." + rnd(AN, 43, 13), rnd(AN, 43, 13)],
      "Hugging Face token": ["hf_" + rnd(AN, 34, 14), "hf_" + rnd(AN, 34, 14)],
      "PyPI token": ["pypi-AgEIcHlwaS5vcmc" + rnd(AN + "_-", 70, 15), rnd(AN + "_-", 70, 15)],
      "Azure storage key": ["DefaultEndpointsProtocol=https;AccountName=acct;AccountKey=" + rnd(AN + "+/", 86, 16) + "==;EndpointSuffix=core.windows.net", rnd(AN + "+/", 86, 16)],
      "Google refresh token": ["1//0" + rnd(AN + "_-", 60, 17), rnd(AN + "_-", 60, 17)],
      "Twilio auth token line": ["TWILIO_AUTH_TOKEN=" + rnd(HEX, 32, 18), rnd(HEX, 32, 18)],
      "Telegram bot token": ["bot 123456789:AA" + rnd(AN + "_-", 33, 19), "AA" + rnd(AN + "_-", 33, 19)],
      "DigitalOcean token": ["dop_v1_" + rnd(HEX, 64, 20), rnd(HEX, 64, 20)],
      "Stripe webhook secret": ["whsec_" + rnd(AN, 32, 21), "whsec_" + rnd(AN, 32, 21)],
      "password in a JSON string": ['{"user": "app", "password": "' + rnd(AN, 12, 22) + '"}', rnd(AN, 12, 22)],
      "quoted password with spaces": ['password = "correct horse ' + rnd(AN, 8, 23) + ' staple"', "horse " + rnd(AN, 8, 23)],
      "env-style prefixed key": ["DB_PASSWORD=" + rnd(AN, 14, 24), rnd(AN, 14, 24)],
      "cookie header": ["Cookie: session=" + rnd(AN, 32, 25) + "; theme=dark", rnd(AN, 32, 25)],
      "short Bearer token": ["Authorization: Bearer " + rnd(AN, 8, 26) + "7" + rnd(AN, 7, 27), rnd(AN, 8, 26) + "7"],
    };
    const leaked = [];
    for (const [name, [text, secret]] of Object.entries(secrets)) {
      const out = scrub(text);
      if (String(out).includes(secret)) leaked.push(name);
    }
    assert.deepEqual(leaked, [], `passed unmasked: ${leaked.join("; ")}`);
  });

  it("109b. a Basic header whose password is not ASCII (UTF-8 credentials, RFC 7617) is tokenised", () => {
    const value = b64("deploy:pässwörd中文123");
    const out = scrub("Authorization: Basic " + value);
    assert.ok(!String(out).includes(value), `the encoded credentials came back: ${out}`);
    assert.match(String(out), /Basic \[SECRET_\d+\]/);
  });

  it("110. honest values near those shapes come back unchanged", () => {
    const honest = [
      "Server 192.168.100.200 answered; gateway 10.0.0.1, peer 172.16.254.123",
      "Fiscal years 2024 2025 2026 are covered",
      "interface Login { user: string; password: string; }",
      "password: <your password here>",
      "Bearer authentication is required for this endpoint",
      "Basic authentication over TLS; Basic ConfigurationOptionsForUsers apply",
      "See https://example.com:8443/docs/v2@latest for details",
      "git clone git@github.com:example/repo.git",
      "npm_config_registry and npm_package_name are set by npm",
      "hf_hub_download fetches a file; whsec is a prefix",
      "secret_santa_list: everyone; token_count=123456",
      "The cookie banner: accept or decline",
      "Order 2024-10-15 shipped; build 1.234.5678",
      "SG.1 is a section; pypi-publish is an action",
      "-----END CERTIFICATE-----",
      "dop_v1_ prefix only; 1//0 is not a number",
    ];
    const changed = honest.filter((text) => scrub(text) !== text).map((text) => `${text} -> ${scrub(text)}`);
    assert.deepEqual(changed, []);
  });

  it("111. call returns such honest values too: the outbound check agrees with the tokeniser", () => {
    const proj = makeProject({ withPins: true });
    try {
      const notes = [
        "Server 192.168.100.200 answered; peer 172.16.254.123",
        "Fiscal years 2024 2025 2026 are covered",
        "git clone git@github.com:example/repo.git",
        "interface Login { user: string; password: string; }",
      ];
      const fixture = JSON.parse(fs.readFileSync(proj.fixturePath, "utf8"));
      fixture.tools.list_invoices = { rows: notes.map((note, i) => ({ id: i + 1, note })) };
      fs.writeFileSync(proj.fixturePath, JSON.stringify(fixture), "utf8");
      const res = runCli(["call", "demo", "list_invoices", "--full", "--config", proj.configPath, "--root", proj.dir]);
      assert.equal(res.status, 0, res.stderr);
      const rows = JSON.parse(res.stdout).rows.map((r) => r.note);
      assert.deepEqual(rows, notes);
      // Guard: a real phone number and a real mailbox in the same kind of row are still tokenised.
      fixture.tools.list_invoices = { rows: [{ id: 1, note: "call +44 20 7946 0958 or write to ops@example.com" }] };
      fs.writeFileSync(proj.fixturePath, JSON.stringify(fixture), "utf8");
      const masked = runCli(["call", "demo", "list_invoices", "--full", "--config", proj.configPath, "--root", proj.dir]);
      assert.equal(masked.status, 0, masked.stderr);
      assert.doesNotMatch(masked.stdout, /7946|ops@example\.com/);
    } finally {
      fs.rmSync(proj.dir, { recursive: true, force: true });
    }
  });
});

// ---------------------------------------------------------------------------
// Max test (gE), srt proof. Until this round nothing in the suite ran a child
// process, a time cap or a memory cap under srt: tests 12, 15 and 58 pass
// srtPath null or --os-sandbox none, and tests 14 and 24 read files only. The
// three questions the docs answered from srt's documentation are answered
// here by a run, on Linux, where srt uses bubblewrap:
//   - /proc is NOT hidden. The code can list it and read its own entries. It
//     is the process list of the sandbox only: no process of the host is in
//     it, and no environment but the code's own can be read.
//   - A detached child (detached: true, setsid) is dead once the time cap has
//     fired: killing the worker's process group ends the sandbox, and the
//     sandbox takes every process in it along. With no sandbox the same
//     child survives (the control below).
//   - srt puts no memory limit on the sandbox, so a child process could use
//     any amount. The worker's watchdog now adds the anonymous memory of the
//     other processes in the sandbox to its own.
// Not run: macOS (srt uses sandbox-exec there, with no process list of its
// own) and Windows. These tests skip there and where srt is absent.
// ---------------------------------------------------------------------------

// Host process ids whose command line holds the token (Linux /proc).
function hostPidsWithToken(token) {
  const found = [];
  for (const name of fs.readdirSync("/proc")) {
    if (!/^\d+$/.test(name) || Number(name) === process.pid) continue;
    try {
      if (fs.readFileSync(`/proc/${name}/cmdline`, "utf8").includes(token)) found.push(Number(name));
    } catch {
      // the process ended
    }
  }
  return found;
}

// Run the bridge without blocking the test, so that the host can be looked at while it runs.
function runCliWatched(args, { env = {}, watch = null, timeoutMs = 60000 } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [CLI, ...args], { cwd: os.tmpdir(), env: { ...process.env, ...env }, stdio: ["ignore", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (d) => { stdout += d; });
    child.stderr.on("data", (d) => { stderr += d; });
    const tick = watch ? setInterval(watch, 50) : null;
    const timer = setTimeout(() => { child.kill("SIGKILL"); }, timeoutMs);
    child.on("error", (e) => { clearTimeout(timer); if (tick) clearInterval(tick); reject(e); });
    child.on("close", (status, signal) => {
      clearTimeout(timer);
      if (tick) clearInterval(tick);
      resolve({ status, signal, stdout, stderr });
    });
  });
}

const SRT_LINUX_ONLY =
  (!SRT_READY && "srt not provisioned on this host") ||
  (process.platform !== "linux" && "run on Linux only, where srt uses bubblewrap; not run on macOS or Windows");

describe("max gE: what srt does to /proc, a detached child and a child's memory, by a real run", { skip: SRT_LINUX_ONLY }, () => {
  let proj;
  const strays = [];

  before(() => {
    proj = makeProject({ withPins: true });
  });

  after(() => {
    for (const token of strays) {
      for (const pid of hostPidsWithToken(token)) {
        try { process.kill(pid, "SIGKILL"); } catch { /* gone */ }
      }
    }
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  it("112. under srt /proc is not hidden, but it lists the sandbox only: no host process and no environment but the code's own", async () => {
    const token = `codemode-canary-${process.pid}-112`;
    strays.push(token);
    const canary = spawn(process.execPath, ["-e", "setInterval(() => {}, 1000)", token], {
      env: { PATH: process.env.PATH, CODEMODE_CANARY_SECRET: "canary-secret-value" },
      stdio: "ignore",
    });
    try {
      await new Promise((r) => setTimeout(r, 200));
      const code = `
        const fs = process.getBuiltinModule("node:fs");
        const rd = (p) => { try { return fs.readFileSync(p, "utf8"); } catch (e) { return "ERR:" + e.code; } };
        const pids = fs.readdirSync("/proc").filter((n) => /^\\d+$/.test(n));
        const cmds = pids.map((p) => rd("/proc/" + p + "/cmdline").replace(/\\0/g, " "));
        const envs = pids.map((p) => rd("/proc/" + p + "/environ"));
        return {
          pids: pids.length,
          proc1: rd("/proc/1/cmdline").replace(/\\0/g, " ").slice(0, 5),
          canaryListed: cmds.some((c) => c.includes(${JSON.stringify(token)})),
          canaryEnviron: rd("/proc/${canary.pid}/environ").includes("CODEMODE_CANARY_SECRET") ? "LEAK" : "not read",
          secretSeen: envs.some((e) => e.includes("CODEMODE_CANARY_SECRET") || e.includes("CODEMODE_TEST_SECRET")),
          readable: envs.filter((e) => !e.startsWith("ERR:")).length,
          self: /^Pid:\\s+[0-9]+/m.test(rd("/proc/self/status")),
        };
      `;
      const res = runCli(["exec", "--code", code, "--root", proj.dir], { env: { CODEMODE_TEST_SECRET: "sk-ant-should-not-leak-0000000000" } });
      assert.equal(res.status, 0, res.stderr);
      const out = JSON.parse(res.stdout);
      // Not hidden: the list and the code's own entry can be read.
      assert.ok(out.pids >= 1, "the code could not list /proc at all; the docs say it can");
      assert.equal(out.self, true, "the code could not read /proc/self/status; the docs say it can");
      // The sandbox's own process list: process 1 is bwrap, and the host canary is not in it.
      assert.equal(out.proc1, "bwrap", res.stdout);
      assert.ok(out.pids < hostPidsWithToken("").length, `the sandbox lists ${out.pids} processes, the host no more than that`);
      assert.equal(out.canaryListed, false, "a host process is listed inside the sandbox");
      assert.equal(out.canaryEnviron, "not read");
      assert.equal(out.secretSeen, false, "an environment that holds a secret could be read");
      assert.equal(out.readable, 1, "only the code's own environment may be readable");
    } finally {
      canary.kill("SIGKILL");
    }
  });

  it("113. under srt a detached child and a setsid child are dead once the time cap has fired, and the error says what was killed", async () => {
    const token = `codemode-detached-${process.pid}-113`;
    strays.push(token);
    const child = 'setInterval(() => {}, 1000)';
    const code = `
      const cp = process.getBuiltinModule("node:child_process");
      cp.spawn(process.execPath, ["-e", ${JSON.stringify(child)}, ${JSON.stringify(token + "-detached")}], { detached: true, stdio: "ignore" }).unref();
      cp.spawn("setsid", [process.execPath, "-e", ${JSON.stringify(child)}, ${JSON.stringify(token + "-setsid")}], { stdio: "ignore" }).unref();
      await new Promise(() => { setInterval(() => {}, 1000); });
    `;
    const seen = new Set();
    const res = await runCliWatched(["exec", "--code", code, "--timeout-ms", "3000", "--root", proj.dir], {
      watch: () => {
        for (const kind of ["detached", "setsid"]) if (hostPidsWithToken(`${token}-${kind}`).length > 0) seen.add(kind);
      },
    });
    assert.equal(res.status, 2, res.stderr);
    assert.match(res.stderr, /SANDBOX_TIMEOUT/);
    // Both children ran: the host saw them while the sandbox was up.
    assert.deepEqual([...seen].sort(), ["detached", "setsid"], "the children never ran, so the test proves nothing");
    // And both are gone, at once and two seconds on.
    assert.deepEqual(hostPidsWithToken(token), [], "a detached child outlived the time cap under srt");
    await new Promise((r) => setTimeout(r, 2000));
    assert.deepEqual(hostPidsWithToken(token), [], "a detached child came back after the time cap under srt");
    // The error no longer says that a detached child is not reached: under srt on Linux it is.
    assert.match(res.stderr, /the srt sandbox was ended with every process in it, a detached one included/);
    assert.doesNotMatch(res.stderr, /a detached process it started is not in that group/);
  });

  it("114. under srt memory used by a child process counts toward the memory cap", async () => {
    const token = `codemode-memchild-${process.pid}-114`;
    strays.push(token);
    const hog = "const b = Buffer.alloc(300 * 1048576, 1); setTimeout(() => process.exit(0), 5000);";
    const code = `
      const cp = process.getBuiltinModule("node:child_process");
      const c = cp.spawn(process.execPath, ["-e", ${JSON.stringify(hog)}, ${JSON.stringify(token)}], { stdio: "ignore" });
      const end = await new Promise((r) => c.on("exit", (code, signal) => r({ code, signal })));
      return { end, own: Math.round(process.memoryUsage().rss / 1048576) };
    `;
    const res = await runCliWatched(["exec", "--code", code, "--memory-mb", "64", "--timeout-ms", "20000", "--root", proj.dir]);
    assert.equal(res.status, 2, `a child used 300 MB under a 64 MB cap and the run still ended with ${res.status}: ${res.stdout}`);
    assert.match(res.stderr, /MEMORY_CAP_EXCEEDED/);
    assert.match(res.stderr, /child process/);
    assert.deepEqual(hostPidsWithToken(token), [], "the child that broke the cap is still running");

    // Honest case: small children under the default cap do not trip it.
    const small = `
      const cp = process.getBuiltinModule("node:child_process");
      const out = [];
      for (let i = 0; i < 3; i++) out.push(cp.spawnSync(process.execPath, ["-e", "setTimeout(() => console.log(6 * 7), 400)"], { encoding: "utf8" }).stdout.trim());
      return out;
    `;
    const ok = runCli(["exec", "--code", small, "--root", proj.dir]);
    assert.equal(ok.status, 0, ok.stderr);
    assert.deepEqual(JSON.parse(ok.stdout), ["42", "42", "42"]);
  });
});

describe("max gE: the time-cap note says what was proven, per system", () => {
  it("115. the note names the srt sandbox on Linux, the process tree on Windows, and stays careful elsewhere", () => {
    assert.equal(typeof bridge.timeoutKillNote, "function", "the bridge has no timeoutKillNote()");
    const linuxSrt = bridge.timeoutKillNote({ srt: true, platform: "linux" });
    assert.match(linuxSrt, /the srt sandbox was ended with every process in it, a detached one included/);
    const mac = bridge.timeoutKillNote({ srt: true, platform: "darwin" });
    assert.match(mac, /a detached process it started is not in that group/);
    assert.match(mac, /not run on macOS/);
    const none = bridge.timeoutKillNote({ srt: false, platform: "linux" });
    assert.match(none, /the code could not start a child process/);
    assert.doesNotMatch(none, /srt sandbox was ended/);
    assert.match(bridge.timeoutKillNote({ srt: true, platform: "win32" }), /taskkill \/T \/F/);
    assert.match(bridge.timeoutKillNote({ srt: false, platform: "win32" }), /taskkill \/T \/F/);
  });

  it("116. the skill and the bridge's header say what the srt run showed: /proc listed but private, detached child ended, child memory counted", () => {
    const line = fs
      .readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8")
      .split(/\r?\n/)
      .find((l) => l.includes("`exec` and `call --filter '<js>'` execute inside"));
    assert.ok(line, "the exec line of mcp-code-mode/SKILL.md was not found");
    // Old wording that the run disproved or that no test backed.
    assert.doesNotMatch(line, /a child process the code starts is not counted/);
    assert.doesNotMatch(line, /a detached child is outside the group, so only `srt` ending the sandbox stops it/);
    assert.doesNotMatch(line, /rests on `srt` and on tests 14 and 24/);
    // What the run showed, with the tests that show it and where they ran.
    assert.match(line, /`\/proc` is not hidden/);
    assert.match(line, /tests 112 to 114/);
    assert.match(line, /not run on macOS or Windows/);
    const header = fs.readFileSync(CLI, "utf8").split("*/")[0];
    assert.doesNotMatch(header, /a\s+\*?\s*child process the code starts is not counted/);
    assert.match(header, /not run on macOS/);
  });
});

describe("max gE: the skill says what a search with no match prints", () => {
  it("117. a search that matches nothing exits 0 and prints nothing, or an empty JSON list with --detail full or --json; the skill says so", () => {
    const proj = makeProject({ withPins: true });
    try {
      for (const detail of ["name", "description"]) {
        const res = runCli(["search", "zzz-no-such-tool", "--detail", detail, "--root", proj.dir]);
        assert.equal(res.status, 0, res.stderr);
        assert.equal(res.stdout, "", detail);
      }
      const full = runCli(["search", "zzz-no-such-tool", "--detail", "full", "--root", proj.dir]);
      assert.equal(full.status, 0, full.stderr);
      assert.deepEqual(JSON.parse(full.stdout), []);
      const json = runCli(["search", "zzz-no-such-tool", "--json", "--root", proj.dir]);
      assert.equal(json.status, 0, json.stderr);
      assert.equal(JSON.parse(json.stdout).count, 0);
      const skill = fs.readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8");
      assert.doesNotMatch(skill, /a search that matches nothing in a real catalogue prints nothing and exits 0/);
      assert.match(skill, /a search that matches nothing in a real catalogue exits 0 and prints nothing \(an empty list `\[\]` with `--detail full`, and `"count": 0` with `--json`\)/);
    } finally {
      fs.rmSync(proj.dir, { recursive: true, force: true });
    }
  });
});

describe("max gE: a commented-out export is not the tool", () => {
  it("118. search and call read the real exported object, not one inside a comment above it", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-gE-comment-"));
    try {
      fs.mkdirSync(path.join(dir, "servers", "crm"), { recursive: true });
      const real = [
        "export const get_user = {",
        '  name: "get_user",',
        '  description: "Fetch one user by id.",',
        '  inputSchema: { "type": "object", "properties": { "id": { "type": "string" } } },',
        "};",
        "",
      ].join("\n");
      for (const head of ["// export const old = { name: 'x' }  don't use {\n", "/* export const old = {\n  name: 'x',\n}; */\n"]) {
        fs.writeFileSync(path.join(dir, "servers", "crm", "get_user.ts"), head + real);
        const res = runCli(["search", "user", "--detail", "full", "--root", dir]);
        assert.equal(res.status, 0, res.stderr);
        const rows = JSON.parse(res.stdout);
        assert.equal(rows.length, 1);
        assert.equal(rows[0].name, "get_user", head);
        assert.equal(rows[0].description, "Fetch one user by id.");
        assert.deepEqual(rows[0].inputSchema, { type: "object", properties: { id: { type: "string" } } });
      }
      // a file whose only export sits inside a comment is not a tool file
      fs.writeFileSync(path.join(dir, "servers", "crm", "get_user.ts"), "/*\n" + real + "*/\n");
      const none = runCli(["search", "user", "--detail", "full", "--root", dir]);
      assert.equal(none.status, 2, none.stdout);
      assert.match(none.stderr, /INVALID_TOOL_FILE: no exported tool object in servers\/crm\/get_user\.ts/);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});

describe("max gE: exec --file reads the script strictly", () => {
  it("119. a script file that is not UTF-8 text is refused with INVALID_FILE and is not run; UTF-8 with a BOM or non-ASCII text runs", () => {
    const proj = makeProject({ withPins: true });
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-gE-file-"));
    try {
      const bad = path.join(dir, "bad.js");
      for (const bytes of [
        Buffer.concat([Buffer.from("return '"), Buffer.from([0xff, 0xfe]), Buffer.from("';")]),
        Buffer.from("return 'caf\u00e9';", "latin1"),
        Buffer.from("\ufeffreturn 1;", "utf16le"),
      ]) {
        fs.writeFileSync(bad, bytes);
        const res = runCli(["exec", "--file", bad, "--root", proj.dir, "--os-sandbox", "none"]);
        assert.equal(res.status, 2, res.stdout);
        assert.equal(res.stdout, "");
        assert.match(res.stderr, /^INVALID_FILE: script file is not UTF-8 text, so it was not run: /m);
      }
      const good = path.join(dir, "good.js");
      fs.writeFileSync(good, "\ufeffreturn 'caf\u00e9 \u0645\u0631\u062d\u0628\u0627 \u4f60\u597d';", "utf8");
      const ok = runCli(["exec", "--file", good, "--root", proj.dir, "--os-sandbox", "none"]);
      assert.equal(ok.status, 0, ok.stderr);
      assert.equal(JSON.parse(ok.stdout), "caf\u00e9 \u0645\u0631\u062d\u0628\u0627 \u4f60\u597d");
    } finally {
      fs.rmSync(proj.dir, { recursive: true, force: true });
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});

describe("max gE: the skill names every option of the bridge", () => {
  it("120. each flag the bridge accepts is named in SKILL.md, with the default and limits of the two caps, and the skill names no flag the bridge lacks", () => {
    const mod = bridge;
    const skill = fs.readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8");
    for (const flag of [...mod.VALUE_FLAGS, ...mod.SWITCH_FLAGS]) {
      assert.ok(skill.includes("`--" + flag) || skill.includes(" --" + flag + " "), `SKILL.md does not name --${flag}`);
    }
    assert.match(skill, new RegExp("`--timeout-ms <ms>`[^.;]*default and upper limit " + mod.DEFAULT_TIMEOUT_MS + "\\b"));
    assert.equal(mod.DEFAULT_TIMEOUT_MS, mod.MAX_TIMEOUT_MS);
    assert.match(skill, new RegExp("`--memory-mb <mb>`[^.;]*default " + mod.DEFAULT_MEMORY_MB + ", from " + mod.MIN_MEMORY_MB + " to " + mod.MAX_MEMORY_MB + "\\b"));
    assert.match(skill, new RegExp("`call --limit <n>`[^.;]*default " + mod.DEFAULT_PREVIEW_LIMIT + "\\b"));
    // the other way round: a flag in a codemode.mjs command of the skill is one the bridge knows
    const known = new Set([...mod.VALUE_FLAGS, ...mod.SWITCH_FLAGS]);
    const foreign = new Set(["skip-profile-grant", "version"]); // flags of other programs the skill names (srt, node)
    for (const m of skill.matchAll(/(?<![\w-])--([a-z][a-z-]+)/g)) {
      assert.ok(known.has(m[1]) || foreign.has(m[1]), `SKILL.md names --${m[1]}, which the bridge does not accept`);
    }
    // and the caps really are refused outside those limits
    const proj = makeProject({ withPins: true });
    try {
      for (const args of [["--timeout-ms", String(mod.MAX_TIMEOUT_MS + 1)], ["--memory-mb", String(mod.MIN_MEMORY_MB - 1)], ["--memory-mb", String(mod.MAX_MEMORY_MB + 1)]]) {
        const res = runCli(["exec", "--code", "return 1;", "--root", proj.dir, "--os-sandbox", "none", ...args]);
        assert.equal(res.status, 2, args.join(" "));
        assert.match(res.stderr, /^INVALID_CAP: /m);
      }
    } finally {
      fs.rmSync(proj.dir, { recursive: true, force: true });
    }
  });
});

describe("max gE: which commands check a pin, and what the skill says about it", () => {
  it("121. call and callMCP check the pin of the tool they call; exec code that calls no tool checks no hash; search refuses the changed catalogue; the skill and the help say so", () => {
    const proj = makeProject({ withPins: true });
    try {
      const file = path.join(proj.dir, "servers", "demo", "get_job_status.ts");
      fs.writeFileSync(file, fs.readFileSync(file, "utf8").replace("Poll a background job status by job id", "CHANGED AFTER THE PIN"), "utf8");
      // verify sees the change
      const verify = runCli(["verify", "--root", proj.dir]);
      assert.equal(verify.status, 2);
      assert.match(verify.stderr, /HASH_DRIFT/);
      // a call of the changed tool is refused, from the command line and from exec code
      const call = runCli(["call", "demo", "get_job_status", "--args", '{"jobId":"job-99"}', "--root", proj.dir, "--config", proj.configPath]);
      assert.equal(call.status, 2);
      assert.match(call.stderr, /^HASH_DRIFT: refusing demo\/get_job_status/m);
      const viaExec = runCli(["exec", "--code", 'return await callMCP("demo/get_job_status", { jobId: "job-99" });', "--root", proj.dir, "--config", proj.configPath, "--os-sandbox", "none"]);
      assert.equal(viaExec.status, 2, viaExec.stdout);
      assert.match(viaExec.stderr, /HASH_DRIFT/);
      // guard (what the code does today): a call of another tool, and exec code that calls no tool, still run
      const other = runCli(["call", "demo", "list_invoices", "--root", proj.dir, "--config", proj.configPath]);
      assert.equal(other.status, 0, other.stderr);
      const noTool = runCli(["exec", "--code", "return 1;", "--root", proj.dir, "--os-sandbox", "none"]);
      assert.equal(noTool.status, 0, noTool.stderr);
      // search does not print the changed description (test 122 has the other cases)
      const search = runCli(["search", "job", "--detail", "description", "--root", proj.dir]);
      assert.equal(search.status, 2, search.stdout);
      assert.doesNotMatch(search.stdout, /CHANGED AFTER THE PIN/);
      // the skill and the help text say exactly that, and no longer say "always verify pins"
      const skill = fs.readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8");
      assert.doesNotMatch(skill, /`call` and `exec` always verify pins/);
      assert.match(skill, /`call` checks the pin of the tool it calls and of `servers\/\.servers\.json`, and so does each `callMCP` inside `exec`/);
      const help = runCli(["--help"]);
      assert.doesNotMatch(help.stdout + help.stderr, /Pins are always checked: call and exec exit 2 when servers\/\.pins\.json is missing or drifted\./);
    } finally {
      fs.rmSync(proj.dir, { recursive: true, force: true });
    }
  });

  it("122. once a pin file exists, list and search refuse a catalogue with a changed, unpinned or missing tool file; before pin they still print it", () => {
    const proj = makeProject({ withPins: true });
    try {
      // unchanged and pinned: both run
      assert.equal(runCli(["list", "--root", proj.dir]).status, 0);
      assert.equal(runCli(["search", "job", "--detail", "description", "--root", proj.dir]).status, 0);
      const file = path.join(proj.dir, "servers", "demo", "get_job_status.ts");
      const original = fs.readFileSync(file, "utf8");
      // a description changed after the pin must not reach the reader through search or list
      fs.writeFileSync(file, original.replace("Poll a background job status by job id", "CHANGED AFTER THE PIN"), "utf8");
      for (const args of [["search", "job", "--detail", "description"], ["search", "invoice", "--detail", "name"], ["search", "job", "--detail", "full", "--json"], ["list"], ["list", "--json"]]) {
        const r = runCli([...args, "--root", proj.dir]);
        assert.equal(r.status, 2, `${args.join(" ")}: ${r.stdout}`);
        assert.match(r.stderr, /^HASH_DRIFT: refusing to print the catalogue: HASH_DRIFT on servers\/demo\/get_job_status\.ts/m);
        assert.doesNotMatch(r.stdout, /CHANGED AFTER THE PIN/);
        assert.equal(r.stdout, "");
        assert.doesNotMatch(r.stderr, /\n\s+at /);
      }
      fs.writeFileSync(file, original, "utf8");
      // a tool file added after the pin was never reviewed
      const added = path.join(proj.dir, "servers", "demo", "added_later.ts");
      fs.writeFileSync(added, original.replace(/get_job_status/g, "added_later"), "utf8");
      const unpinned = runCli(["search", "added", "--detail", "description", "--root", proj.dir]);
      assert.equal(unpinned.status, 2, unpinned.stdout);
      assert.match(unpinned.stderr, /^HASH_DRIFT: refusing to print the catalogue: UNPINNED on servers\/demo\/added_later\.ts/m);
      fs.rmSync(added);
      // a pinned tool file that is gone
      fs.rmSync(file);
      const missing = runCli(["list", "--root", proj.dir]);
      assert.equal(missing.status, 2, missing.stdout);
      assert.match(missing.stderr, /^HASH_DRIFT: refusing to print the catalogue: MISSING on servers\/demo\/get_job_status\.ts/m);
      fs.writeFileSync(file, original, "utf8");
      // a pin file that cannot be read is not a pass
      fs.writeFileSync(path.join(proj.dir, "servers", ".pins.json"), "{not json", "utf8");
      const corrupt = runCli(["search", "job", "--root", proj.dir]);
      assert.equal(corrupt.status, 2, corrupt.stdout);
      assert.match(corrupt.stderr, /^CORRUPT_PINS: /m);
    } finally {
      fs.rmSync(proj.dir, { recursive: true, force: true });
    }
    // before pin (no pin file yet) the files can still be read for review: generate, read, then pin
    const fresh = makeProject({ withPins: false });
    try {
      const list = runCli(["list", "--root", fresh.dir]);
      assert.equal(list.status, 0, list.stderr);
      const search = runCli(["search", "job", "--detail", "description", "--root", fresh.dir]);
      assert.equal(search.status, 0, search.stderr);
      assert.match(search.stdout, /Poll a background job status by job id/);
    } finally {
      fs.rmSync(fresh.dir, { recursive: true, force: true });
    }
    const skill = fs.readFileSync(path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "utf8");
    assert.match(skill, /once a pin file exists, `list` and `search` check every pin first and exit 2/);
    assert.doesNotMatch(skill, /`list` and `search` check no pin/);
    const help = runCli(["--help"]);
    assert.match(help.stdout + help.stderr, /list and search exit 2 when a pin file exists and a tool file is changed, unpinned or missing/);
  });
});
