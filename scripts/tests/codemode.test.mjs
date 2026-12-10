import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { describe, it, beforeEach, afterEach } from "node:test";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "..", "..");
const CLI = path.join(REPO_ROOT, "scripts", "codemode.mjs");

function runCli(args, { cwd = os.tmpdir(), env = {} } = {}) {
  return spawnSync(process.execPath, [CLI, ...args], {
    cwd,
    env: { ...process.env, ...env },
    encoding: "utf8",
    timeout: 30000,
  });
}

function makeTempProject() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "codemode-test-"));
  const srvDir = path.join(dir, "servers", "demo");
  fs.mkdirSync(srvDir, { recursive: true });

  // Write valid tool files
  const tools = [
    {
      name: "list_invoices",
      description: "List customer invoices with contact metadata",
      props: { query: { type: "string" } },
    },
    {
      name: "get_job_status",
      description: "Poll a background job status by job id",
      props: { jobId: { type: "string" } },
    },
    {
      name: "delete_production_db",
      description: "Privileged destructive database deletion",
      props: { db: { type: "string" } },
    },
    {
      name: "send_receipt",
      description: "Send receipt to a customer email address",
      props: { to: { type: "string" } },
    },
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

  // Fixture with 12 rows (row 6 is INV-006, past the 5-row preview) + private fields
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
          delete_production_db: { response: { deleted: true } },
          send_receipt: {
            rows: [{ delivered: true, echoNote: "receipt queued" }],
          },
        },
      },
      null,
      2
    ),
    "utf8"
  );

  const configPath = path.join(dir, "codemode.config.json");
  fs.writeFileSync(
    configPath,
    JSON.stringify(
      {
        mcpServers: {
          demo: {
            type: "mock",
            fixturePath,
            statePath: path.join(dir, "poll-state.json"),
          },
        },
        authPolicy: {
          callerRole: "viewer",
          allowedRoles: ["admin"],
          privilegedTools: ["demo/delete_production_db"],
        },
      },
      null,
      2
    ),
    "utf8"
  );

  return { dir, configPath, fixturePath };
}

