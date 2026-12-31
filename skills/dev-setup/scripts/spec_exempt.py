"""Says whether an issue is exempt from the spec-first rule (S-1.136, #645).

The one copy of the rule: every step and check that asks for an "אפיון:" line reads
it from here (reference/specs.md, "מי פטור מאפיון"). Three exemptions, in this order:

    repo     the repo is marked: a "פטור מאפיון: כן" line (or "Spec exempt: yes") in
             its CLAUDE.md or .claude/CLAUDE.md, outside a code block. Every issue of
             it is exempt, bugs too. Only Dolev decides to mark a repo
    process  labelled `process`, in every repo but claude-config, where the way of
             work is the product
    manual   a task only Dolev can carry out: `status:plan-questions`, not a bug, and
             no "**Branch:**" line in its Plan

Usage:
    spec_exempt.py [N] [--repo owner/name] [--ref REF]

With a number: is that issue exempt. Without one: is the repo itself marked. CLAUDE.md
is read from the repo of the current directory, from the disk or from `--ref`. Exit 0
and the reason on stdout when exempt, 1 when not, 2 when something could not be read.
"""

import argparse
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import gh_rest
from issue_body import plan_branch, sections

DOCS = ("CLAUDE.md", ".claude/CLAUDE.md")
HOME_REPO = "dolev2/claude-config"
MARK = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*)?(?:פטור מאפיון|spec exempt)\s*:(?:\*\*)?"
    r"\s*(?:\*\*)?(?:כן|yes)(?:\*\*)?\.?(?:\*\*)?\s*$",
    re.IGNORECASE,
)
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def repo_marked(claude_md: str) -> bool:
    """True when a line of the repo's CLAUDE.md marks it, code blocks left out."""
    fence = ""
    for line in claude_md.splitlines():
        found = FENCE.match(line)
        if fence:
            if found and found[1].startswith(fence):
                fence = ""
        elif found:
            fence = found[1]
        elif MARK.match(line):
            return True
    return False


def exemption(issue: dict, repo: str, claude_md: str) -> str | None:
    """Why the issue is exempt ("repo", "process", "manual"), or None.

    `issue` is {labels: a set of label names, body}, `repo` is owner/name.
    """
    if repo_marked(claude_md):
        return "repo"
    labels = issue["labels"]
    if "process" in labels and repo.lower() != HOME_REPO:
        return "process"
    if "status:plan-questions" in labels and "bug" not in labels:
        if plan_branch(sections(issue["body"]).get("plan", "")) is None:
            return "manual"
    return None


def rule(repo: str, claude_md: str) -> Callable[[dict], str | None]:
    """exemption() for one repo, as the checks take it."""
    return lambda issue: exemption(issue, repo, claude_md)


def git(root: Path, *args: str) -> str:
    """The stdout of a git command in `root`; a failure raises ValueError."""
    done = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, encoding="utf-8"
    )
    if done.returncode != 0:
        raise ValueError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def read_docs(root: Path, ref: str | None = None) -> str:
    """The text of the repo's CLAUDE.md files, from the disk or from `ref`.

    A file that is not there adds nothing; a ref git does not know is a ValueError.
    """
    if ref:
        listed = git(root, "ls-tree", "-z", "--name-only", ref, "--", *DOCS)
        names = [name for name in listed.split("\0") if name]
        return "\n".join(git(root, "show", f"{ref}:{name}") for name in names)
    found = [root / name for name in DOCS if (root / name).is_file()]
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in found)


def read_issue(repo: str, number: int) -> dict:
    """One issue as exemption() takes it."""
    item = gh_rest.api(f"repos/{repo}/issues/{number}")
    return {
        "labels": {label["name"] for label in item["labels"]},
        "body": item.get("body") or "",
    }


def main(argv: list[str] | None = None) -> int:
    """Exit 0 and print the reason when exempt, 1 when not, 2 on a failed read."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", type=int, nargs="?", help="the issue to check")
    parser.add_argument("--repo", help="owner/name (default: the current repo)")
    parser.add_argument("--ref", help="read CLAUDE.md from this ref, e.g. origin/main")
    args = parser.parse_args(argv)
    try:
        root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
        claude_md = read_docs(root, args.ref)
        if args.number is None:
            reason = "repo" if repo_marked(claude_md) else None
        else:
            repo = args.repo or gh_rest.current_repo()
            reason = exemption(read_issue(repo, args.number), repo, claude_md)
    except (ValueError, OSError) as err:
        print(err, file=sys.stderr)
        return 2
    except SystemExit as stop:  # gh_rest exits on a failed call
        print(stop.code, file=sys.stderr)
        return 2
    if reason is None:
        return 1
    print(reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
