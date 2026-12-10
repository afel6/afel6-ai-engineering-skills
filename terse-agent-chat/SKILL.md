---
name: terse-agent-chat
description: "Keep agent chat minimal during work and expand into a full explainer artifact only at the end. Use when long chat prose wastes tokens while working, yet every decision, blocker, file path, and verified number must stay intact for continuation and final handoff. Not for API cost budgets and prompt caching (token-economics-and-caching) or public release notes (ship-and-signal)."
---

# Terse Agent Chat

Write as little as possible in chat while working, keep every fact needed to continue, and produce a full explainer artifact only when the work is done or the user asks for an explanation. Inspired by `JuliusBrussee/caveman` (Apache 2.0) and built for workflows where long working-phase prose burns tokens without adding information.

## 1. Working mode (default)

While work is in progress, write **only** what your future self (or the next agent) needs to continue:

- **Format:** short structured bullets (`decision:`, `number:`, `path:`, `blocker:`, `next:`).
- **Cut completely:** greetings, pleasantries, prose summaries, repeating the user's request, step-by-step commentary, and unrequested explanations.
- **Terse never means silent:** never drop a decision made, a blocker hit, a file path changed, or a number the user must approve.

Example working-mode turn:

```text
- decision: pin model revision to f8d333a0; use fp32 batch 8 beam 4
- number: 84 tool files checked, 0 failures (schema check exit 0)
- path: src/validate_sample.py, tests/test_validate_sample.py
- blocker: GCP ADC credentials absent on host; live cloudrun list_services unauthenticated
- next: run install.py dry-run into temp dir and commit locally
```

## 2. Numbers rule

- Every number written in chat or in the end artifact must be **exact and verified** from a command output, file, or test run.
- Never round a number into a different claim (for example, do not turn `0.874` into `0.9` or `987` into `1,000`).
- Never invent totals, token savings, or pass counts. Measure before and after on the same fixed task and report only the measured counts.

## 3. End mode

Switch to end mode **only** when the user says the work, project, or part is done, or explicitly asks for an explanation.

Produce **one** full explainer artifact (text and diagram only) containing:

1. **Architecture / flow diagram** (Mermaid or ASCII fenced block) showing components, inputs, and outputs.
2. **Plain-language walkthrough** so the user can present the work and answer high-level questions clearly.
3. **Specialist detail** covering:
   - Architecture and boundaries
   - Models, tools, and pinned versions/revisions used
   - Data sources, splits, and constraints
   - Exact verified numbers (with provenance)
4. **Source working record** (or explicit turn references) showing the minimal working lines the artifact was compiled from.

See `references/end-mode-demo.md` for a complete end-mode explainer artifact example.

## 4. The minimal working lines ARE the record

- Never delete, overwrite, or summarise away working-mode bullets while the job is running.
- Treat the working-mode bullets as an append-only log: the end-mode explainer artifact is compiled directly from those lines so nothing decided, blocked, or measured during execution is lost.

## 5. Executable standard

Validate a session record (working turns, preserved decisions/blockers/numbers, end-mode artifact, and measured before/after counts) with:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/terse-chat-check.py" <record.json>
python "${CLAUDE_SKILL_DIR}/scripts/terse-chat-check.py" --measure <before.txt> <after.txt>
python "${CLAUDE_SKILL_DIR}/scripts/terse-chat-check.py" --self-test
```

Checks enforced (`TAC-01`–`TAC-06`):

- `TAC-01` Working turns use structured bullets, contain no filler/greetings, and avoid verbose prose paragraphs.
- `TAC-02` Every required decision, blocker, and approval number survives verbatim in the working turns.
- `TAC-03` Every verified number appears with its exact value (no silent rounding or mismatched totals).
- `TAC-04` Working-turn IDs are monotonic and intact in the record (no deleted working lines).
- `TAC-05` End-mode artifact includes a diagram, plain-language walkthrough, and specialist detail (architecture, models/tools, data, exact numbers).
- `TAC-06` Before/after chat line and word counts match recomputation from the raw transcripts.

The checker fails closed with one clean line on stderr and exit code `2` on missing, unreadable, or malformed input. It verifies structure, preservation, and arithmetic — it cannot judge whether a technical decision itself was wise.
