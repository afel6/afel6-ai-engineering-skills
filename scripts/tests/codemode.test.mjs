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
import { spawnSync } from "node:child_process";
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
      work = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-srt-probe-"));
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

    const pidFile = path.join(proj.dir, "grandchild.pid");
    await assert.rejects(
      () =>
        bridge.runInKeylessSandbox({
          code: `
            const { spawn } = require("node:child_process");
            const fs = require("node:fs");
            const c = spawn(process.execPath, ["-e", "setTimeout(() => {}, 30000)"], { stdio: "ignore" });
            fs.writeFileSync(${JSON.stringify(pidFile)}, String(c.pid));
            await new Promise((r) => setTimeout(r, 30000));
          `,
          inputData: {},
          timeoutMs: 600,
          memoryMb: 128,
          onCallMcp: async () => [],
          srtPath: null,
          root: proj.dir,
        }),
      (err) => err && err.code === "SANDBOX_TIMEOUT"
    );
    if (fs.existsSync(pidFile)) {
      const gcPid = Number(fs.readFileSync(pidFile, "utf8").trim());
      await new Promise((r) => setTimeout(r, 150));
      let alive = true;
      try { process.kill(gcPid, 0); } catch { alive = false; }
      assert.equal(alive, false, `grandchild PID ${gcPid} survived timeout`);
    }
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
});
