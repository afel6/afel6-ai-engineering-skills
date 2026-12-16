# End-Mode Explainer Demo: Static Schema Gate Pipeline

This is a worked example of an **opt-in end-mode explainer artifact**, produced **only** because the user explicitly requested a deliverable/handoff (ordinary fix, build, and test tasks end with result + blocker only).

## Architecture Diagram

```mermaid
flowchart LR
    A["Input JSONL (40 diagnostic rows)"] --> B["Static Validator (Python 3.13)"]
    B --> C{"Schema + Provenance Check"}
    C -- "Pass (exit 0)" --> D["Scored Manifest (SHA-256)"]
    C -- "Fail (exit 2)" --> E["Single-line stderr Error"]
    D --> F["CI Gate (18 unit tests)"]
```

## Plain-Language Walkthrough

This pipeline validates a 40-row diagnostic dataset before any downstream evaluation runs. Each row is checked statically without executing untrusted code. If every row has a valid ID, required text fields, and a source reference, the pipeline writes a SHA-256 manifest so downstream runs can prove the file did not change. If anything is missing or malformed, it fails closed with one stderr line and exit code `2`.

## Specialist Detail

- **Architecture:** Single-pass Python static validator reading UTF-8 JSONL line by line, computing canonical LF SHA-256 digests, and writing an immutable manifest JSON. No network calls, no external packages, POSIX-normalised relative paths (`/`).
- **Models and tools:** Deterministic rule engine (no ML model); Python `3.13.1` standard library only (`argparse`, `hashlib`, `json`, `os`, `sys`), tested with `unittest`.
- **Data:** 40 synthetic diagnostic rows (`data/diagnostics_sample.jsonl`), UTF-8 encoded, 0 missing IDs, 0 malformed JSON lines.
- **Exact verified numbers (local test run):**
  - Rows validated: `40` (`40/40` passed, `0` failed)
  - Unit tests: `18 passed` (`0` failed, `0` skipped)
  - Runtime: `0.142 s` wall-clock on local workstation
  - Manifest SHA-256 verified: `1` manifest file, `64`-hex digest match

## Preserved Working-Mode Record (Delta Handoff)

Compiled from append-only working turns `T1`–`T3` (kept intact, never deleted):

- `T1` — `Decisions: use stdlib-only Python validator; fail closed with exit 2` | `Files Modified: src/validate_sample.py` | `Next Step: run on 40-row fixture`
- `T2` — `number: 40/40 rows passed; runtime 0.142 s` | `Blockers: Windows backslash in path broke manifest key` | `Decisions: normalise all paths to POSIX /`
- `T3` — `number: 18 passed; 64-hex SHA-256 verified` | `Files Modified: tests/test_validate_sample.py` | `Next Step: user requested handoff deliverable -> emit opt-in end-mode explainer`
