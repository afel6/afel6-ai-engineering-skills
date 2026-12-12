---
name: terse-agent-chat
description: "Keep agent chat terse during work, enforce targeted reads, minimal diffs, verbatim code/errors, and opt-in end explainers for deliverables only. Use when verbose chat, full-file dumps, or unrequested recaps waste context while decisions, blockers, file paths, and exact numbers must stay intact. Not for API cost budgets (token-economics-and-caching) or public release notes (ship-and-signal)."
---

# Terse Agent Chat

Cut avoidable context bloat during work without losing decisions, blockers, file paths, or exact numbers. Every token in this file is re-read on every turn, so rules stay compact. Every percentage below names its source type on the same line.

## 1. Working mode (default)

- **Chat-only terseness:** zero preamble, zero recap, result + blocker only. Use short structured bullets (`decision:`, `number:`, `path:`, `blocker:`, `next:`). Never compress, paraphrase, or abbreviate code, diffs, commands, or exact error strings. JetBrains reports `8.5%` fewer output tokens for forced Caveman (independent paired A/B, 86 tasks run, 82 clean pairs; a ceiling, not typical) with no detectable quality loss (`p = 0.82`); never claim more than `~8.5%` for chat terseness.
- **Targeted reads only:** use grep, line ranges, `find`/targeted element lookups, and slices of saved files. Never dump full snapshots or full files, and never re-read an unchanged file already in context. Independent measurement: a large-page snapshot cost `43,445` tokens vs `340` with `find` on the same page (both MCP and CLI).
- **Minimal diffs only:** emit surgical unified diffs or `str_replace` patches; never reprint unchanged lines or whole files. Aider's own 89-task Python refactoring benchmark (Dec 2023, vendor self-eval): unified diffs raised GPT-4 Turbo `20%` → `61%` and cut lazy elision comments `12` → `4` (June GPT-4: `26%` → `59%`).
- **Offload bulky outputs to disk:** write logs, pages, and large tool outputs to a file and cite the path or URL in chat instead of pasting them; re-read only the slice needed (Manus filesystem-as-context pattern, qualitative production guidance).
- **Exact errors in; passing logs out:** keep failing file paths, exact stack traces/error text, and failing test names verbatim; collapse passing tests to `N passed` (Manus "keep the wrong stuff in" rule, qualitative).
- **Filtered sub-agent & script returns:** sub-agents and scripts return filtered aggregates (counts, failing paths, the diff) or one line per check — never raw logs, full search hits, or passing output. Anthropic's own pattern (sub-agent isolation; Anthropic reports a `37%` token cut on complex research tasks via programmatic tool calling, provider self-eval: the provider's figure for its own feature, not a skill saving).
- **Chain-of-Draft brevity boundary:** `≤5`-word notes are allowed **only** in final chat summary bullets — never cap code reasoning, design decisions, or debugging thought, and never compress, paraphrase, or shorten the user's prompt. Chain-of-Draft (arXiv:2502.18600, independent) cut output tokens `68–92.4%` on math and logic tasks, `80%` on GSM8K at `91%` accuracy, with hand-written few-shot drafts only; zero-shot it is far worse.
- **Why not on code or prompts:** Multi-CoD (arXiv:2509.25243, independent) needed several ranked drafts to gain `+24.5 pp` on SWE-bench Verified; that is a reliability fix at extra compute cost, not a saving. LLMLingua compresses natural language up to `20×` (independent, the authors' paper) and is never applied to code or to the user's prompt.

## 2. Structured delta-only handoffs & exact numbers

- **Delta-only handoffs:** use fixed typed fields — `Files Modified`, `Decisions`, `Next Step`, `Blockers` — recording only what changed since the last handoff, with on-demand fetch of older turns rather than prose re-summaries. Factory.ai's own evaluation (vendor self-eval, >36,000 production messages) scored anchored structured summaries `3.70/5.0` vs `3.44` (Anthropic regenerative) and `3.35` (OpenAI opaque), with all three weak on artifact tracking (`2.19–2.45`), so files must be named explicitly.
- **Exact numbers & source labels:** every number must come verbatim from a command, file, or test run — never round (`0.874` ≠ `0.9`) or invent totals. Never quote a percentage without its source type on the same line (independent vs provider self-eval vs vendor claim).
- **Append-only working record:** never delete or overwrite earlier working-mode bullets.

## 3. Cache hygiene (what the skill can control)

- Keep history append-only (never edit earlier turns), keep the system prompt and tool list byte-identical across turns, put volatile metadata (such as timestamps) in the final user message rather than the prompt top, and use deterministic JSON key order in tool calls (Manus KV-cache guidance; Anthropic context-editing docs).
- Provider prompt-cache discounts (`50–97%`, provider pricing — not a skill saving) are a property of the harness and provider; this skill only protects the cache by not breaking the prefix.

## 4. Opt-in end explainer artifact (deliverables only)

- **Default:** do **not** emit an explainer or summary artifact. Ordinary fix, build, and test tasks end with result + blocker only. Input dominates `~100:1` (Manus's own figure for its agent, vendor claim, not independent) and `99%` of accumulated input is prior context (OSSA/Trae, independent measurement), so an automatic explainer adds output tokens for no measured benefit.
- **When to emit:** produce **one** text-and-diagram explainer artifact **only** when the user explicitly requests a deliverable (document, report, handoff, or explanation) or output meant for another reader.
- **Contents when requested:** (1) fenced architecture/flow diagram, (2) plain-language walkthrough, (3) specialist detail (architecture, models/tools with pinned versions, data/splits, exact verified numbers), and (4) preserved working-turn references (`T1`..`Tn`). See `references/end-mode-demo.md`.

## 5. What this skill does NOT claim

- Observation masking (cost roughly halved against the raw agent, about `53%`, at a solve rate that matches LLM summarisation; JetBrains, arXiv:2508.21433, independent) and context editing (`84%`, Anthropic provider self-eval) are harness/provider features that skill text cannot enable. Prefer harnesses that mask/compact, but never report those figures as savings achieved by this skill.

## 6. Executable standard

```bash
python "${CLAUDE_SKILL_DIR}/scripts/terse-chat-check.py" <record.json>
python "${CLAUDE_SKILL_DIR}/scripts/terse-chat-check.py" --measure <before.txt> <after.txt>
python "${CLAUDE_SKILL_DIR}/scripts/terse-chat-check.py" --self-test
```

Rules (`TAC-01`–`TAC-06`): `TAC-01` bulleted working turns without filler/prose (lines inside a fenced code block and a Python traceback are verbatim and not judged, so fence diffs, commands, and other stack traces); `TAC-02` required decisions/blockers/numbers preserved verbatim; `TAC-03` exact verified numbers (no rounding); `TAC-04` monotonic, intact working-turn IDs; `TAC-05` an explainer in any mode is opt-in (`deliverable_requested: true`) and in end mode complete (diagram, walkthrough, specialist detail); `TAC-06` measured before/after line and word counts match recomputation. Fails closed with one clean line on stderr and exit `2`.
