#!/usr/bin/env python3
"""Install the skills in this repo into a coding agent's skills folder.

Every installed skill is self-contained. Besides its own folder it carries
each repo file its Markdown names as ${CLAUDE_SKILL_DIR}/<path>, at the same
relative path, and the local modules those Python files load. Run with
--help for the options. Needs Python 3.10 or newer and nothing else.
"""
from __future__ import annotations

import argparse
import ast
import os
import platform
import re
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath

MIN_PYTHON = (3, 10)
REPO = Path(__file__).resolve().parent
SKILL_FILE = "SKILL.md"
SKIPPED_DIRS = {"__pycache__"}
# ${CLAUDE_SKILL_DIR}/<path>: the path ends at whitespace, a quote, a
# backtick or a bracket-like character. A "<" right after it marks a
# placeholder such as scripts/<file>.py, which names no real file.
REF_RE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/([^\s\"'`<>()\[\]{}|,;]+)(<?)")
REF_TRAILING = ".:"
AGENTS = (
    ("claude", "Claude Code -> ~/.claude/skills"),
    ("muse", "Muse -> ~/workspace/custom-skills"),
    ("cursor", "Cursor -> .cursor/skills in this folder"),
    ("dir", "Another agent -> a folder you choose"),
)
DEFAULT_DIR_ANSWER = "skills"
YES_ANSWERS = ("y", "yes")
# On Windows a virus scanner or indexer can hold a just-written file open for a
# moment, which makes a folder rename or delete fail with "access denied".
BUSY_ATTEMPTS = 50
BUSY_PAUSE_SECONDS = 0.1
EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


class InstallError(Exception):
    """A problem with the repo content or the target; the run stops."""


class UsageError(Exception):
    """A problem with the command line or an answer to a prompt."""


def agent_folder(agent: str) -> Path:
    folders = {
        "claude": Path.home() / ".claude" / "skills",
        "muse": Path.home() / "workspace" / "custom-skills",
        "cursor": Path.cwd() / ".cursor" / "skills",
    }
    return folders[agent]


# ---------------------------------------------------------------- reading

def list_skills(repo: Path) -> list[str]:
    """Every top-level folder of the repo that holds a SKILL.md."""
    return sorted(p.name for p in repo.iterdir() if p.is_dir() and (p / SKILL_FILE).is_file())


def _is_link(path: str | Path) -> bool:
    is_junction = getattr(os.path, "isjunction", None)
    return os.path.islink(path) or bool(is_junction and is_junction(path))


def _raise(exc: OSError) -> None:
    raise exc


def stdin_is_terminal() -> bool:
    """True when stdin is an interactive terminal (on Windows a console, not NUL)."""
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    if os.name != "nt":
        return True
    import ctypes
    import msvcrt
    mode = ctypes.c_ulong()
    handle = msvcrt.get_osfhandle(sys.stdin.fileno())
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))


def tree_files(root: Path, label: str) -> list[str]:
    """Posix paths, relative to root, of every file under root. Refuses links."""
    if _is_link(root):
        raise InstallError(f"{label} is a symbolic link; links are not installed")
    files = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=_raise):
        dirnames[:] = [d for d in dirnames if d not in SKIPPED_DIRS]
        for name in dirnames + filenames:
            if _is_link(os.path.join(dirpath, name)):
                rel = Path(dirpath, name).relative_to(root).as_posix()
                raise InstallError(f"{label}/{rel} is a symbolic link; links are not installed")
        files += [Path(dirpath, f).relative_to(root).as_posix() for f in filenames]
    return files


def references(skill_dir: Path, files: list[str]) -> list[str]:
    """The ${CLAUDE_SKILL_DIR}/<path> values named in the skill's .md files."""
    found = set()
    for rel in files:
        if rel.endswith(".md"):
            text = (skill_dir / rel).read_text(encoding="utf-8", errors="replace")
            found.update(path.rstrip(REF_TRAILING) for path, placeholder in REF_RE.findall(text)
                         if not placeholder)
    return sorted(found)


def checked_ref(skill: str, ref: str) -> str:
    """The reference as a clean relative path; refuses one that leaves the skill."""
    if "\\" in ref:
        raise InstallError(
            f"{skill}: ${{CLAUDE_SKILL_DIR}}/{ref} uses a backslash; use / in ${{CLAUDE_SKILL_DIR}} paths")
    path = PurePosixPath(ref)
    if path.as_posix() == ".":
        raise InstallError(f"{skill}: ${{CLAUDE_SKILL_DIR}}/{ref} names no file")
    if path.is_absolute() or ".." in path.parts or any(":" in part for part in path.parts):
        raise InstallError(f"{skill}: ${{CLAUDE_SKILL_DIR}}/{ref} points outside the skill folder")
    return path.as_posix()


