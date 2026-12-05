# Adapting these skills to another agent

The skills are plain Markdown in the open Agent Skills format — a folder
with a `SKILL.md` (name and description frontmatter, Markdown body) — so a
skill folder copies across agents and only the install path changes. What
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

## Installing with install.sh

`install.sh` offers four targets: Claude Code (`~/.claude/skills/`), Muse
(`~/workspace/custom-skills/`), Cursor (`.cursor/skills/` in the current
project), and Copilot / other (a folder you choose). For the "other" choice,
pick the folder your agent reads:

- Codex, project skills: `.agents/skills/` in the project.
- Copilot, project skills: `.github/skills/` in the project.
- Gemini CLI, project skills: `.gemini/skills/` in the project.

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
- The skills themselves stay as written. Only four skills name Claude Code
  and only three reference `CLAUDE.md` — the rest name no vendor — so read
  those few mentions through this guide instead of rewriting the skills.

## The rule that stays the same everywhere

Wherever the instructions live, keep them short and worth reading: a
standing rule goes in the instructions file only when it is in project
scope and likely to recur, and a rule that must hold every time is enforced
with a hook or a script, never with a sentence in a prompt. That is the
harness-prompt permanence test and the agent-control rule, and neither
depends on which agent runs them.
