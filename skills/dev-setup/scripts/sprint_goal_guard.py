"""The guard of an issue's sprint-goal line (S-6.2): check, mark, or clean it up.

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/sprint_goal_guard.py" 658 --repo owner/name
    python "$S/sprint_goal_guard.py" 658 659 660      # each issue on its own

Runs from the shared action actions/sprint-goal-guard on every change to an issue: it
enters a milestone, leaves one, its body is edited, or it is reopened. The rule itself
is goal_line.check (S-6.1); this script only acts on its answer:
1. valid: the needs:sprint-goal label comes off, if it was there;
2. superfluous: the goal lines are deleted from the body, with no label and no comment;
3. any other reason: the label goes on, with one Hebrew comment on what to do. The same
   reason again, while the issue is still marked, adds no comment; another reason does,
   and so does a new marking after the line was valid in between.

It never picks a goal, writes a line, or changes a milestone. A closed issue is left as
it is. One issue that fails does not stop the others; the exit code is then 1, and the
run is red in the Actions tab.
"""

import argparse
import json
import re
import subprocess
import sys
from urllib.parse import quote

from gh_rest import current_repo
from goal_line import REASONS, check, issue_number, sprint_goals
from issue_body import goal_lines, without_goal_lines

LABEL = "needs:sprint-goal"
# A hidden marker in each comment of the guard, with the reason it was written for: the
# next run reads it to tell the same reason from a new one.
MARKER = "<!-- sprint-goal-guard: {} -->"
MARKER_FIND = re.compile(r"<!-- sprint-goal-guard: (\w+) -->")
PAGE_SIZE = 100

# What to do, per reason; {line} is the line as it should read, when the goal is known.
WHAT_TO_DO = {
    "missing": (
        'להוסיף לסעיף "הקשר / קישורים" שורת מטרה, עם המטרה של הספרינט שה-issue מקדם.'
    ),
    "old_name": "לכתוב את השורה מחדש עם השם הנוכחי של הספרינט, **{title}**.",
    "no_such_goal": "אין בתיאור של הספרינט מטרה עם המספר הזה. לבחור אחת מהמטרות שלו.",
    "old_wording": "להעתיק את הנוסח של המטרה מהתיאור של הספרינט, כמו שהוא:\n\n`{line}`",
    "no_goal": (
        "השורה לא מצביעה על מטרה ממוספרת. לבחור מטרה של הספרינט, "
        "ואם אף אחת לא מתאימה: מטרה חדשה בסוף הרשימה, או ספרינט אחר."
    ),
    "several_lines": "להשאיר שורת מטרה אחת בלבד.",
    "sprint_without_goals": (
        "אין בתיאור של הספרינט **{title}** אף מטרה ממוספרת. התיקון הוא בתיאור: "
        "רשימה ממוספרת של מטרות, ולכל היותר משפט פתיחה אחד לפניה."
    ),
}


class GitHubError(RuntimeError):
    """A call to GitHub failed; the message is gh's."""


