"""The one check of an issue's sprint-goal line (S-6.1): valid, or why not.

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/goal_line.py" 657            # one issue
    python "$S/goal_line.py" 657 658 --repo owner/name

Prints one JSON object per issue, a list: {number, valid, reason, label}. reason is one
of REASONS' keys, or null when the line is valid. A closed issue is left out of the
list, and the command exits 2: the spec checks open issues only.

check() is the rule itself, with no network: the guards of S-6.2 and S-6.3, the skills,
`status` and dolev-hub all read the line through it, and none keeps a rule of its own.
A line is valid only when its name, number and wording are the milestone's as they are
now; an old name is never accepted by its number.
"""

import argparse
import json
import re
import sys
from typing import NamedTuple

from gh_rest import api, current_repo
from issue_body import NUMBERED, goal_lines
from sprint_rule import TRIAGE

# The eight reasons of S-6.1, in its order, with the Hebrew label the guards comment.
REASONS = {
    "missing": "חסרה",
    "old_name": "שם ישן",
    "no_such_goal": "מטרה שלא קיימת",
    "old_wording": "נוסח ישן",
    "no_goal": "בלי מטרה",
    "several_lines": "כמה שורות",
    "sprint_without_goals": "ספרינט בלי מטרות",
    "superfluous": "שורה מיותרת",
}
# At most one opening sentence before the numbered goals (S-1.85, S-6.5).
MAX_OPENING_LINES = 1
NUMBERED_START = re.compile(r"^\d+\.")


class GoalCheck(NamedTuple):
    """The answer for one issue: valid, or the reason (a REASONS key) it is not.
    number is the goal the valid line points at; None otherwise."""

    valid: bool
    reason: str | None = None
    number: int | None = None


def sprint_goals(description: str | None) -> dict[int, str] | None:
    """The numbered goals of a milestone's description, or None when it has none:
    empty, more than one opening line, or a broken goal before the list.

    The list ends at its first line that is not a goal, and nothing after it counts:
    a cloud session adds its signature to every description it writes (Dolev,
    3.12.2026: what decides is whether there is a goal and whether the line matches it).
    """
    goals: dict[int, str] = {}
    opening = 0
    for line in (description or "").splitlines():
        line = line.strip()
        if not line:
            continue
        match = NUMBERED.match(line)
        if match:
            goals.setdefault(int(match[1]), match[2].strip())
        elif goals:
            break
        elif NUMBERED_START.match(line):
            return None
        else:
            opening += 1
            if opening > MAX_OPENING_LINES:
                return None
    return goals or None


def is_sprint(milestone: dict | None) -> bool:
    """Whether the issue's milestone is an open sprint that is not Triage."""
    return (
        milestone is not None
        and milestone.get("state", "open") == "open"
        and milestone.get("title") != TRIAGE
    )


def check(body: str | None, milestone: dict | None) -> GoalCheck:
    """Whether an open issue's sprint-goal line is valid (S-6.1), and if not, why.

    milestone is the issue's milestone as GitHub returns it (title, state,
    description), or None. When several reasons hold, the first in this order wins:
    superfluous, several_lines, sprint_without_goals, missing, old_name, no_goal,
    no_such_goal, old_wording.
    """
    lines = goal_lines(body)
    if not is_sprint(milestone):
        return GoalCheck(False, "superfluous") if lines else GoalCheck(True)
    if len(lines) > 1:
        return GoalCheck(False, "several_lines")
    goals = sprint_goals(milestone.get("description"))
    if goals is None:
        return GoalCheck(False, "sprint_without_goals")
    if not lines:
        return GoalCheck(False, "missing")
    line = lines[0]
    if line.sprint != milestone.get("title", "").strip():
        return GoalCheck(False, "old_name")
    if line.number is None:
        return GoalCheck(False, "no_goal")
    if line.number not in goals:
        return GoalCheck(False, "no_such_goal")
    if line.wording.strip() != goals[line.number]:
        return GoalCheck(False, "old_wording")
    return GoalCheck(True, number=line.number)


def goal_line_text(title: str, number: int, wording: str) -> str:
    """The sprint-goal line as S-1.85 writes it."""
    return f"מטרה בספרינט: {title} · {number}. {wording}"


def report(issue: dict) -> dict:
    """The JSON object printed for one issue."""
    result = check(issue.get("body"), issue.get("milestone"))
    return {
        "number": issue["number"],
        "valid": result.valid,
        "reason": result.reason,
        "label": REASONS.get(result.reason) if result.reason else None,
    }


def issue_number(text: str) -> int:
    """The issue number from `42` or `#42`; argparse turns a ValueError into exit 2."""
    number = int(text.lstrip("#"))
    if number <= 0:
        raise ValueError(text)
    return number


def main(argv: list[str]) -> int:
    """Prints the check of each issue named in argv; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("numbers", type=issue_number, nargs="+", help="issue numbers")
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    repo = args.repo or current_repo()
    issues = [api(f"repos/{repo}/issues/{number}") for number in args.numbers]
    results = [report(i) for i in issues if i.get("state") == "open"]
    print(json.dumps(results, ensure_ascii=False, indent=2))
    closed = [f"#{i['number']}" for i in issues if i.get("state") != "open"]
    if closed:
        print(f"Not open, not checked (S-6.1): {', '.join(closed)}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
