"""Copies the repo's secret files into a review worktree, and removes them (S-4.18).

Run with any Python 3 (stdlib only), on Windows, Linux or macOS:

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/review_env.py" copy "<worktree>"          # before the review app starts
    python "$S/review_env.py" remove "<worktree>" <path>...  # an app that did not start

`review_app.py` removes them through `remove_secrets` when it stops or cleans an app.

A new worktree has no `.env` files: they are outside git. Without them the review
app shows another screen than the PR built (dolev2/dolev-hub#27). `copy` prints JSON:
`{"copied": [<relative path>...], "skipped": [{"path": ..., "reason": ...}]}`.
The registry keeps `copied` as `env_files`, and `remove` gets exactly those back.
Neither command ever prints what a file holds.

Exit codes: 0 done (also `remove` on a worktree that no longer exists),
2 bad input (not a git checkout, a path outside the worktree).
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path


class InputError(Exception):
    """The arguments do not name a git worktree or a secret file inside it."""


def is_secret_name(name: str) -> bool:
    """True for the `.env` family: `.env` itself and `.env.<anything>`."""
    return name == ".env" or name.startswith(".env.")


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    """Runs git in cwd and returns the finished process, whatever its exit code."""
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8"
    )


def worktree_root(path: Path) -> Path:
    """The top folder of the git checkout at path."""
    result = git(path, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        raise InputError(f"not a git checkout: {path}")
    return Path(result.stdout.strip()).resolve()


def main_folder(worktree: Path) -> Path:
    """The repo's main working copy: the first entry of `git worktree list`."""
    listing = git(worktree, "worktree", "list", "--porcelain").stdout
    first = listing.splitlines()[0]
    return Path(first.removeprefix("worktree ")).resolve()


def secret_files(folder: Path) -> list[str]:
    """The `.env` family files git ignores in folder, as relative POSIX paths."""
    # --directory keeps an ignored folder (node_modules, .venv) as one entry, unlisted.
    listing = git(
        folder,
        "ls-files",
        "--others",
        "--ignored",
        "--exclude-standard",
        "--directory",
        "-z",
    ).stdout
    paths = [
        entry for entry in listing.split("\0") if entry and not entry.endswith("/")
    ]
    return sorted(path for path in paths if is_secret_name(Path(path).name))


def is_ignored(worktree: Path, relative: str) -> bool:
    """True when git confirms relative is ignored in worktree, so no commit takes it."""
    return git(worktree, "check-ignore", "-q", relative).returncode == 0


def copy_secrets(worktree: Path) -> dict:
    """Copies each main-folder secret file the worktree lacks; returns the report."""
    worktree = worktree_root(worktree)
    source = main_folder(worktree)
    report = {"copied": [], "skipped": []}
    if source == worktree:
        return report
    for relative in secret_files(source):
        target = worktree / relative
        if target.exists():
            continue
        if not is_ignored(worktree, relative):
            reason = "not ignored by git in the worktree, so a commit could take it"
            report["skipped"].append({"path": relative, "reason": reason})
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / relative, target)
        report["copied"].append(relative)
    return report


def remove_secrets(worktree: Path, relatives: list[str]) -> list[str]:
    """Deletes the given secret files from the worktree; returns those it deleted."""
    if not worktree.exists():
        # A stale registry can name a deleted worktree: nothing is left to remove.
        return []
    worktree = worktree_root(worktree)
    targets = []
    for relative in relatives:
        target = (worktree / relative).resolve()
        if not target.is_relative_to(worktree) or not is_secret_name(target.name):
            raise InputError(f"not a secret file inside the worktree: {relative}")
        targets.append((relative, target))
    removed = []
    for relative, target in targets:
        if target.is_file():
            target.unlink()
            removed.append(relative)
    return removed


def main(argv: list[str]) -> int:
    """Runs `copy` or `remove` and prints its JSON report."""
    if len(argv) < 2 or argv[0] not in ("copy", "remove"):
        print(__doc__, file=sys.stderr)
        return 2
    command, worktree, paths = argv[0], Path(argv[1]), argv[2:]
    try:
        if command == "copy":
            result = copy_secrets(worktree)
        else:
            result = {"removed": remove_secrets(worktree, paths)}
    except InputError as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
