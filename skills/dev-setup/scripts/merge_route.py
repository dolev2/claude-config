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
4. `hand-off-gap`: a hand-off follow_ups.py cannot read (the heading with no task and no
   "אין משימות המשך", or a task with no kind). It never comes up in a window, so no
   decision line can be written for it: the PR goes to Dolev, who fixes the hand-off.

`--spec` is a spec PR's issue (dev-spec step 9): a proposal gets no hand-off, so only
`costs-money` is read.

Items 3-4 of the part (the reviewer passed it on, or did not run) are the reviewer's
own result (#728); this script does not read them. route() is pure, so the reviewer
and the guard call it directly instead of copying the rule.

Prints JSON: {issue, route: "dolev" | "reviewer", reasons: [{code, message, ...}],
line}. A follow-up reason also has `key` and `text` (the task's first 80 characters).
`line` is the one line of the message before the merge's permission window: the
reasons, or, with none, that the PR comes to Dolev only because the reviewer is not
there yet (#728).
Exit 0 with either route; 2 on bad arguments.
"""

import argparse
import json
import sys

from follow_ups import asked_keys, hand_off
from gh_rest import api, api_list, current_repo

COSTS_MONEY = "costs-money"
SNIPPET = 80
NO_REVIEWER = (
    "אין סיבה שמחזיקה את ה-PR אצל דולב, והוא מגיע אליו רק כי הסוקר שלפני המיזוג"
    " עוד לא קיים (#728)."
)


def labels_of(issue: dict) -> set[str]:
    """The names of the issue's labels."""
    return {label["name"] for label in issue.get("labels") or []}


def follow_up_reasons(number: int, comments: list[dict]) -> list[dict]:
    """The hand-off reasons: none, gaps, and tasks with no decision, each once.

    The tasks and gaps are follow_ups.py's, so a task this script holds is one the
    window can ask about.
    """
    decided = {key for issue, key in asked_keys(comments) if issue == number}
    reasons, seen, any_hand_off = [], set(), False
    for comment in comments:
        read = hand_off(number, comment)
        if read is None:
            continue
        any_hand_off = True
        tasks, gaps = read
        for found in gaps:
            if found["message"] not in seen:
                seen.add(found["message"])
                reasons.append({"code": "hand-off-gap", "message": found["message"]})
        for task in tasks:
            if task["key"] in decided or task["key"] in seen:
                continue
            seen.add(task["key"])
            text = task["text"][:SNIPPET]
            message = f"משימת המשך שדולב עוד לא החליט עליה: {text}"
            reasons.append(
                {"code": "follow-up-undecided", "message": message}
                | {"key": task["key"], "text": text}
            )
    if not any_hand_off:
        message = (
            "אין הערת מסירה עם הכותרת של משימות ההמשך, ולכן אי אפשר לדעת שאין משימות."
        )
        reasons.append({"code": "no-hand-off", "message": message})
    return reasons


def route(issue: dict, comments: list[dict], spec: bool = False) -> dict:
    """The route of the issue's PR and the reasons it goes to Dolev, from REST data.

    `comments` are the issue's own; each needs `issue_url` and `body`. `spec`: the
    issue of a spec PR, which has no hand-off to read.
    """
    number = issue["number"]
    reasons = []
    if COSTS_MONEY in labels_of(issue):
        message = "המשימה עולה כסף (התווית costs-money)."
        reasons.append({"code": COSTS_MONEY, "message": message})
    if not spec:
        reasons += follow_up_reasons(number, comments)
    line = " ".join(reason["message"] for reason in reasons) or NO_REVIEWER
    return {
        "issue": number,
        "route": "dolev" if reasons else "reviewer",
        "reasons": reasons,
        "line": line,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("issue", type=int, help="the issue number")
    parser.add_argument(
        "--spec", action="store_true", help="the issue of a spec PR: no hand-off"
    )
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    repo = args.repo or current_repo()
    issue = api(f"repos/{repo}/issues/{args.issue}")
    comments = (
        [] if args.spec else api_list(f"repos/{repo}/issues/{args.issue}/comments")
    )
    result = route(issue, comments, spec=args.spec)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
