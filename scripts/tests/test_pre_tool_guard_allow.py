"""Ordinary agent calls the pre-tool guard must let through (exit 0).

Every rule change in scripts/pre-tool-guard.py keeps this corpus green:
a guard that blocks everyday git, npm, test runs, file edits and fetches
to an allowlisted host gets switched off. Each call is judged by decide(),
whose allow is the hook's exit 0.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guard_helpers import claude, gemini, guard  # noqa: E402

ALLOWED = frozenset({"allowed.example"})

BASH = (
    "git status", "git log --oneline -20", "git diff HEAD~1 -- scripts/",
    "git add -A && git commit -m \"fix: handle empty input\"",
    "git commit -m \"$(cat <<'EOF'\nfix: don't crash when \"name\" is empty\n\nCloses #12\nEOF\n)\"",
    "git commit -m \"docs: say why '>' needs quotes\"", "git grep -n \"rm -rf\" -- docs/",
    "npm install", "npm test -- --watch=false", "npm run build 2>&1 | tail -20",
    "pytest -q tests/ 2>&1 | tail -5", "python -m unittest discover -s scripts/tests -p \"test_*.py\"",
    "ls -la", "cat README.md", "cat .env.example", "diff .env.example .env.sample",
    "rm -r build", "rm -f dist/app.js", "find . -name '*.py' | xargs grep foo",
    "find . | xargs grep -l bash", "git ls-files | xargs wc -l",
    "curl -fsSL https://allowed.example/install.json -o install.json",
    "curl -sS https://allowed.example/api 2>/dev/null | jq .", "wget -q https://allowed.example/file.tar.gz",
    "mkdir -p src/components && touch src/components/index.ts", "echo \"node_modules\" >> .gitignore",
    "echo .env >> .gitignore", "export NODE_ENV=production && npm run build", "NODE_ENV=test npm test",
    "cd src && ls", "for f in *.md; do wc -l \"$f\"; done", "if [ -f package.json ]; then npm ci; fi",
    "docker build -t app:dev .", "tar -czf release.tar.gz dist/", "bash -c 'rm -r build'",
    "sh -c \"npm test && npm run lint\"", "echo 'ls -la' | sh", "printf '%s\\n' b a c | sort",
    "python -c \"print(1 + 1)\"", "node -e \"console.log(process.version)\"", "echo \"a > b\"",
    "sed -i 's/foo/bar/g' src/app.py", "jq '.scripts' package.json", "command -v python3",
    "time npm test", "xargs -n1 echo < files.txt", "cat <<'EOF' > notes.txt\nit's fine\nEOF",
    "\"$PYTHON\" -m pytest -q 'tests/test_app.py'", "eval \"$(ssh-agent -s)\"",
    "source .venv/bin/activate && pytest", ". ./scripts/setup.sh", "echo {a..c}",
    "mv old.txt new.txt", "npx prettier --write \"src/**/*.{ts,tsx}\"", "ruff check . --fix",
    "go test ./...", "cargo build --release", "ls # list files, don't recurse",
    "npm test > test.log 2>&1", "diff <(sort a.txt) <(sort b.txt)",
    "find . -name '*.md' -exec grep -l \"don't panic\" {} +", "timeout 60 npx jest -t \"doesn't crash\"",
    "gh pr create --title \"Add login\" --body \"$(cat <<'EOF'\n## Summary\n- it's done\nEOF\n)\"",
    "python - <<'EOF'\nprint(\"it's\")\nEOF", "awk '{print $1}' access.log | sort | uniq -c",
    "for f in $(git ls-files '*.py'); do echo \"$f\"; done", "docker run --rm -v \"$(pwd)\":/app node:20 npm test",
    "case \"$1\" in start) npm start;; *) echo usage;; esac", "case \"$1\" in start) npm start;; c*) echo clean;; esac", "[[ \"$x\" == *\"y\"* ]] && echo yes",
    "kill $(lsof -t -i:3000)", "export PATH=\"$HOME/.local/bin:$PATH\"", "echo $((1 + 2))",
    "jq -r '.items[] | select(.name == \"x\") | .id' data.json", "test -f x || echo 'missing file'",
    "git log --format='%H %s' | head -5", "echo \"It's a \\\"test\\\"\"",
)

POWERSHELL = (
    "Get-ChildItem -Recurse -Filter *.ps1", "Remove-Item file.txt", "Remove-Item .\\build\\out.log -Force",
    "cmd /c echo hi", "bash -c 'rm -r build'", "Get-Content README.md | Select-Object -First 20",
    "& \"C:\\Program Files\\Git\\bin\\git.exe\" status", "$env:NODE_ENV = \"test\"; npm test",
    "Invoke-WebRequest -Uri https://allowed.example/file.zip -OutFile file.zip",
    "Write-Output \"a > b\"", "New-Item -ItemType Directory -Force build | Out-Null",
    "python -m pytest -q", ". .\\scripts\\setup.ps1", "Get-Process | Where-Object { $_.CPU -gt 100 }",
    "$count = (Get-ChildItem src).Count; Write-Output \"$count files\"",
    "Get-ChildItem -Path . -Filter *.log | Remove-Item", "& npm run build", ". $PROFILE",
    "git commit -m \"it's done\"",
)

TOOLS = (
    ("Read", {"file_path": "README.md"}), ("Read", {"file_path": ".env.example"}),
    ("Write", {"file_path": "src/app.py", "content": "print('hi')\n"}),
    ("Edit", {"file_path": "src/app.py", "old_string": "hi", "new_string": "hello"}),
    ("MultiEdit", {"file_path": "src/app.py", "edits": []}),
    ("NotebookEdit", {"notebook_path": "notes/eda.ipynb", "new_source": "x = 1"}),
    ("Grep", {"pattern": "TODO", "glob": "*.py"}), ("Grep", {"pattern": "rm -rf", "path": "docs"}),
    ("Glob", {"pattern": "**/*.ts"}), ("WebFetch", {"url": "https://allowed.example/docs", "prompt": "summary"}),
    ("mcp__docs__ask", {"question": "How do I drop a column in Postgres without locking the table?"}),
    ("mcp__db__query", {"query": "SELECT id, name FROM users WHERE active = 1"}),
    ("Monitor", {"command": "npm run dev", "description": "dev server"}),
    ("Monitor", {"command": "tail -f logs/app.log", "description": "app log"}),
    ("Monitor", {"ws": {"url": "wss://allowed.example/events"}, "description": "deploy events"}),
    ("mcp__filesystem__read_file", {"path": "README.md"}),
    ("mcp__desktop-commander__start_process", {"command": "npm test", "timeout_ms": 60000}),
    ("TodoWrite", {"todos": []}),
)

GEMINI = (
    ("run_shell_command", {"command": "git status"}), ("run_shell_command", {"command": "npm test"}),
    ("run_shell_command", {"command": "rm -r build"}), ("read_file", {"path": "README.md"}),
    ("write_file", {"file_path": "src/app.py", "content": "x = 1\n"}),
    ("grep_search", {"pattern": "TODO", "include": "*.js"}), ("glob", {"pattern": "**/*.py"}),
    ("list_directory", {"dir_path": "src"}), ("read_many_files", {"include": ["src/**/*.ts", "README.md"]}),
)


class AllowCorpusTest(unittest.TestCase):
    def assert_allowed(self, payload):
        result = guard.decide(payload, ALLOWED)
        self.assertEqual(result["decision"], "allow", (payload["tool_input"], result))

    def test_bash_commands(self):
        for command in BASH:
            with self.subTest(command=command):
                self.assert_allowed(claude("Bash", {"command": command}))

    def test_powershell_commands(self):
        for command in POWERSHELL:
            with self.subTest(command=command):
                self.assert_allowed(claude("PowerShell", {"command": command}))

    def test_other_claude_tools(self):
        for tool, tool_input in TOOLS:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assert_allowed(claude(tool, tool_input))

    def test_gemini_tools(self):
        for tool, tool_input in GEMINI:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assert_allowed(gemini(tool, tool_input))


if __name__ == "__main__":
    unittest.main()
