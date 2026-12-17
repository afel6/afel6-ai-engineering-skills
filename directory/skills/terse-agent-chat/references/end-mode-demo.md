# End-Mode Explainer Demo: Static Schema Gate Pipeline

This is a worked example of an **opt-in end-mode explainer artifact**, produced **only** because the user explicitly requested a deliverable/handoff (ordinary fix, build, and test tasks end with result + blocker only).

The project, dataset, source paths, run results and test counts below are hypothetical examples; none of their implementation files, tests or data are included in this bundle.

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

A project-owned pipeline could validate a 40-row diagnostic dataset before any downstream evaluation runs. Each row can be checked statically without executing untrusted code. If every row has a valid ID, required text fields and a source reference, the project's tool can write a SHA-256 manifest so downstream runs can prove the file did not change. If anything is missing or malformed, the tool should fail closed and report the problem without exposing sensitive data. This example describes an implementation a project would need to provide; it is not included in this bundle.

## Specialist Detail

- **Architecture:** A project could implement a single-pass Python static validator that reads UTF-8 JSONL line by line, computes canonical LF SHA-256 digests, and writes a manifest JSON. No network calls, no external packages, POSIX-normalised relative paths (`/`).
- **Models and tools:** An illustrative deterministic rule engine (no ML model); Python `3.13.1` standard library only (`argparse`, `hashlib`, `json`, `os`, `sys`), with project-owned `unittest` tests.
- **Data:** A hypothetical set of 40 synthetic diagnostic rows, UTF-8 encoded, with 0 missing IDs and 0 malformed JSON lines. The example dataset is not included.
- **Illustrative example counts (not run or verified in this bundle):**
  - Rows validated: `40` (`40/40` passed, `0` failed)
  - Unit tests: `18 passed` (`0` failed, `0` skipped)
  - Runtime: `0.142 s` wall-clock on local workstation
  - Manifest SHA-256 verified: `1` manifest file, `64`-hex digest match

## Preserved Working-Mode Record (Delta Handoff)

Compiled from append-only working turns `T1`–`T3` (kept intact, never deleted):

- `T1` — `Decisions: use stdlib-only Python validator; fail closed with exit 2` | `Files Modified: src/validate_sample.py` | `Next Step: run on 40-row fixture`
- `T2` — `number: 40/40 rows passed; runtime 0.142 s` | `Blockers: Windows backslash in path broke manifest key` | `Decisions: normalise all paths to POSIX /`
- `T3` — `number: 18 passed; 64-hex SHA-256 verified` | `Files Modified: tests/test_validate_sample.py` | `Next Step: user requested handoff deliverable -> emit opt-in end-mode explainer`
