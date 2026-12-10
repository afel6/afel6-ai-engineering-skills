# End-Mode Explainer Demo: Static Schema Gate Pipeline

This is a worked example of an **end-mode explainer artifact** compiled from minimal working-mode lines once a small task finishes.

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

This small pipeline validates a 40-row diagnostic dataset before any downstream evaluation runs. Each row is checked statically without executing untrusted code. If every row has a valid ID, required text fields, and a source reference, the pipeline writes a SHA-256 manifest so downstream runs can prove the file did not change. If anything is missing or malformed, the pipeline stops immediately with one error line and exit code `2`.

## Specialist Detail

- **Architecture:** Single-pass Python static validator reading UTF-8 JSONL line by line, computing canonical LF SHA-256 digests, and writing an immutable manifest JSON. No network calls, no external packages, POSIX-normalised relative paths (`/`).
- **Models and tools:** No ML model invoked in the validation stage (deterministic rule engine); runtime is Python `3.13.1` standard library only (`argparse`, `hashlib`, `json`, `os`, `sys`), tested with `unittest`.
- **Data:** 40 synthetic diagnostic rows (`data/diagnostics_sample.jsonl`), UTF-8 encoded, 0 missing IDs, 0 malformed JSON lines.
- **Exact verified numbers:**
  - Rows validated: `40` (`40/40` passed, `0` failed)
  - Unit tests passed: `18/18` (`0` failures, `0` skipped)
  - Runtime: `0.142 s` wall-clock on local workstation
  - Manifest SHA-256 verified: `1` manifest file, `64`-hex digest match

## Preserved Working-Mode Record

Compiled from working turns `T1`–`T3` (kept intact, never deleted):

- `T1` — `decision: use stdlib-only Python validator; fail closed with exit 2` | `path: src/validate_sample.py` | `next: run on 40-row fixture`
- `T2` — `number: 40/40 rows passed; runtime 0.142 s` | `blocker: Windows backslash in path broke manifest key` | `decision: normalise all paths to POSIX /`
- `T3` — `number: 18/18 unit tests passed; 64-hex SHA-256 verified` | `path: tests/test_validate_sample.py` | `next: user marked task done -> emit end-mode explainer`