def _covers(own: set[str], rel: str) -> bool:
    return rel in own or any(f.startswith(rel + "/") for f in own)


def repo_files(repo: Path, skill: str, rel: str) -> list[str]:
    """The repo file at rel, or every file of the repo folder at rel."""
    src = repo / rel
    try:
        mode = os.lstat(src).st_mode
    except FileNotFoundError:
        raise InstallError(
            f"{skill}: {rel} does not exist in the repo (named as ${{CLAUDE_SKILL_DIR}}/{rel})"
        ) from None
    if stat.S_ISLNK(mode):
        raise InstallError(f"{skill}: {rel} is a symbolic link; links are not installed")
    if stat.S_ISDIR(mode):
        return [f"{rel}/{f}" for f in tree_files(src, rel)]
    return [rel]


def _is_os_path_join(node: ast.AST) -> bool:
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
        return False
    owner = node.func.value
    return (node.func.attr == "join" and isinstance(owner, ast.Attribute) and owner.attr == "path"
            and isinstance(owner.value, ast.Name) and owner.value.id == "os"
            and len(node.args) >= 2
            and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.args[1:]))


def _candidates(node: ast.AST, here: Path) -> list[Path]:
    if isinstance(node, ast.Import):
        return [here / (alias.name.split(".")[0] + ".py") for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
        return [here / (node.module.split(".")[0] + ".py")]
    if _is_os_path_join(node):
        return [Path(os.path.normpath(here.joinpath(*(a.value for a in node.args[1:]))))]
    return []


def local_modules(repo: Path, rel: str) -> list[str]:
    """Repo paths of the .py files the module at rel imports or loads by path."""
    path = repo / rel
    try:
        tree = ast.parse(path.read_bytes(), filename=rel)
    except SyntaxError as exc:
        raise InstallError(f"cannot read the imports of {rel}: syntax error on line {exc.lineno}") from None
    found = []
    for node in ast.walk(tree):
        for cand in _candidates(node, path.parent):
            dep = os.path.relpath(cand, repo)
            if cand.suffix == ".py" and not dep.startswith("..") and cand.is_file():
                found.append(Path(dep).as_posix())
    return found


def plan_skill(repo: Path, name: str) -> tuple[list[str], list[str]]:
    """(files of the skill folder, repo files it brings in), as posix paths."""
    skill_dir = repo / name
    own = tree_files(skill_dir, name)
    own_set = set(own)
    queue = [checked_ref(name, ref) for ref in references(skill_dir, own)]
    bundled: dict[str, None] = {}
    while queue:
        rel = queue.pop(0)
        if rel in bundled or _covers(own_set, rel):
            continue
        for file_rel in repo_files(repo, name, rel):
            if file_rel not in bundled and file_rel not in own_set:
                bundled[file_rel] = None
                if file_rel.endswith(".py"):
                    queue += local_modules(repo, file_rel)
    return own, list(bundled)


# ---------------------------------------------------------------- choosing

def pick_skills(tokens: list[str], skills: list[str], numbers: bool) -> list[str]:
    tokens = [t.strip() for t in tokens if t.strip()]
    if tokens == ["all"]:
        return list(skills)
    chosen, unknown = [], []
    for token in tokens:
        if numbers and token.isdecimal() and 1 <= int(token) <= len(skills):
            name = skills[int(token) - 1]
        elif token in skills:
            name = token
        else:
            unknown.append(token)
            continue
        if name not in chosen:
            chosen.append(name)
    if unknown:
        raise UsageError(f"unknown skill: {', '.join(unknown)} (run with --list to see the names)")
    if not chosen:
        raise UsageError("no skills chosen")
    return chosen


def choose_skills(value: str | None, skills: list[str], interactive: bool) -> list[str]:
    if value is not None:
        return pick_skills(value.split(","), skills, numbers=False)
    if not interactive:
        raise UsageError("no skills chosen: pass --skills all or --skills name1,name2 (see --list)")
    print("Available skills:")
    for number, name in enumerate(skills, 1):
        print(f"  {number:2d}) {name}")
    answer = input("Which skills? 'all', or numbers or names separated by spaces or commas [all]: ")
    return pick_skills(re.split(r"[,\s]+", answer.strip() or "all"), skills, numbers=True)


def ask_agent() -> str:
    print("Which coding agent do you use? (Codex, Copilot or Gemini CLI: see docs/agent-adaptation.md)")
    for number, (_, label) in enumerate(AGENTS, 1):
        print(f"  {number}) {label}")
    answer = input(f"Choose 1-{len(AGENTS)} [1]: ").strip() or "1"
    if not (answer.isdecimal() and 1 <= int(answer) <= len(AGENTS)):
        raise UsageError(f"unknown choice: {answer}")
    return AGENTS[int(answer) - 1][0]


def home_path(text: str) -> Path:
    """The folder named by text, with a leading ~ or ~name replaced by that home folder."""
    try:
        return Path(text).expanduser()
    except RuntimeError:
        raise UsageError(f"cannot find the home folder in {text}") from None


def choose_target(args: argparse.Namespace, interactive: bool) -> tuple[Path, bool]:
    """(target folder, whether missing parent folders may be created)."""
    if args.target is not None:
        if not args.target:
            raise UsageError("--target needs a folder")
        return home_path(args.target), False
    agent = args.agent or (ask_agent() if interactive else "claude")
    if agent != "dir":
        return agent_folder(agent), True
    if not interactive:
        raise UsageError("--agent dir needs --target DIR")
    answer = input(f"Install into which folder? [{DEFAULT_DIR_ANSWER}]: ").strip()
    return home_path(answer or DEFAULT_DIR_ANSWER), False


# ---------------------------------------------------------------- writing

def source_folders(repo: Path, skills: list[str]) -> set[str]:
    """Top-level repo folders the installer copies from: every skill folder and
    the first folder of every ${CLAUDE_SKILL_DIR}/<path> a skill's Markdown names."""
    tops = set(skills)
    for name in skills:
        for dirpath, _, filenames in os.walk(repo / name):
            for filename in filenames:
                if filename.endswith(".md"):
                    try:
                        text = Path(dirpath, filename).read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue  # planning the chosen skills reports an unreadable file
                    tops.update(ref.rstrip(REF_TRAILING).split("/")[0] for ref, _ in REF_RE.findall(text))
    return tops


def refuse_source_target(target: Path, repo: Path, skills: list[str]) -> None:
    """Refuse a target that is the repo, or lies in a folder skills are copied from."""
    resolved = target.resolve()
    if resolved == repo:
        raise UsageError("the target folder is this repo; choose another folder")
    try:
        top = resolved.relative_to(repo).parts[0]
    except ValueError:
        return  # outside the repo
    for name in sorted(source_folders(repo, skills)):
        folder = repo / name
        # samefile, so that Scripts and scripts are one folder where the disk says so.
        if folder.is_dir() and (repo / top).exists() and os.path.samefile(folder, repo / top):
            raise UsageError(f"the target folder is inside {name}/ of this repo, which skills are "
                             "copied from; choose a folder outside the repo")


def check_target(target: Path, make_parents: bool) -> None:
    """Refuse a target that cannot be created, without creating anything.

    A real run and --dry-run both call this, so both give the same message
    on every system.
    """
    if os.path.lexists(target) and not target.is_dir():
        raise InstallError(f"cannot install into {target}: it is a file, not a folder")
    if target.is_dir():
        return
    above = target.parent
    missing_parent = not above.is_dir()
    while not os.path.lexists(above) and above != above.parent:
        above = above.parent
    if not above.is_dir():
        raise InstallError(f"cannot create {target}: a folder on its path is a file")
    if missing_parent and not make_parents:
        raise InstallError(f"cannot create {target}: its parent folder does not exist")


def ensure_target(target: Path, make_parents: bool) -> None:
    check_target(target, make_parents)
    try:
        target.mkdir(parents=make_parents, exist_ok=True)
    except FileNotFoundError:
        raise InstallError(f"cannot create {target}: its parent folder does not exist") from None
    except NotADirectoryError:
        raise InstallError(f"cannot create {target}: a folder on its path is a file") from None
    except FileExistsError:
        raise InstallError(f"cannot install into {target}: it is a file, not a folder") from None


def _when_free(action, *args) -> None:
    """Run a rename or delete, again while Windows reports the files as busy."""
    for attempt in range(1, BUSY_ATTEMPTS + 1):
        try:
            action(*args)
            return
        except PermissionError:
            if os.name != "nt" or attempt == BUSY_ATTEMPTS:
                raise
            time.sleep(BUSY_PAUSE_SECONDS)


def write_skill(repo: Path, name: str, plan: tuple[list[str], list[str]], target: Path,
                replace: bool) -> None:
    """Build the skill in a staging folder inside target, then move it into place."""
    own, bundled = plan
    dest = target / name
    staging = Path(tempfile.mkdtemp(prefix=".install-", dir=target))
    previous = staging / f"{name}.replaced"
    try:
        built = staging / name
        sources = [(rel, repo / name / rel) for rel in own] + [(rel, repo / rel) for rel in bundled]
        for rel, src in sources:
            out = built / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out, follow_symlinks=False)
        if replace:
            _when_free(os.replace, dest, previous)
        try:
            _when_free(os.replace, built, dest)
        except BaseException:
            if replace:
                os.replace(previous, dest)  # put the installed copy back
            raise
    except BaseException:
        # Keep the staging folder if it still holds the installed copy.
        if not os.path.lexists(previous):
            shutil.rmtree(staging, ignore_errors=True)  # the original error is raised below
        raise
    _when_free(shutil.rmtree, staging)