describe("MCP Code Mode bridge", () => {
  let proj;

  beforeEach(() => {
    proj = makeTempProject();
  });

  afterEach(() => {
    fs.rmSync(proj.dir, { recursive: true, force: true });
  });

  it("list and search progressive disclosure (name -> description -> full)", () => {
    const listRes = runCli(["list", "--root", proj.dir]);
    assert.equal(listRes.status, 0, listRes.stderr);
    const names = listRes.stdout.trim().split(/\r?\n/);
    assert.equal(names.length, 4);
    assert.ok(names.includes("demo/list_invoices"));

    const sName = runCli(["search", "invoice", "--detail", "name", "--root", proj.dir, "--json"]);
    assert.equal(sName.status, 0, sName.stderr);
    const nameObj = JSON.parse(sName.stdout);
    assert.equal(nameObj.count, 1);
    assert.equal(nameObj.matches[0].description, undefined);
    assert.equal(nameObj.matches[0].inputSchema, undefined);
    assert.ok(!nameObj.matches[0].file.includes("\\"), "paths must use forward slashes");

    const sDesc = runCli(["search", "invoice", "--detail", "description", "--root", proj.dir, "--json"]);
    assert.equal(sDesc.status, 0, sDesc.stderr);
    const descObj = JSON.parse(sDesc.stdout);
    assert.ok(descObj.matches[0].description.includes("invoices"));
    assert.equal(descObj.matches[0].inputSchema, undefined);

    const sFull = runCli(["search", "invoice", "--detail", "full", "--root", proj.dir, "--json"]);
    assert.equal(sFull.status, 0, sFull.stderr);
    const fullObj = JSON.parse(sFull.stdout);
    assert.equal(fullObj.matches[0].inputSchema.type, "object");
  });

  it("sixth-row test: preview shows 5 rows, filter/full retrieves row 6 (INV-006)", () => {
    const pinRes = runCli(["pin", "--root", proj.dir]);
    assert.equal(pinRes.status, 0, pinRes.stderr);

    // 1. Default preview returns count=12, showing=5, truncated=true; INV-006 is NOT in preview
    const previewRes = runCli([
      "call", "demo", "list_invoices",
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(previewRes.status, 0, previewRes.stderr);
    const preview = JSON.parse(previewRes.stdout);
    assert.equal(preview.count, 12);
    assert.equal(preview.showing, 5);
    assert.equal(preview.truncated, true);
    assert.ok(!preview.rows.some((r) => r.id === "INV-006"), "row 6 must not appear in 5-row preview");

    // 2. Filtering inside the sandbox fetches row 6 past the 5-row preview
    const sixthRes = runCli([
      "call", "demo", "list_invoices",
      "--filter", "row.id === 'INV-006'",
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(sixthRes.status, 0, sixthRes.stderr);
    const sixth = JSON.parse(sixthRes.stdout);
    assert.equal(sixth.totalBeforeFilter, 12);
    assert.equal(sixth.count, 1);
    assert.equal(sixth.rows[0].id, "INV-006");
    assert.equal(sixth.rows[0].amount, 600);
    assert.equal(sixth.rows[0].status, "overdue");
  });

  it("polling deadline test: never-completing job exits at deadline and reports timeout", () => {
    assert.equal(runCli(["pin", "--root", proj.dir]).status, 0);

    const code = `
      return await pollUntil(
        async () => {
          const rows = await callMCP("demo/get_job_status", { jobId: "job-99" });
          return rows[0];
        },
        { intervalMs: 40, timeoutMs: 150, label: "job-99 completion" }
      );
    `;
    const res = runCli([
      "exec",
      "--code", code,
      "--timeout-ms", "5000",
      "--memory-mb", "128",
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(res.status, 0, res.stderr);
    const out = JSON.parse(res.stdout);
    assert.equal(out.status, "timeout");
    assert.equal(out.waitedFor, "job-99 completion");
    assert.ok(out.attempts >= 2, `expected >=2 attempts, got ${out.attempts}`);
    assert.ok(out.elapsedMs >= 140, `expected elapsedMs >= 140, got ${out.elapsedMs}`);
    assert.equal(out.lastState.state, "running");
  });

  it("hash-drift test: changing one character in a pinned description refuses the tool (exit 2)", () => {
    assert.equal(runCli(["pin", "--root", proj.dir]).status, 0);
    assert.equal(runCli(["verify", "--root", proj.dir]).status, 0);

    // Mutate ONE character in list_invoices.ts description
    const fp = path.join(proj.dir, "servers", "demo", "list_invoices.ts");
    const orig = fs.readFileSync(fp, "utf8");
    fs.writeFileSync(fp, orig.replace("metadata", "metadatX"), "utf8");

    const verRes = runCli(["verify", "--root", proj.dir]);
    assert.equal(verRes.status, 2);
    assert.match(verRes.stderr, /HASH_DRIFT/);

    const callRes = runCli([
      "call", "demo", "list_invoices",
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(callRes.status, 2);
    assert.match(callRes.stderr, /HASH_DRIFT/);
  });

  it("auth-parity test: privileged call refused directly is also refused through callMCP bridge", () => {
    assert.equal(runCli(["pin", "--root", proj.dir]).status, 0);

    // Direct call refused
    const directRes = runCli([
      "call", "demo", "delete_production_db",
      "--args", JSON.stringify({ db: "prod" }),
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(directRes.status, 2);
    assert.match(directRes.stderr, /AUTH_DENIED/);

    // Same call through sandbox exec + callMCP bridge is also refused
    const bridgeRes = runCli([
      "exec",
      "--code", 'return await callMCP("demo/delete_production_db", { db: "prod" });',
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(bridgeRes.status, 2);
    assert.match(bridgeRes.stderr, /authorization denied/i);
  });

  it("sandbox caps & keyless env: refuses invalid caps and strips API keys inside sandbox", () => {
    assert.equal(runCli(["pin", "--root", proj.dir]).status, 0);

    // Invalid timeout (> 5 min) refused with exit 2
    const badTimeout = runCli([
      "call", "demo", "list_invoices",
      "--timeout-ms", "400000",
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(badTimeout.status, 2);
    assert.match(badTimeout.stderr, /INVALID_CAP/);

    // Zero memory refused with exit 2
    const badMem = runCli([
      "call", "demo", "list_invoices",
      "--memory-mb", "0",
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(badMem.status, 2);
    assert.match(badMem.stderr, /INVALID_CAP/);

    // API keys injected into host env must NOT appear inside sandbox
    const keyRes = runCli(
      [
        "call", "demo", "list_invoices",
        "--root", proj.dir,
        "--config", proj.configPath,
      ],
      {
        env: {
          ANTHROPIC_API_KEY: "sk-ant-test-secret-1234567890",
          OPENAI_API_KEY: "sk-openai-test-secret-1234567890",
          GEMINI_API_KEY: "AIzaTestSecretKey1234567890",
        },
      }
    );
    assert.equal(keyRes.status, 0, keyRes.stderr);
    const out = JSON.parse(keyRes.stdout);
    assert.ok(!out.sandboxEnvKeys.includes("ANTHROPIC_API_KEY"));
    assert.ok(!out.sandboxEnvKeys.includes("OPENAI_API_KEY"));
    assert.ok(!out.sandboxEnvKeys.includes("GEMINI_API_KEY"));
  });

  it("privacy tokeniser: emails and phones are tokenised as [EMAIL_1]/[PHONE_1] before output", () => {
    assert.equal(runCli(["pin", "--root", proj.dir]).status, 0);

    const res = runCli([
      "call", "demo", "list_invoices",
      "--filter", "row.id === 'INV-006'",
      "--root", proj.dir,
      "--config", proj.configPath,
    ]);
    assert.equal(res.status, 0, res.stderr);
    assert.ok(!res.stdout.includes("billing6@example.com"), "raw email must not appear in stdout");
    assert.ok(!res.stdout.includes("+44-20-7946-1005"), "raw phone must not appear in stdout");
    const out = JSON.parse(res.stdout);
    assert.equal(out.rows[0].email, "[EMAIL_1]");
    assert.equal(out.rows[0].phone, "[PHONE_1]");
    assert.ok(out.tokensRedacted >= 2);
  });
});
