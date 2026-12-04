/**
 * Standalone reference port of atomic_commit.py beside this file: the
 * atomic commit from the deterministic-agent-harness skill, with the
 * four crash and concurrency barriers the skill requires.
 *
 * Same protocol, same layout (live.json, pending.json,
 * snapshots/v{n}.json, changelog.jsonl), same crash hooks. Node's
 * single thread makes the in-process claim atomic by running the
 * check-and-reserve synchronously with no await between them; the
 * barrier test from the Python runner has no direct equivalent here
 * because two Node calls cannot interleave mid-function, so the
 * parallel-approval barrier is exercised by the Python runner, not
 * by this port. Durability here is a synchronous file write plus
 * fsync; a production store needs the same protocol against a real
 * database with real transactions.
 *
 * Run the demo with: node atomic_commit.ts
 */

import * as fs from "node:fs";
import * as path from "node:path";

export class SimulatedCrash extends Error {}
export class NeedsHuman extends Error {
  liveVersion: number;
  base: number;
  next: number;
  constructor(liveVersion: number, base: number, next: number) {
    super(
      `live version ${liveVersion} matches neither base ${base} nor new ${next}; human decision required`,
    );
    this.liveVersion = liveVersion;
    this.base = base;
    this.next = next;
  }
}
export class VersionClaimError extends Error {
  base: number;
  winner: string;
  constructor(base: number, winner: string) {
    super(`version claim failed: base version ${base} already claimed by ${winner}`);
    this.base = base;
    this.winner = winner;
  }
}

export interface Patch {
  path: string;
  value: unknown;
}
export interface PendingRecord {
  new_version: number;
  base: number;
  owner: string;
  patches: Patch[];
  explanation: string;
  state: Record<string, unknown>;
}

