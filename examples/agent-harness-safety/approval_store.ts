/**
 * Atomic approval store: single-use approvals bound to one actor, one
 * target, one action and one amount.
 *
 * TypeScript reference port of approval_store.py beside this file, same
 * logic, same method names. An approval is issued by a human for an
 * exact tuple (actor, target, action, amount) and is consumed at most
 * once: the check that the approval exists, is unused and matches the
 * tuple, and the marking of it as used happen in one synchronous step
 * with no await between them, so on Node's single thread two
 * simultaneous consumes of the same approval cannot both succeed.
 *
 * What this proves: in one process, a captured approval cannot be
 * replayed with a changed field, cannot be replayed unchanged a second
 * time, and cannot be honoured twice when two requests present it at
 * the same time.
 *
 * What it does not prove: durability across a crash (this store lives
 * in memory — restart it and the approvals are gone, so a production
 * store needs the same check-and-consume against durable storage),
 * that the human saw the right target before approving, or that the
 * downstream effect happened exactly once. It is a reference, not a
 * production store: no persistence, no expiry, no audit log of its own.
 *
 * In a multi-process or multi-worker deployment this in-memory store
 * is not enough on its own: the check-and-consume must run against
 * shared storage with an atomic compare-and-swap, or a single writer
 * must own the store. The Python version carries the same limit.
 *
 * Run the demo with: node approval_store.ts
 */

import { realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

export interface ApprovalRecord {
  actor: string;
  target: string;
  action: string;
  amount: number | string;
  used: boolean;
}

export class ApprovalStore {
  private approvals = new Map<string, ApprovalRecord>();
  private counter = 0;

  /** Record a new approval for the exact tuple. Returns its id. */
  issue(actor: string, target: string, action: string, amount: number | string): string {
    this.counter += 1;
    const id = `appr-${String(this.counter).padStart(6, "0")}-${Math.random().toString(16).slice(2, 10)}`;
    this.approvals.set(id, { actor, target, action, amount, used: false });
    return id;
  }

  /**
   * Atomically check and consume an approval. Returns true only on the
   * single honoured use. False when the id is unknown, when the
   * approval was already used, or when any one of actor, target, action
   * or amount differs from what was approved. A false never consumes
   * anything, so a refused attempt does not burn the approval.
   *
   * This body runs synchronously with no await between the check and
   * the mark, which is what makes the check-and-consume atomic on a
   * single Node thread. Never insert an await between them.
   */
  consume(id: string, actor: string, target: string, action: string, amount: number | string): boolean {
    const record = this.approvals.get(id);
    if (record === undefined) return false;
    if (record.used) return false;
    if (record.actor !== actor) return false;
    if (record.target !== target) return false;
    if (record.action !== action) return false;
    if (record.amount !== amount) return false;
    record.used = true;
    return true;
  }

  /** Return "unused", "used", or "unknown" for an approval id. */
  status(id: string): "unused" | "used" | "unknown" {
    const record = this.approvals.get(id);
    if (record === undefined) return "unknown";
    return record.used ? "used" : "unused";
  }
}

/**
 * True when this file is the script node was started with. The script
 * path is turned into a file URL before the comparison: a URL encodes
 * spaces and non-ASCII letters and has its own form on Windows, so
 * comparing it with the path as text fails from such a folder.
 */
function isMainModule(): boolean {
  const script = process.argv[1];
  if (script === undefined) return false;
  try {
    return import.meta.url === pathToFileURL(realpathSync(script)).href;
  } catch {
    return false;
  }
}

// Demo: run with `node approval_store.ts` and expect three lines.
if (isMainModule()) {
  const store = new ApprovalStore();
  const id = store.issue("agent-1", "order-123", "refund", 50);
  console.log("first use:", store.consume(id, "agent-1", "order-123", "refund", 50));
  console.log("replay:  ", store.consume(id, "agent-1", "order-123", "refund", 50));
  console.log("amount:  ", store.consume(id, "agent-1", "order-123", "refund", 500));
}
