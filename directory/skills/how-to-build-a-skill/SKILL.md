---
name: how-to-build-a-skill
description: "Use before creating, changing or reviewing a SKILL.md. Gives a self-contained manual standard for clear scope, evidence, safe examples, tests, documentation and packaging. Not for auditing an agent harness."
---

# How to Build a Skill

Use this manual standard for every new or changed skill. Review the skill as a reader would use it; do not treat a checklist or a successful tool run as proof that its claims are true.

## 1. Define the skill

- State when to use the skill and what it does. Keep its description specific enough to distinguish it from neighbouring skills.
- Give it one coherent task and identify adjacent tasks it does not cover. Keep instructions in `SKILL.md`; move substantial reference material into files beside it.
- Make every instruction actionable. Define the input, the expected output and what to do when evidence is missing or a step fails.
- Check that the frontmatter is valid, closed, and uses the same skill name as its containing folder. Keep the description concise and consistent anywhere it is repeated.

## 2. Verify evidence and claims

- For each factual claim, record the source and verify that the source supports the exact wording. Distinguish a primary source, a measured result, a vendor claim, and an illustrative example.
- Put the source type next to every percentage, multiple, token count, cost or benchmark presented as a result. A measured result names the command or method that produced it.
- Check `references/forbidden-figures.md` before using a restricted or disallowed figure. Preserve its stated caveats; do not turn one worked example into an expected saving.
- Do not invent a citation, link, licence, result or verification status. Remove a claim if you cannot substantiate it.
- Prefer mechanisms and qualitative conclusions to unverified numbers. Never imply that a result from one task or model will hold for another.

## 3. Build and verify in small steps

1. Write a failing example for each behavior the skill will enforce or recommend, then write a passing example. Keep the observed failure and success evidence.
2. Implement the smallest change that satisfies those cases. Use the project's existing tools and libraries.
3. If the skill includes code, test missing, empty, malformed and unreadable inputs as appropriate. Confirm errors are clear, non-zero where needed, and do not expose secrets.
4. Add a regression test for every bug fix. Check that the documentation, examples, defaults and actual behavior agree.
5. Inspect text handling with non-ASCII names and content. Use explicit encodings and platform-neutral temporary paths; do not assume a Unix-only shell or executable is available.
6. Review every command and code example for destructive effects, secret exposure, untrusted input, network access and whether it is safe to copy and run.
7. Test the skill from a clean installation or copy containing only the files it is meant to ship. Verify every relative link and named file exists in that copy.
8. Run the relevant tests and checks, record what ran, and state what did not run. Do not report a simulated or partial check as a full pass.

## 4. Package and attribute

- Include every required reference file with the skill. Link to it using a relative path, then verify the link resolves from the installed copy.
- Do not rely on repository scripts, hooks, tests, source catalogs, settings or runtime state unless the user is explicitly working in that repository and the skill clearly says so.
- Name third-party code, packages and external repositories only when needed. Verify the licence and attribution requirements before recommending, installing or copying them.
- Keep any source notes and test evidence with the project that owns them; do not claim those artifacts are included in a standalone skill when they are not.

## 5. Evidence-type rule

- A percentage, multiple or token count is quoted only with its source type on the same line: independent, provider self-eval, vendor claim or simulation.
- A figure on the forbidden list is never used. A restricted figure is used only with the caveat listed there.
- A number measured by the skill names the command or method that produced it. Without a run, do not report the number.

## 6. Token rules

1. Use targeted reads: search, line ranges or lookups instead of a full snapshot or whole-file read. One page cost 43,445 tokens as a snapshot against 340 with a targeted find (independent measurement, one example).
2. Prefer minimal diffs to whole-file output. Aider's own benchmark saw unified diffs raise GPT-4 Turbo from 20% to 61% and cut lazy comments from 12 to 4 (vendor self-eval).
3. Terseness is for chat only; code, commands and errors stay verbatim. JetBrains reports 8.5% fewer output tokens for forced terse chat (independent, paired A/B); claim no more than that.
4. Offload bulky output to disk and cite its path or address in chat (Manus pattern, no figure).
5. Hand off with typed fields that name files and hold only what changed (Factory's pattern, no figure).
6. Have sub-agents and scripts return filtered aggregates or one line. Anthropic reports a 37% token cut for programmatic tool calling (provider self-eval): the provider's figure, not a skill saving.
7. Keep exact stack traces and failing paths verbatim; collapse passing output to a count.
8. Chain-of-Draft brevity is for final chat bullets only, never for reasoning and never for the user's words.
9. Write an end explainer only when the user asks for a deliverable. Manus reports input to output of about 100:1 for its own agent (vendor claim).
10. Keep the cache intact where the skill controls it: append-only history, a stable prefix, volatile data last.
11. Observation masking (about 50% lower cost; JetBrains, arXiv:2508.21433, independent) and context editing (84%; Anthropic, provider self-eval) are harness and provider features, never a skill's achievement.

## 7. Manual review limits

- A reviewer must open and assess sources; a link or a cited title alone does not prove a claim.
- Search can miss paraphrases, rounded figures, numbers split across lines, and claims that omit the subject. Read the surrounding text and headings.
- Static review cannot prove runtime behavior, installation, platform compatibility or safety. Run the skill in a clean environment and on each platform you claim to support.
- A test that names a script does not prove that it tests the behavior. Inspect its assertions and confirm it fails when the regression is reintroduced.
- A clean report is not evidence that omitted files, scripts or external behavior were checked. State the scope and limitations of each review.