function writeDurable(file: string, text: string): void {
  const fd = fs.openSync(file, "w");
  try {
    fs.writeSync(fd, text);
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
}

function readJson<T>(file: string): T {
  return JSON.parse(fs.readFileSync(file, "utf-8")) as T;
}

function appendJsonl(file: string, entry: unknown): void {
  const fd = fs.openSync(file, "a");
  try {
    fs.writeSync(fd, JSON.stringify(entry) + "\n");
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
}

export class AtomicStore {
  private sessions = new Map<
    string,
    { base: number; patches: Patch[]; owner: string; explanation: string }
  >();
  private counter = 0;
  private root: string;

  constructor(root: string) {
    this.root = root;
    fs.mkdirSync(path.join(root, "snapshots"), { recursive: true });
    if (!fs.existsSync(this.livePath())) {
      writeDurable(
        this.livePath(),
        JSON.stringify({ version: 1, state: {}, high_water: 1 }),
      );
      writeDurable(
        this.snapshotPath(1),
        JSON.stringify({ version: 1, state: {} }),
      );
      fs.writeFileSync(this.changelogPath(), JSON.stringify({ event: "init", version: 1 }) + "\n");
    }
  }

  private livePath(): string {
    return path.join(this.root, "live.json");
  }
  private pendingPath(): string {
    return path.join(this.root, "pending.json");
  }
  private snapshotPath(version: number): string {
    return path.join(this.root, "snapshots", `v${version}.json`);
  }
  private changelogPath(): string {
    return path.join(this.root, "changelog.jsonl");
  }

  liveVersion(): number {
    return readJson<{ version: number }>(this.livePath()).version;
  }
  liveState(): Record<string, unknown> {
    return readJson<{ state: Record<string, unknown> }>(this.livePath()).state;
  }
  hasPending(): boolean {
    return fs.existsSync(this.pendingPath());
  }
  snapshotVersions(): number[] {
    return fs
      .readdirSync(path.join(this.root, "snapshots"))
      .filter((n) => /^v\d+\.json$/.test(n))
      .map((n) => parseInt(n.slice(1, -5), 10))
      .sort((a, b) => a - b);
  }
  changelog(): unknown[] {
    const file = this.changelogPath();
    if (!fs.existsSync(file)) return [];
    return fs
      .readFileSync(file, "utf-8")
      .split("\n")
      .filter((l) => l.trim() !== "")
      .map((l) => JSON.parse(l));
  }

  stage(patches: Patch[], baseVersion: number, owner: string, explanation: string): string {
    const live = readJson<{ version: number }>(this.livePath());
    if (live.version !== baseVersion) {
      throw new VersionClaimError(baseVersion, `live v${live.version}`);
    }
    this.counter += 1;
    const session = `sess-${this.counter}`;
    this.sessions.set(session, { base: baseVersion, patches, owner, explanation });
    return session;
  }

  approve(session: string, crashAfter?: "reservation" | "live"): number {
    const staged = this.sessions.get(session);
    if (staged === undefined) throw new Error(`unknown session ${session}`);
    const live = readJson<{ version: number; state: Record<string, unknown>; high_water: number }>(
      this.livePath(),
    );
    if (live.version !== staged.base) {
      appendJsonl(this.changelogPath(), {
        event: "failed_claim",
        base: staged.base,
        session,
        winner: `live v${live.version}`,
      });
      throw new VersionClaimError(staged.base, `live v${live.version}`);
    }
    const newVersion = live.high_water + 1;
    const newState = applyPatches(live.state, staged.patches);
    const pending: PendingRecord = {
      new_version: newVersion,
      base: staged.base,
      owner: staged.owner,
      patches: staged.patches,
      explanation: staged.explanation,
      state: newState,
    };
    writeDurable(this.pendingPath(), JSON.stringify(pending));
    if (crashAfter === "reservation") {
      throw new SimulatedCrash(`crashed after reservation, live still at base v${staged.base}`);
    }
    this.finishCommit(pending, crashAfter);
    this.sessions.delete(session);
    return newVersion;
  }

  private finishCommit(pending: PendingRecord, crashAfter?: "reservation" | "live"): void {
    const live = readJson<{ version: number }>(this.livePath());
    if (live.version === pending.base) {
      writeDurable(
        this.livePath(),
        JSON.stringify({ version: pending.new_version, state: pending.state, high_water: pending.new_version }),
      );
      if (crashAfter === "live") {
        throw new SimulatedCrash("crashed after live change, before snapshot");
      }
    } else if (live.version !== pending.new_version) {
      throw new NeedsHuman(live.version, pending.base, pending.new_version);
    }
    if (!fs.existsSync(this.snapshotPath(pending.new_version))) {
      writeDurable(
        this.snapshotPath(pending.new_version),
        JSON.stringify({ version: pending.new_version, state: pending.state }),
      );
    }
    if (
      !this.changelog().some(
        (e) =>
          typeof e === "object" &&
          e !== null &&
          (e as { event?: string; version?: number }).event === "commit" &&
          (e as { event?: string; version?: number }).version === pending.new_version,
      )
    ) {
      appendJsonl(this.changelogPath(), {
        event: "commit",
        version: pending.new_version,
        base: pending.base,
        owner: pending.owner,
        explanation: pending.explanation,
        patches: pending.patches,
      });
    }
    if (fs.existsSync(this.pendingPath())) fs.unlinkSync(this.pendingPath());
  }

  recover(): "recovered" | "nothing" {
    if (!fs.existsSync(this.pendingPath())) return "nothing";
    const pending = readJson<PendingRecord>(this.pendingPath());
    this.finishCommit(pending);
    return "recovered";
  }
}

function applyPatches(
  state: Record<string, unknown>,
  patches: Patch[],
): Record<string, unknown> {
  const next = JSON.parse(JSON.stringify(state)) as Record<string, unknown>;
  for (const patch of patches) {
    const parts = patch.path.split("/").filter((p) => p !== "");
    let node: Record<string, unknown> = next;
    for (const part of parts.slice(0, -1)) {
      if (typeof node[part] !== "object" || node[part] === null) node[part] = {};
      node = node[part] as Record<string, unknown>;
    }
    node[parts[parts.length - 1]] = patch.value;
  }
  return next;
}

// Demo: run with `node atomic_commit.ts` and expect four PASS lines.
if (import.meta.url === `file://${process.argv[1]}`) {
  const os = await import("node:os");
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "atomic-demo-"));
  const store = new AtomicStore(root);
  const session = store.stage([{ path: "/price", value: 58.5 }], 1, "demo", "demo commit");
  console.log("commit:", store.approve(session) === 2 ? "PASS" : "FAIL");
  console.log("live version:", store.liveVersion() === 2 ? "PASS" : "FAIL");
  console.log("snapshot:", store.snapshotVersions().join(",") === "1,2" ? "PASS" : "FAIL");
  console.log("no pending:", !store.hasPending() ? "PASS" : "FAIL");
}