def call(method: str, path: str, data: dict | None = None) -> object:
    """One REST call through gh, as parsed JSON (None for an empty answer).

    The body goes in on stdin as JSON, never as -f flags, so a multi-line issue body
    keeps its real newlines.
    """
    args = ["gh", "api", "-X", method, path]
    if data is not None:
        args += ["--input", "-"]
    try:
        p = subprocess.run(
            args,
            input=json.dumps(data, ensure_ascii=False) if data is not None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:  # gh is not installed
        raise GitHubError(f"gh api -X {method} {path}: {error}") from error
    if p.returncode != 0:
        raise GitHubError(f"gh api -X {method} {path}: {p.stderr.strip()}")
    try:
        return json.loads(p.stdout) if p.stdout.strip() else None
    except json.JSONDecodeError as error:
        raise GitHubError(f"gh api -X {method} {path}: not JSON ({error})") from error


def last_reason(repo: str, number: int) -> str | None:
    """The reason of the newest comment the guard wrote on the issue, or None.

    Only a bot's comment counts: a person who quotes the guard's comment, marker and
    all, must not silence its next one.
    """
    reason = None
    for page in range(1, 1000):
        comments = call(
            "GET",
            f"repos/{repo}/issues/{number}/comments?per_page={PAGE_SIZE}&page={page}",
        )
        for comment in comments:
            if (comment.get("user") or {}).get("type") != "Bot":
                continue
            found = MARKER_FIND.findall(comment.get("body") or "")
            if found:
                reason = found[-1]
        if len(comments) < PAGE_SIZE:
            return reason
    return reason


def goal_line_text(title: str, number: int, wording: str) -> str:
    """The sprint-goal line as S-1.85 writes it."""
    return f"מטרה בספרינט: {title} · {number}. {wording}"


def comment_text(reason: str, issue: dict) -> str:
    """The Hebrew comment for an invalid line: the reason, and what to do."""
    milestone = issue.get("milestone") or {}
    title = milestone.get("title", "")
    goals = sprint_goals(milestone.get("description")) or {}
    line = ""
    written = goal_lines(issue.get("body"))
    if reason == "old_wording" and written and written[0].number in goals:
        number = written[0].number
        line = goal_line_text(title, number, goals[number])
    parts = [
        f"**שורת המטרה בספרינט לא תקינה: {REASONS[reason]}.**",
        WHAT_TO_DO[reason].format(title=title, line=line),
    ]
    if goals and reason not in ("old_wording", "several_lines"):
        listed = "\n".join(f"{n}. {g}" for n, g in sorted(goals.items()))
        first = min(goals)
        parts.append(
            f"הצורה של השורה: `{goal_line_text(title, first, goals[first])}`\n\n"
            f"המטרות של **{title}**:\n{listed}"
        )
    parts.append(
        f"התווית `{LABEL}` יורדת לבד כשהשורה תקינה (השמירה על מטרות הספרינט, S-6.2)."
    )
    parts.append(MARKER.format(reason))
    return "\n\n".join(parts)


def has_label(issue: dict) -> bool:
    """Whether the issue carries needs:sprint-goal."""
    return LABEL in [label["name"] for label in issue.get("labels", [])]


def remove_label(repo: str, issue: dict) -> bool:
    """Take the label off when the issue has it; whether it was there."""
    if not has_label(issue):
        return False
    try:
        call("DELETE", f"repos/{repo}/issues/{issue['number']}/labels/{quote(LABEL)}")
    except GitHubError as error:
        # Someone took it off between the read and the write: the goal is reached.
        if "HTTP 404" not in str(error):
            raise
    return True


def guard(repo: str, number: int) -> str:
    """Check one issue and act on the answer; return the line to print."""
    issue = call("GET", f"repos/{repo}/issues/{number}")
    if issue.get("state") != "open" or "pull_request" in issue:
        return f"#{number}: not an open issue, left as it is"
    result = check(issue.get("body"), issue.get("milestone"))
    if result.valid:
        removed = remove_label(repo, issue)
        return f"#{number}: valid" + (f", {LABEL} removed" if removed else "")
    if result.reason == "superfluous":
        # Read again right before the write: a person may have edited the body, or put
        # the issue in a sprint, since. The line is deleted only if it is still out of
        # place in that fresh copy.
        fresh = call("GET", f"repos/{repo}/issues/{number}")
        body = fresh.get("body") or ""
        if check(body, fresh.get("milestone")).reason != "superfluous":
            return f"#{number}: changed meanwhile, left for its own run"
        call(
            "PATCH", f"repos/{repo}/issues/{number}", {"body": without_goal_lines(body)}
        )
        remove_label(repo, fresh)
        return f"#{number}: superfluous line deleted"
    # A comment is new when the issue was not marked (it was valid in between, or never
    # checked), or when the reason changed; the same reason on a marked issue is quiet.
    was_marked = has_label(issue)
    if not was_marked:
        call("POST", f"repos/{repo}/issues/{number}/labels", {"labels": [LABEL]})
    if was_marked and last_reason(repo, number) == result.reason:
        return f"#{number}: {result.reason}, labelled (same reason, no new comment)"
    call(
        "POST",
        f"repos/{repo}/issues/{number}/comments",
        {"body": comment_text(result.reason, issue)},
    )
    return f"#{number}: {result.reason}, labelled and commented"


def main(argv: list[str]) -> int:
    """Guards each issue named in argv; returns 1 when any of them failed."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("numbers", type=issue_number, nargs="+", help="issue numbers")
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    repo = args.repo or current_repo()
    failed = False
    for number in args.numbers:
        try:
            print(guard(repo, number))
        except GitHubError as error:
            failed = True
            print(f"::error::#{number}: {error}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