def show_plan(plans: dict, target: Path, force: bool, interactive: bool) -> int:
    """Print the plan and return the exit code the real run would end with:
    1 when a skill is already installed and the run could neither replace it
    (--force) nor ask (stdin is not a terminal)."""
    status = EXIT_OK
    for name, (own, bundled) in plans.items():
        exists = os.path.lexists(target / name)
        if exists and not force and not interactive:
            print(f"Would leave {name} as it is: already installed in {target} "
                  "(pass --force to replace it)")
            status = EXIT_FAILED
            continue
        note = ""
        if exists:
            note = (" (already installed; replaced)" if force
                    else " (already installed; the run asks first)")
        print(f"Would install {name} -> {target / name}{note}: {len(own)} skill files")
        for rel in bundled:
            print(f"    + {rel}")
    return status


def install_all(repo: Path, plans: dict, target: Path, force: bool, interactive: bool) -> int:
    status, installed, kept = EXIT_OK, 0, 0
    for name, plan in plans.items():
        exists = os.path.lexists(target / name)
        if exists and not force:
            kept += 1
            if not interactive:
                print(f"install.py: {name} is already installed in {target}; left as it is "
                      "(pass --force to replace it)", file=sys.stderr)
                status = EXIT_FAILED
                continue
            answer = input(f"'{name}' is already installed in {target}. Replace it? [y/N]: ")
            if answer.strip().lower() not in YES_ANSWERS:
                print(f"  Kept the installed {name}.")
                continue
            kept -= 1
        write_skill(repo, name, plan, target, replace=exists)
        installed += 1
        print(f"  Installed {name} -> {target / name}")
    print(f"Done: {installed} skill(s) installed into {target}, {kept} left as they were.")
    return status


