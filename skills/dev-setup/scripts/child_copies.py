"""Lists the working copies of the local children, and removes the done ones (S-2.20).

Usage (from the main folder of the repo):
    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/child_copies.py"
    python "$S/child_copies.py" --remove
    python "$S/child_copies.py" --repo owner/name

On the desktop every child works in a git worktree of its own
(../reference/orchestrate-local.md, "פתיחת בן במחשב"). This script finds them in
`git worktree list --porcelain`, after `git worktree prune` (a copy the app already
deleted drops out), and prints them as JSON, one object per copy: `path`, `issue`,
`kind` (`issue` or `spec`), `branch` (null when detached), `state` of the issue
(`open` or `closed`), `state_reason` (`completed`, `not_planned`, ...), and `dirty`
(uncommitted changes).

A child's copy is the folder `<name>-issue-<N>` or `<name>-spec-<N>` (`<name>` is the
repo name without the owner), or a copy on the branch `claude/issue-<N>-...`. A desktop
`dev-code` worktree follows the same convention (../reference/git-flow.md), so it is
listed too: once its issue closed it is a leftover like a child's. Any other copy (a
parallel agent's, a branch of Dolev's own) is never listed or touched. The main folder
neither.

`--remove`: a copy whose issue is closed and that has no changes is removed with
`git worktree remove` (never `--force`; the commits stay on the branch). Then its
local branch goes with `git branch -D`, only when the issue closed as `completed` and
the branch is no longer on `origin`: a task's issue closes as completed when its PR
merges (`Closes`), and a proposal at its breakdown after its spec merged. An issue
closed as not planned may hold commits that were never pushed, so its branch stays.
Each object then also has `removed` and `branch_deleted`.

Exit 0, 2 outside a git repo or on invalid arguments, and 1 when GitHub cannot be read
(gh_rest's message on stderr, no JSON).
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from gh_rest import api, current_repo

FOLDER = re.compile(r"^(?P<name>.+)-(?P<kind>issue|spec)-(?P<number>\d+)$")
BRANCH = re.compile(r"^claude/issue-(?P<number>\d+)-")
NOT_A_REPO = "Not inside a git repo; run it from the main folder of the repo."


def git(*args: str, cwd: str | None = None) -> subprocess.CompletedProcess:
    """Run git; return the finished process, never raising on a non-zero exit."""
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def parse_worktrees(porcelain: str) -> list[dict]:
    """The entries of `git worktree list --porcelain`: `path` and `branch` (or None)."""
    entries = []
    for block in porcelain.strip().split("\n\n"):
        entry = {"path": None, "branch": None}
        for line in block.splitlines():
            if line.startswith("worktree "):
                entry["path"] = line[len("worktree ") :]
            elif line.startswith("branch refs/heads/"):
                entry["branch"] = line[len("branch refs/heads/") :]
        if entry["path"]:
            entries.append(entry)
    return entries


def child_of(entry: dict, name: str) -> tuple[str, int] | None:
    """(kind, issue number) when the worktree is a child's copy of repo `name`."""
    folder = FOLDER.match(Path(entry["path"]).name)
    if folder and folder["name"] == name:
        return folder["kind"], int(folder["number"])
    branch = BRANCH.match(entry["branch"] or "")
    if branch:
        return "issue", int(branch["number"])
    return None


def is_dirty(path: str) -> bool:
    """True when the copy has uncommitted changes, or git cannot read it."""
    status = git("status", "--porcelain", cwd=path)
    return status.returncode != 0 or bool(status.stdout.strip())


def on_remote(branch: str) -> bool:
    """True when `origin` still has the branch, or when that cannot be read."""
    listed = git("ls-remote", "--heads", "origin", branch)
    return listed.returncode != 0 or bool(listed.stdout.strip())


def remove(copy: dict) -> dict:
    """Remove a closed, clean copy and its local branch once off the remote."""
    copy = {**copy, "removed": False, "branch_deleted": False}
    if copy["state"] != "closed" or copy["dirty"]:
        return copy
    if git("worktree", "remove", copy["path"]).returncode != 0:
        return copy
    copy["removed"] = True
    branch = copy["branch"]
    if branch and copy["state_reason"] == "completed" and not on_remote(branch):
        copy["branch_deleted"] = git("branch", "-D", branch).returncode == 0
    return copy


def child_copies(name: str, repo: str) -> list[dict]:
    """The copies of this repo's children, each with its issue's state and dirtiness."""
    git("worktree", "prune")
    listed = git("worktree", "list", "--porcelain")
    copies = []
    for entry in parse_worktrees(listed.stdout)[1:]:
        child = child_of(entry, name)
        if not child:
            continue
        kind, number = child
        issue = api(f"repos/{repo}/issues/{number}")
        copies.append(
            {
                "path": entry["path"],
                "issue": number,
                "kind": kind,
                "branch": entry["branch"],
                "state": issue.get("state"),
                "state_reason": issue.get("state_reason"),
                "dirty": is_dirty(entry["path"]),
            }
        )
    return copies


def main(argv: list[str]) -> int:
    """Prints the children's copies as JSON, removing the done ones with --remove."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--remove", action="store_true", help="remove closed, clean copies"
    )
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    if git("rev-parse", "--git-dir").returncode != 0:
        print(NOT_A_REPO, file=sys.stderr)
        return 2
    repo = args.repo or current_repo()
    copies = child_copies(repo.split("/")[-1], repo)
    if args.remove:
        copies = [remove(copy) for copy in copies]
    print(json.dumps(copies, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
