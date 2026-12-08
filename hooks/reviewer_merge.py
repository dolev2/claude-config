"""The reviewer's merge: every condition of S-3.15, read from GitHub (#727).

ask_before_merge.py calls reviewer_merge() for a merge Dolev did not ask for in typing.
It returns None when the session is not a reviewer (the window opens as before), else
(allow, reason): allow only when all hold:
1. the merge is of the one PR the session was opened for;
2. the merge is pinned to a commit that is the PR's head now;
3. a valid approval is on that head;
4. the PR's issue does not go to Dolev (merge_route.route, S-1.98).
Every failed read is a "no": a doubt goes to Dolev. The reads use `gh api` with a
timeout, not gh_rest (it retries with no time limit). A PR that changes this guard is
judged by the guard in main: hooks run from $HOME/.claude (see the decision page).
"""

import json
import re
import subprocess
import sys
from pathlib import Path

from gh_command import gh_words, split_options
from reviewer_session import APPROVAL_MARK, reviewer_of
from shell_commands import gh_api_arguments, shell_command
from shell_split import split_subcommands

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "skills/dev-setup/scripts")
)
import merge_route  # noqa: E402

GH_TIMEOUT_SECONDS = 10
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", re.I)
REFS = re.compile(r"\brefs\s+#(\d+)", re.I)
SPEC_BRANCH = "claude/spec-"
PIN_FIELDS = ("-f", "-F", "--field", "--raw-field")


def gh_read(path: str, cwd: str | None) -> object | None:
    """The JSON `gh api <path>` returns; None on any failure or timeout."""
    try:
        result = subprocess.run(
            ["gh", "api", path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=GH_TIMEOUT_SECONDS,
            cwd=cwd or None,
            check=False,
        )
        return json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def gh_pages(path: str, cwd: str | None, limit: int = 5) -> list | None:
    """All items of a list endpoint (up to `limit` pages of 100); None on a failure."""
    items: list = []
    for page in range(1, limit + 1):
        data = gh_read(f"{path}?per_page=100&page={page}", cwd)
        if not isinstance(data, list):
            return None
        items += data
        if len(data) < 100:
            return items
    return items


def pinned_sha(event: dict) -> str | None:
    """The commit the merge is pinned to, from any of the three ways to say it."""
    tool_input = event.get("tool_input") or {}
    for key in ("expectedHeadSha", "sha"):
        if isinstance(tool_input.get(key), str) and tool_input[key]:
            return tool_input[key]
    command = shell_command(event)
    subcommands = split_subcommands(command) if command else []
    if len(subcommands) != 1:
        return None
    arguments = gh_api_arguments(subcommands[0])
    if arguments is not None:
        fields = split_options(arguments).values(*PIN_FIELDS)
        return next((f[4:] for f in reversed(fields) if f.startswith("sha=")), None)
    after_gh = gh_words(subcommands[0]) or []
    values = split_options(after_gh).values("--match-head-commit")
    return values[-1] if values else None


def approved(reviews: list, head: str) -> bool:
    """True when a trusted, undismissed review on `head` holds the approval mark."""
    return any(
        isinstance(review, dict)
        and review.get("commit_id") == head
        and review.get("author_association") in TRUSTED
        and review.get("state") in ("APPROVED", "COMMENTED")
        and APPROVAL_MARK in (review.get("body") or "")
        for review in reviews
    )


def linked_issues(pull: dict) -> tuple[set[int], bool]:
    """The issues the PR links, and whether it is a spec PR (`Refs #N` counts there)."""
    body = pull.get("body") or ""
    ref = (pull.get("head") or {}).get("ref") or ""
    spec = ref.startswith(SPEC_BRANCH)
    found = {int(n) for n in CLOSING.findall(body)}
    if spec:
        found |= {int(n) for n in REFS.findall(body)}
    return found, spec


def reviewer_merge(
    event: dict, target: tuple[int, str | None] | None
) -> tuple[bool, str] | None:
    """None when the session is no reviewer; else (allow, the reason for the window)."""
    opened = reviewer_of(event.get("transcript_path"))
    if opened is None:
        return None
    repo, number = opened
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) else None
    if target is None or target[0] != number or target[1] != repo:
        return False, "סוקר ממזג רק את ה-PR שנפתח בשבילו, וקריאה אחת (S-3.15)."
    sha = pinned_sha(event)
    if not sha:
        return False, "מיזוג של סוקר חייב להיות נעוץ ל-commit שנסקר (S-3.15)."
    pull = gh_read(f"repos/{repo}/pulls/{number}", cwd)
    head = ((pull or {}).get("head") or {}).get("sha") if pull else None
    if not isinstance(pull, dict) or not head:
        return False, "ה-PR לא נקרא מ-GitHub, ולכן הספק הולך לדולב (S-3.15)."
    if sha != head:
        return False, "ה-commit שנעוץ למיזוג אינו ה-head הנוכחי של ה-PR (S-3.15)."
    reviews = gh_pages(f"repos/{repo}/pulls/{number}/reviews", cwd)
    if reviews is None or not approved(reviews, head):
        return False, "אין אישור תקף של הסוקר על ה-head של ה-PR (S-3.15)."
    issues, spec = linked_issues(pull)
    if len(issues) != 1:
        return False, "ל-PR אין issue אחד מקושר, ולכן הוא הולך לדולב (S-3.15)."
    (issue_number,) = issues
    issue = gh_read(f"repos/{repo}/issues/{issue_number}", cwd)
    comments = (
        [] if spec else gh_pages(f"repos/{repo}/issues/{issue_number}/comments", cwd)
    )
    if not isinstance(issue, dict) or comments is None:
        return False, "ה-issue לא נקרא מ-GitHub, ולכן הספק הולך לדולב (S-3.15)."
    routed = merge_route.route(issue, comments, spec=spec)
    if routed["route"] != "reviewer":
        return False, f"ה-PR הולך לדולב: {routed['line']}"
    return True, f"מיזוג של הסוקר ל-PR #{number}, מאושר על ה-head (S-3.15)."
