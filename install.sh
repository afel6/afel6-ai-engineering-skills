#!/usr/bin/env bash
# Install afel6-ai-engineering-skills into the coding agent of your choice.
#
# Usage:
#   bash install.sh
#
# The script asks which agent you use and which skills you want, then copies
# the skill folders to the right place. It never overwrites an existing skill
# without asking first. Skills are plain Markdown, so you can also just copy
# a folder by hand if you prefer.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

SKILLS=(
  rag-quality
  rag-patterns
  structured-retrieval
  memory-as-model
  parametric-knowledge
  air-gapped-deployment
  agent-production
  token-economics-and-caching
  agent-harness-safety
  agent-control
  mcp-code-mode
  harness-design
  harness-anatomy
  loop-engineering
  harness-prompt
  evals-and-testing
  vibe-code-safety
  launch-security-checklist
  vibecode-security
  product-ai-architecture
  real-world-testing
  ship-and-signal
  deterministic-agent-harness
  system-design-fundamentals
  data-pipelines
  safe-deployment
  load-testing
  incident-response
  database-design
  agent-frameworks
  document-ingestion-and-ocr
  harness-profiles
  judge-calibration
  otel-genai-tracing
  prompt-compilation-and-post-training
)

echo "afel6-ai-engineering-skills — installer"
echo "----------------------------------------"
echo
echo "Using Codex, Cursor, Copilot or Gemini CLI instead? See docs/agent-adaptation.md for the equivalent paths."
echo
echo "Available skills:"
i=1
for skill in "${SKILLS[@]}"; do
  printf "  %2d) %s\n" "$i" "$skill"
  i=$((i + 1))
done
echo

# --- pick the agent ---
echo "Which coding agent do you use?"
echo "  1) Claude Code     -> ~/.claude/skills/"
echo "  2) Muse           -> ~/workspace/custom-skills/"
echo "  3) Cursor          -> .cursor/skills/ (in the current project)"
echo "  4) Copilot / other -> a folder you choose (default: ./skills/)"
printf "Choose 1-4 [1]: "
read -r agent_choice || true
agent_choice="${agent_choice:-1}"

case "$agent_choice" in
  1) target_dir="$HOME/.claude/skills" ;;
  2) target_dir="$HOME/workspace/custom-skills" ;;
  3) target_dir="$PWD/.cursor/skills" ;;
  4)
    printf "Install into which folder? [./skills]: "
    read -r custom_dir || true
    target_dir="${custom_dir:-$PWD/skills}"
    ;;
  *)
    echo "Unknown choice: $agent_choice" >&2
    exit 1
    ;;
esac

# --- pick the skills ---
echo
printf "Which skills? Type 'all', or numbers separated by spaces (e.g. 1 6 7) [all]: "
read -r skill_choice || true
skill_choice="${skill_choice:-all}"

selected=()
if [ "$skill_choice" = "all" ]; then
  selected=("${SKILLS[@]}")
else
  for n in $skill_choice; do
    if ! [[ "$n" =~ ^[0-9]+$ ]] || [ "$n" -lt 1 ] || [ "$n" -gt "${#SKILLS[@]}" ]; then
      echo "Skipping invalid choice: $n" >&2
      continue
    fi
    selected+=("${SKILLS[$((n - 1))]}")
  done
fi

if [ "${#selected[@]}" -eq 0 ]; then
  echo "Nothing selected. Nothing installed."
  exit 0
fi

# --- copy, asking before overwriting ---
mkdir -p "$target_dir"
installed=0
skipped=0
for skill in "${selected[@]}"; do
  src="$SCRIPT_DIR/$skill"
  dest="$target_dir/$skill"
  if [ ! -d "$src" ]; then
    echo "Warning: $skill not found in $SCRIPT_DIR, skipping." >&2
    skipped=$((skipped + 1))
    continue
  fi
  if [ -e "$dest" ]; then
    printf "'%s' already exists in %s. Overwrite? [y/N]: " "$skill" "$target_dir"
    read -r answer || true
    case "$answer" in
      y|Y|yes|YES)
        rm -rf "$dest"
        ;;
      *)
        echo "  Skipped $skill (already installed)."
        skipped=$((skipped + 1))
        continue
        ;;
    esac
  fi
  cp -r "$src" "$dest"
  echo "  Installed $skill -> $dest"
  installed=$((installed + 1))
done

echo
echo "Done: $installed skill(s) installed into $target_dir, $skipped skipped."
echo "Each skill lives in its own folder; the agent reads its SKILL.md."
