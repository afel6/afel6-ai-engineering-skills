# Adapting these skills to another agent

The skills are plain Markdown in the open Agent Skills format: each skill
is a folder whose `SKILL.md` starts with YAML frontmatter (`name`, equal to
the folder name, and `description`, which says when to use the skill and
when not to) followed by a Markdown body. A skill folder copies across
agents and only the install path changes. What
changes between agents is where the standing instructions live, where skills
are installed, and how deterministic hooks are registered. This guide maps
the four Claude Code conventions the repo uses to their equivalents in
Codex, Cursor, Copilot, and Gemini CLI. Where an equivalent does not exist,
it says so instead of inventing one.

The mappings below were checked against each agent's public documentation
in December 2026. Agent behaviour changes fast — if a path below stops
working, the agent's own docs decide, not this guide.

## The map

| Claude Code convention | Codex | Cursor | Copilot | Gemini CLI |
| --- | --- | --- | --- | --- |
| `CLAUDE.md` — project instructions, read every session | `AGENTS.md` at the repo root (`~/.codex/AGENTS.md` for personal rules); nested `AGENTS.md` files are read too. Keep it short: Codex caps it at 32 KiB by default. | `AGENTS.md` at the repo root, read automatically by the IDE; standing rules go in `.cursor/rules/*.mdc` | `.github/copilot-instructions.md` for repo-wide instructions; modern Copilot surfaces also read `AGENTS.md` | `GEMINI.md` in the project (`~/.gemini/GEMINI.md` for personal rules); `context.fileName` in settings can also list `AGENTS.md` |
| Skills folder — `~/.claude/skills/<name>/SKILL.md` | `.agents/skills/<name>/SKILL.md` in the project; `~/.codex/skills/<name>` for personal skills | `.cursor/skills/<name>/SKILL.md` in the project (`~/.cursor/skills/` personal); Cursor also discovers `.claude/skills/` | `.github/skills/<name>/SKILL.md` in the project (Copilot also reads `.claude/skills/` and `.agents/skills/`); `~/.copilot/skills/` personal | `~/.gemini/skills/<name>/SKILL.md` personal; `.gemini/skills/` in the project |
| `PreToolUse` hooks — a script that can block a tool call | Lifecycle hooks in `.codex/hooks.json`; the events exist but are named differently, so re-register the hook rather than copying the Claude Code config | Hooks in `.cursor/hooks.json` (IDE 1.7 and later). The Cursor CLI agent has no hooks — a rule that must hold there needs a different enforcement | Hooks in `.github/hooks/*.json`, including a `preToolUse` event. Hooks are in preview and may be disabled by enterprise policy | Hooks in `settings.json`, including `BeforeTool`, with a broader event set than Claude Code's (`BeforeAgent`, `BeforeModel`, `AfterTool`, and others) |

## Installing with install.py

`python install.py` (`python3` on macOS and Linux, or `bash install.sh`)
has four targets: `--agent claude` (`~/.claude/skills`), `--agent muse`
(`~/workspace/custom-skills`), `--agent cursor` (`.cursor/skills` in the
folder you run it from) and `--target DIR` for any other folder. A
`--target` folder is created only when its parent exists. Off a terminal,
pass `--skills all` or a comma-separated list. For other agents, give the
folder your agent reads:

- Codex, project skills: `--target <project>/.agents/skills`.
- Copilot, project skills: `--target <project>/.github/skills`.
- Gemini CLI, project skills: `--target <project>/.gemini/skills`.

Each installed skill carries the scripts and examples its Markdown calls,
at the same relative paths, so it works without the repo beside it.

### Muse

The Muse-only "Available connectors" blocks (`muse.connector_search`,
`muse.skill_search`) are no longer in any `SKILL.md`, since no other agent
can run them. Each skill keeps its `skill.yaml` for Muse, with the same
`name` and `description` as the `SKILL.md` frontmatter. Install with
`--agent muse`.

## What does not port

- Claude Code's permission model in `settings.json` has no exact equivalent
  anywhere else. Each agent has its own approvals and sandbox settings —
  configure those in the agent itself, and do not assume a Claude Code
  permission setting carried over.
- Cursor's CLI agent has no hooks, so a deny hook that must hold in every
  run cannot be enforced there. Use the IDE, or enforce the rule some other
  way (a check script in CI, for example).
- Copilot hooks are in preview. Do not build a safety case on them until
  they are generally available in your environment.
- Skills call their bundled scripts as
  `python "${CLAUDE_SKILL_DIR}/scripts/<file>.py"`. Claude Code fills in
  `${CLAUDE_SKILL_DIR}` with the installed skill's folder; in another agent,
  read it as that folder (for example `.agents/skills/rag-quality`).
- The settings.json hook in agent-harness-safety names the guard by its
  absolute installed path, because settings.json cannot expand
  `${CLAUDE_SKILL_DIR}`. Re-register it in your agent's own hook format.
- The skills themselves stay as written. Eight skill folders name Claude
  Code (agent-frameworks, agent-harness-audit, agent-harness-safety,
  evals-and-testing, harness-prompt, mcp-code-mode,
  unhobbling-agent-harnesses, vibecode-security) and three reference
  `CLAUDE.md` (agent-harness-audit, harness-prompt,
  unhobbling-agent-harnesses). Read those mentions through this guide
  instead of rewriting the skills.
- Many descriptions end with "Not for ..." and name a skill from another
  Claude Code plugin or skill set for the near-miss case, for example
  `ecc:security-review`, `engineering:incident-response`, `claude-api`,
  `langfuse` or `qdrant:*`. Your agent may not have those skills; the
  pointer still says which kind of job belongs elsewhere.

## The rule that stays the same everywhere

Wherever the instructions live, keep them short and worth reading: a
standing rule goes in the instructions file only when it is in project
scope and likely to recur, and a rule that must hold every time is enforced
with a hook or a script, never with a sentence in a prompt. A new rule is
proposed to the user and added only on their yes. That is the harness-prompt
permanence test and the agent-harness-audit rule, and neither depends on
which agent runs them.
