"""The guard of an issue's sprint-goal line (S-6.2, S-6.3): check, mark, or clean up.

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/sprint_goal_guard.py" 658 --repo owner/name
    python "$S/sprint_goal_guard.py" 658 659 660      # each issue on its own
    python "$S/sprint_goal_guard.py" --milestone 12   # every open issue of a sprint

Runs from the shared action actions/sprint-goal-guard on every change to an issue (it
enters a milestone, leaves one, its body is edited, it is reopened, or the label bug or
process is added or removed, S-6.2: the instruction depends on the kind), and on
every change to a sprint (its title or description is edited, it is closed or reopened,
S-6.3): then each open issue of the milestone is guarded the same way. The rule itself
is goal_line.check (S-6.1); this script only acts on its answer:
1. valid: the needs:sprint-goal label comes off, if it was there;
2. superfluous: the goal lines are deleted from the body, with no label and no comment;
3. any other reason: the label goes on, with one Hebrew comment on what to do. The same
   reason with the same instruction, while the issue is still marked, adds no comment;
   another reason or another instruction (a sprint renamed again) does, and so does a
   new marking after the line was valid in between.

It knows its own comments by their content, from any account (S-6.7): run by Actions it
writes as a bot, run from a computer or a cloud session it writes as a person.

It never picks a goal, writes a line, or changes a milestone. A closed issue is left as
it is. One issue that fails does not stop the others; the exit code is then 1, and the
run is red in the Actions tab.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from urllib.parse import quote

from cloud_signature import unsigned
from gh_rest import current_repo
from goal_line import REASONS, check, goal_line_text, issue_number, sprint_goals
from issue_body import goal_lines, without_goal_lines

LABEL = "needs:sprint-goal"
# A hidden marker at the end of each comment of the guard, with the reason it was
# written for and a short fingerprint of the text above it: the next run reads it to
# tell the same reason and instruction from a new one. A comment is the guard's own only
# when its whole text gives the fingerprint written in it: not by its account, which may
# be a person's, and not by the marker alone, which a quote copies too. A comment
# written before the fingerprint has the reason alone, and gets the fingerprint its text
# has now.
MARKER = "<!-- sprint-goal-guard: {} {} -->"
EXPLANATION = re.compile(
    r"(?P<text>.*)\n\n<!-- sprint-goal-guard: \w+(?: (?P<printed>\w+))? -->", re.DOTALL
)
FINGERPRINT_LENGTH = 8
PAGE_SIZE = 100
# How every explanation opens.
OPENING = "**שורת המטרה בספרינט לא תקינה: "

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


# A bug and a process task always enter the current sprint (S-1.2), so for them the
# no_goal instruction does not offer another sprint (S-1.85).
NO_GOAL_CURRENT_SPRINT_ONLY = (
    "השורה לא מצביעה על מטרה ממוספרת. לבחור מטרה של הספרינט, "
    "ואם אף אחת לא מתאימה: מטרה חדשה בסוף הרשימה."
)
CURRENT_SPRINT_ONLY_LABELS = ("bug", "process")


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


def own_fingerprint(body: str) -> str | None:
    """The fingerprint of the explanation a comment is, or None when the comment is not
    one the guard wrote: a quote, a part of one, or one with words added to it."""
    text = body.replace("\r\n", "\n").rstrip()
    found = EXPLANATION.fullmatch(unsigned(text))
    if not found:
        return None
    printed = fingerprint(found["text"])
    if found["printed"] is None:
        # Nothing to check the text against: it has to open as an explanation does.
        return printed if found["text"].startswith(OPENING) else None
    return printed if found["printed"] == printed else None


def last_explanation(repo: str, number: int) -> str | None:
    """The fingerprint of the guard's newest explanation on the issue, or None."""
    last = None
    for page in range(1, 1000):
        comments = call(
            "GET",
            f"repos/{repo}/issues/{number}/comments?per_page={PAGE_SIZE}&page={page}",
        )
        for comment in comments:
            last = own_fingerprint(comment.get("body") or "") or last
        if len(comments) < PAGE_SIZE:
            break
    return last


def milestone_issues(repo: str, milestone: int) -> list[int]:
    """The numbers of the open issues of a milestone, open or closed, without PRs."""
    numbers = []
    for page in range(1, 1000):
        issues = call(
            "GET",
            f"repos/{repo}/issues?milestone={milestone}&state=open"
            f"&per_page={PAGE_SIZE}&page={page}",
        )
        numbers += [i["number"] for i in issues if "pull_request" not in i]
        if len(issues) < PAGE_SIZE:
            break
    return numbers


def fingerprint(text: str) -> str:
    """A short fingerprint of a comment's text, to tell one instruction from another."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:FINGERPRINT_LENGTH]


def has_current_sprint_only_label(issue: dict) -> bool:
    """Whether the issue is a bug or a process task, which never leave the sprint."""
    names = {label["name"] for label in issue.get("labels", [])}
    return bool(names & set(CURRENT_SPRINT_ONLY_LABELS))


def comment_text(reason: str, issue: dict) -> str:
    """The Hebrew comment for an invalid line: the reason, and what to do; no marker."""
    milestone = issue.get("milestone") or {}
    title = milestone.get("title", "")
    goals = sprint_goals(milestone.get("description")) or {}
    line = ""
    written = goal_lines(issue.get("body"))
    if reason == "old_wording" and written and written[0].number in goals:
        number = written[0].number
        line = goal_line_text(title, number, goals[number])
    what_to_do = WHAT_TO_DO[reason]
    if reason == "no_goal" and has_current_sprint_only_label(issue):
        what_to_do = NO_GOAL_CURRENT_SPRINT_ONLY
    parts = [
        f"{OPENING}{REASONS[reason]}.**",
        what_to_do.format(title=title, line=line),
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
    # checked), or when the reason or its instruction changed (a sprint renamed again);
    # the same reason with the same instruction on a marked issue is quiet.
    text = comment_text(result.reason, issue)
    printed = fingerprint(text)
    was_marked = has_label(issue)
    if not was_marked:
        call("POST", f"repos/{repo}/issues/{number}/labels", {"labels": [LABEL]})
    # The reason is the first line of the text, so the fingerprint covers it too.
    if was_marked and last_explanation(repo, number) == printed:
        return f"#{number}: {result.reason}, labelled (same reason, no new comment)"
    call(
        "POST",
        f"repos/{repo}/issues/{number}/comments",
        {"body": text + "\n\n" + MARKER.format(result.reason, printed)},
    )
    return f"#{number}: {result.reason}, labelled and commented"


def main(argv: list[str]) -> int:
    """Guards each issue named in argv, or each open issue of --milestone; returns 1
    when any of them failed, or the milestone's issues could not be read."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("numbers", type=issue_number, nargs="*", help="issue numbers")
    parser.add_argument(
        "--milestone",
        type=issue_number,
        help="a milestone's number: guard every open issue of it (S-6.3)",
    )
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    if bool(args.numbers) == (args.milestone is not None):
        parser.error("give issue numbers or --milestone, one of the two")
    repo = args.repo or current_repo()
    numbers = args.numbers
    if args.milestone is not None:
        try:
            numbers = milestone_issues(repo, args.milestone)
        except GitHubError as error:
            print(f"::error::milestone {args.milestone}: {error}", file=sys.stderr)
            return 1
        if not numbers:
            print(f"milestone {args.milestone}: no open issues, nothing to check")
    failed = False
    for number in numbers:
        try:
            print(guard(repo, number))
        except GitHubError as error:
            failed = True
            print(f"::error::#{number}: {error}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
