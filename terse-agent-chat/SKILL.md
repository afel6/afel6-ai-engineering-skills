---
name: terse-agent-chat
description: "Keep agent chat terse during work, enforce targeted reads, minimal diffs, verbatim code/errors, and opt-in end explainers for deliverables only. Use when verbose chat, full-file dumps, or unrequested recaps waste context while decisions, blockers, file paths, and exact numbers must stay intact. Not for API cost budgets (token-economics-and-caching) or public release notes (ship-and-signal)."
---

# Terse Agent Chat

Cut avoidable context bloat during work without losing decisions, blockers, file paths, or exact numbers. Every token in this file is re-read on every turn, so rules stay compact. Every percentage below names its source type on the same line.

## 1. Working mode (default)

- **Chat-only terseness:** zero preamble, zero recap, result + blocker only. Use short structured bullets (`decision:`, `number:`, `path:`, `blocker:`, `next:`, `result:`, `error:`). Never compress, paraphrase, or abbreviate code, diffs, commands, or exact error strings. JetBrains reports `8.5%` fewer output tokens for forced Caveman (independent paired A/B, 86 tasks run, 82 clean pairs; a ceiling, not typical) with no detectable quality loss (`p = 0.82`); never claim more than `~8.5%` for chat terseness.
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

The record is one JSON file; every field, every rule and what is left out is in `references/record-format.md`. Rules (`TAC-01`–`TAC-09`):

- `TAC-01` working turns are labelled bullets, at most `40` words and `3` sentences each, with no filler from the script's closed lists. Fenced blocks, unfenced unified diffs, Python tracebacks, `at`-frame stack traces, inline code, quoted text and paths are verbatim and never judged; fence any other stack-trace format.
- `TAC-02` required decisions, blockers and numbers (optionally errors, paths, tests) appear verbatim.
- `TAC-03` verified numbers appear exactly, not rounded and not after `~`/`about`/`roughly` (`0.874` beside `0.9`, or `212.7 ms` beside `213 ms`, is a warning: `--strict` fails it); a percentage beside a saving or gain word names its source type or how it was measured.
- `TAC-04` turn ids are `T<number>`, increasing with no gap; earlier turns are not deleted or overwritten when `previous_turns` is given.
- `TAC-05` an explainer in any mode needs `deliverable_requested: true`, there is one only, and it holds a fenced diagram, a walkthrough, and sections for architecture, models/tools with a pinned version, data and numbers.
- `TAC-06` before/after line and word counts are whole numbers and match recomputation.
- `TAC-07` (when `handoff` is given) the four typed fields only, files named as paths, no decision repeated from `previous_handoff`.
- `TAC-08` (when `reads` is given) every read is targeted and no unchanged file is read twice.
- `TAC-09` no verbatim block or sub-agent return over `50` lines, no more than `2` passing-test lines, no diff that reprints unchanged lines (more than `6` in a row).

The rest is not checked by the script, needs a human: paraphrased code, commands or errors that are not listed in `required_items`; numbers that are not listed in `verified_numbers`; filler outside the closed lists; the chat-terseness ceiling of section 1; the five-word note boundary and user-prompt compression; cache hygiene (section 3); harness or provider figures reported as skill savings (section 5); and whether the record itself is complete. Optional parts the record leaves out are named on the OK line as not checked.

Exit `0` no failing check, `1` a check failed (`--strict` also fails on warnings), `2` bad input or internal error: fails closed with one clean line on stderr.
