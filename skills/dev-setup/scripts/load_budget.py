"""Measures what each pipeline skill loads before its first action (S-7.1).

A skill loads its SKILL.md, every file its "## Read first" section names, and the base:
the global CLAUDE.md and the rules that load in every session (a rule with `paths:` in
its front matter loads only on its kind of file, and is not counted), plus
the environment file the SessionStart hook prints (env/, S-7.3). The base has its
own budget too, since it loads even when no skill runs.

The budgets live in load_budget.json, next to this script. An entry that is not yet
`enforced` (its skill was not trimmed yet, S-7.4) is only reported; an enforced entry
over its budget fails the run, with the files most of its size comes from.

    python load_budget.py                     # the table; exit 1 on an overrun
    python load_budget.py --base origin/main  # with a "before" column

Sizes are in bytes of UTF-8: deterministic, and close enough to tokens to compare a
skill with itself before and after a change.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]
BUDGET_FILE = PurePosixPath("skills/dev-setup/scripts/load_budget.json")
REFERENCE_DIR = PurePosixPath("skills/dev-setup/reference")
HOME_PREFIX = "$HOME/.claude/"
BASE = "base"
TOP_FILES = 3

Reader = Callable[[str], str | None]


def disk_reader(root: Path) -> Reader:
    """Reads a repo-relative file from the working tree; None when it does not exist."""

    def read(path: str) -> str | None:
        file = root / path
        return file.read_text(encoding="utf-8") if file.is_file() else None

    return read


def git_reader(root: Path, ref: str) -> Reader:
    """Reads a repo-relative file at a git ref; None when it is missing there."""

    def read(path: str) -> str | None:
        result = subprocess.run(
            ["git", "show", f"{ref}:{path}"], cwd=root, capture_output=True
        )
        return result.stdout.decode("utf-8") if result.returncode == 0 else None

    return read


def git_files(root: Path, ref: str | None, pattern: str) -> list[str]:
    """The repo-relative files that match a glob, in the working tree or at a ref."""
    if ref is None:
        return sorted(p.relative_to(root).as_posix() for p in root.glob(pattern))
    result = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", ref],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return sorted(
        name
        for name in result.stdout.splitlines()
        if PurePosixPath(name).match(pattern)
    )


def size(text: str | None) -> int:
    """The size of a file's text in UTF-8 bytes; 0 for a missing file."""
    return len(text.encode("utf-8")) if text else 0


def read_first_section(skill_text: str) -> str:
    """The text of a skill's "## Read first" section, or "" when it has none."""
    match = re.search(r"^## Read first\s*$(.*?)(?=^## |\Z)", skill_text, re.M | re.S)
    return match.group(1) if match else ""


def named_files(section: str, exists: Callable[[str], bool]) -> list[str]:
    """The repo-relative files a Read first section names, in order, each once.

    A bare `name.md` is a pipeline doc in reference/; a `$HOME/.claude/...` path is a
    file of this repo. A name that resolves to no file (the project repo's own
    CLAUDE.md, for one) is not counted.
    """
    found: list[str] = []
    for token in re.findall(r"`([^`\s]+\.md)`", section):
        if token.startswith(HOME_PREFIX):
            path = token[len(HOME_PREFIX) :]
        elif "/" not in token:
            path = str(REFERENCE_DIR / token)
        else:
            continue
        if path not in found and exists(path):
            found.append(path)
    return found


def is_always_loaded(rule_text: str) -> bool:
    """True when a rule has no `paths:` front matter: it loads in every session."""
    match = re.match(r"---\n(.*?)\n---", rule_text, re.S)
    return not (match and re.search(r"^paths:", match.group(1), re.M))


def base_files(read: Reader, rules: list[str], envs: list[str]) -> list[str]:
    """The files of the base: the global CLAUDE.md, the always-loaded rules, and the
    environment file hooks/env_rules.py prints (one per session: the largest counts)."""
    files = ["CLAUDE.md"] + [r for r in rules if is_always_loaded(read(r) or "")]
    return files + sorted(envs, key=lambda e: -size(read(e)))[:1]


def measure(
    read: Reader, skills: list[str], rules: list[str], envs: list[str] | None = None
) -> dict[str, dict[str, int]]:
    """Each entry (the base, then each skill) mapped to its files and sizes."""
    files = {BASE: base_files(read, rules, envs or [])}
    for skill in skills:
        text = read(skill) or ""
        exists = lambda path: read(path) is not None  # noqa: E731
        name = PurePosixPath(skill).parent.name
        files[name] = [skill] + named_files(read_first_section(text), exists)
        files[name] += files[BASE]
    return {entry: {f: size(read(f)) for f in paths} for entry, paths in files.items()}


def collect(root: Path, ref: str | None) -> dict[str, dict[str, int]]:
    """Measures the tree at a ref, or the working tree when ref is None."""
    read = git_reader(root, ref) if ref else disk_reader(root)
    skills = git_files(root, ref, "skills/dev-*/SKILL.md")
    rules = git_files(root, ref, "rules/*.md")
    envs = git_files(root, ref, "env/*.md")
    return measure(read, skills, rules, envs)


def kb(value: int) -> str:
    """A byte count as whole kilobytes."""
    return f"{round(value / 1024)}KB"


def check(
    now: dict[str, dict[str, int]],
    budgets: dict[str, dict],
    before: dict[str, dict[str, int]] | None = None,
) -> tuple[list[str], list[str]]:
    """The table lines, and a failure line for each enforced entry over budget."""
    columns = ["מה", "לפני", "עכשיו", "תקציב", "נאכף"]
    if before is None:
        columns.remove("לפני")
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    failures: list[str] = []
    for entry, files in now.items():
        total = sum(files.values())
        budget = budgets.get(entry, {})
        limit = budget.get("budget")
        enforced = bool(budget.get("enforced"))
        cells = [entry]
        if before is not None:
            cells.append(kb(sum(before.get(entry, {}).values())))
        cells += [kb(total), kb(limit) if limit else "אין", "כן" if enforced else "לא"]
        lines.append("| " + " | ".join(cells) + " |")
        if enforced and limit and total > limit:
            top = sorted(files.items(), key=lambda item: -item[1])[:TOP_FILES]
            biggest = ", ".join(f"{path} ({kb(n)})" for path, n in top)
            failures.append(
                f"{entry} טוען {kb(total)}, מעל התקציב של {kb(limit)}."
                f" רוב הגודל: {biggest}."
            )
    return lines, failures


def main(argv: list[str] | None = None) -> int:
    """Prints the table; exit 1 when an enforced entry is over its budget."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", help="a git ref to measure the 'before' column at")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)

    budgets = json.loads((args.root / BUDGET_FILE).read_text(encoding="utf-8"))
    now = collect(args.root, None)
    before = collect(args.root, args.base) if args.base else None
    lines, failures = check(now, budgets, before)

    report = "### תקציב הטעינה של הסקילים (S-7.1)\n\n" + "\n".join(lines) + "\n"
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:  # in CI, the table also goes to the run's summary page
        with open(summary, "a", encoding="utf-8") as file:
            file.write(report)
    for failure in failures:
        print(f"\n::error::{failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