# ---------------------------------------------------------------- entry

def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Install these skills into a coding agent's skills folder. Each installed "
                    "skill carries the scripts and examples its SKILL.md calls.")
    parser.add_argument("--agent", choices=[a for a, _ in AGENTS],
                        help="claude: ~/.claude/skills, cursor: .cursor/skills in this folder, "
                             "muse: ~/workspace/custom-skills, dir: the folder given by --target")
    parser.add_argument("--target", metavar="DIR", help="install into DIR (wins over --agent)")
    parser.add_argument("--skills", metavar="all|a,b,c",
                        help="'all' or skill names separated by commas (see --list); "
                             "required when not run from a terminal")
    parser.add_argument("--force", action="store_true", help="replace skills already installed")
    parser.add_argument("--dry-run", action="store_true", help="show what would be copied, write nothing")
    parser.add_argument("--list", action="store_true", help="print the skill names and exit")
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> int:
    skills = list_skills(REPO)
    if args.list:
        print("\n".join(skills))
        return EXIT_OK
    interactive = stdin_is_terminal()
    target, make_parents = choose_target(args, interactive)
    refuse_source_target(target, REPO, skills)
    chosen = choose_skills(args.skills, skills, interactive)
    plans = {name: plan_skill(REPO, name) for name in chosen}
    if args.dry_run:
        check_target(target, make_parents)
        return show_plan(plans, target, args.force, interactive)
    ensure_target(target, make_parents)
    return install_all(REPO, plans, target, args.force, interactive)


def describe_os_error(exc: OSError) -> str:
    where = exc.filename or "a file"
    if isinstance(exc, PermissionError):
        return f"no permission to write or read {where}"
    if isinstance(exc, FileNotFoundError):
        return f"{where} was not found"
    return f"{where}: {exc.strerror or exc}"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except UsageError as exc:
        print(f"install.py: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except InstallError as exc:
        print(f"install.py: {exc}", file=sys.stderr)
        return EXIT_FAILED
    except OSError as exc:
        print(f"install.py: {describe_os_error(exc)}", file=sys.stderr)
        return EXIT_FAILED
    except (EOFError, KeyboardInterrupt):
        print("install.py: stopped before the end; skills already listed as installed are in place.",
              file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    if sys.version_info < MIN_PYTHON:
        sys.exit(f"install.py needs Python 3.10 or newer; this is Python {platform.python_version()}.")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    sys.exit(main())
