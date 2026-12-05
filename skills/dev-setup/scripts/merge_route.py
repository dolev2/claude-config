"""Whether an issue's PR goes to Dolev for the merge, and why (S-1.98).

Run from anywhere inside the repo, with any Python 3.11+ (stdlib only) and a logged-in
`gh`:

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/merge_route.py" 12
    python "$S/merge_route.py" 12 --repo dolev2/claude-config

A PR ready to merge goes one of two ways: to Dolev, who decides as always (S-1.16), or
to the reviewer before the merge (S-1.99). Dolev gets, read from the issue and its
comments on GitHub:

1. `costs-money`: the issue carries the label (S-1.7).
2. `follow-up-undecided`: a follow-up task in a hand-off (any round's) whose key has no
   decision line `<!-- follow-up: <key> -->` in a comment that is not a hand-off
   (follow-ups.md; the key and the parsing are follow_ups.py's). A task opened in Triage
   with no one in the chat has no such line: it was not asked yet.
3. `no-hand-off`: no comment has the heading `#### משימות המשך`. Without one there is no
   way to know there are no tasks, so the PR goes to Dolev, as before.

Items 3-4 of the part (the reviewer passed it on, or did not run) are the reviewer's
own result (#728); this script does not read them. route() is pure, so the reviewer
and the guard call it directly instead of copying the rule.

Prints JSON: {issue, route: "dolev" | "reviewer", reasons: [{code, message, ...}]}.
A follow-up reason also has `key` and `text` (the task's first 80 characters).
Exit 0 with either route; 2 on bad arguments.
"""

import argparse
import json
import sys

from follow_ups import asked_keys, hand_off_lines, items, task_key
from gh_rest import api, api_list, current_repo

COSTS_MONEY = "costs-money"
SNIPPET = 80


def labels_of(issue: dict) -> set[str]:
    return {label["name"] for label in issue.get("labels") or []}


def undecided(number: int, comments: list[dict]) -> tuple[bool, list[dict]]:
    """(any hand-off, the tasks with no decision), each task once, in order."""
    decided = {key for issue, key in asked_keys(comments) if issue == number}
    found, seen, any_hand_off = [], set(), False
    for comment in comments:
        lines = hand_off_lines(comment.get("body") or "")
        if lines is None:
            continue
        any_hand_off = True
        for text in items(lines):
            key = task_key(text)
            if key in decided or key in seen:
                continue
            seen.add(key)
            found.append({"key": key, "text": text[:SNIPPET]})
    return any_hand_off, found


def route(issue: dict, comments: list[dict]) -> dict:
    """The route of the issue's PR and the reasons it goes to Dolev, from REST data.

    `comments` are the issue's own; each needs `issue_url` and `body`.
    """
    number = issue["number"]
    reasons = []
    if COSTS_MONEY in labels_of(issue):
        reasons.append(
            {"code": COSTS_MONEY, "message": "המשימה עולה כסף (התווית costs-money)."}
        )
    any_hand_off, tasks = undecided(number, comments)
    if not any_hand_off:
        reasons.append(
            {
                "code": "no-hand-off",
                "message": "אין הערת מסירה עם הכותרת של משימות ההמשך,"
                " ולכן אי אפשר לדעת שאין משימות.",
            }
        )
    for task in tasks:
        message = f"משימת המשך שדולב עוד לא החליט עליה: {task['text']}"
        reasons.append({"code": "follow-up-undecided", "message": message} | task)
    return {
        "issue": number,
        "route": "dolev" if reasons else "reviewer",
        "reasons": reasons,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("issue", type=int, help="the issue number")
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    repo = args.repo or current_repo()
    issue = api(f"repos/{repo}/issues/{args.issue}")
    comments = api_list(f"repos/{repo}/issues/{args.issue}/comments")
    print(json.dumps(route(issue, comments), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
