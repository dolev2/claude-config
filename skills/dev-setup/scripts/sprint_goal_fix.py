"""Completes the sprint-goal line the guard marked (S-6.4): rewrite it, or hand Claude
the goals to choose from.

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/sprint_goal_fix.py"                  # every marked issue of the sprint
    python "$S/sprint_goal_fix.py" 12 13            # only these
    python "$S/sprint_goal_fix.py" 12 --goal 2      # write goal 2 of #12's sprint

Prints a JSON list, one object per issue: {number, reason, action, ...}. The action:
1. rewritten, with line: case 1 of S-6.4. The reason is old_name or old_wording and the
   line's goal number is still in the sprint's description: the line is written again
   from the milestone, with no question.
2. choose, with goals ({number: wording}) and current_sprint_only (bug, process or
   null): case 2. No goal fits the line: Claude picks one by pipeline.md, "מטרות
   הספרינט", and writes it with --goal; or asks Dolev.
3. sprint_goals, with milestone ({number, title, description}): case 3, the sprint has
   no goals at all (sprint_without_goals).
4. valid: the line is fine, and the guard takes the label off. superfluous: left to the
   guard, which deletes the line.
5. changed: the issue changed since it was read, so nothing was written; no_context:
   its body has no context section to write in. Both are printed, never written.

The rule itself is goal_line.check (S-6.1). The script writes only the goal line, in the
issue's context section: every other character of the body stays, so a Plan, a status or
a section a person wrote does not change (issue_body.with_goal_line). It never puts the
label on: the guard does (S-6.2). Before each write the issue is read again and checked
again, like the guard does before it deletes. A line that is valid once written takes
the label off here too, so the issue is free at once, with or without the workflow
(S-1.113).

--goal K needs exactly one issue, open, in an open sprint whose description has goal K;
otherwise it exits 2 with no write. Exit 0 otherwise; 1 when a call to GitHub failed on
one issue (the others go on); 2 on a wrong input.
"""

import argparse
import json
import sys

import sprint_goal_guard
from gh_rest import current_repo, open_issue_nodes
from goal_line import check, goal_line_text, is_sprint, issue_number, sprint_goals
from issue_body import goal_lines, with_goal_line
from rank_issues import current_sprint
from sprint_goal_guard import CURRENT_SPRINT_ONLY_LABELS, LABEL, GitHubError, call

CHOOSE_REASONS = ("missing", "no_such_goal", "no_goal", "several_lines", "old_name")


def label_names(issue: dict) -> set[str]:
    """The names of the issue's labels."""
    return {label["name"] for label in issue.get("labels", [])}


def classify(issue: dict) -> dict:
    """What to do with one open issue: {number, reason, action, ...}; no network."""
    milestone = issue.get("milestone")
    result = check(issue.get("body"), milestone)
    base = {"number": issue["number"], "reason": result.reason}
    if result.valid:
        return base | {"action": "valid"}
    if result.reason == "superfluous":
        return base | {"action": "superfluous"}
    if result.reason == "sprint_without_goals":
        keys = ("number", "title", "description")
        return base | {
            "action": "sprint_goals",
            "milestone": {k: milestone.get(k) for k in keys},
        }
    goals = sprint_goals(milestone.get("description")) or {}
    written = goal_lines(issue.get("body"))
    number = written[0].number if len(written) == 1 else None
    if result.reason in ("old_name", "old_wording") and number in goals:
        line = goal_line_text(milestone["title"].strip(), number, goals[number])
        return base | {"action": "rewritten", "line": line}
    only = next(
        (n for n in CURRENT_SPRINT_ONLY_LABELS if n in label_names(issue)), None
    )
    return base | {"action": "choose", "goals": goals, "current_sprint_only": only}


def write_line(repo: str, issue: dict, line: str) -> dict | None:
    """Write `line` as the issue's one goal line, after reading it again.

    Returns None when written, else the classification of the fresh copy that stopped
    it: the issue changed (the body is not the one that was read), or it has no context
    section.
    """
    number = issue["number"]
    fresh = call("GET", f"repos/{repo}/issues/{number}")
    if fresh.get("state") != "open" or fresh.get("body") != issue.get("body"):
        return classify(fresh) | {"action": "changed"}
    body = with_goal_line(fresh.get("body") or "", line)
    if body is None:
        return classify(fresh) | {"action": "no_context"}
    call("PATCH", f"repos/{repo}/issues/{number}", {"body": body})
    if check(body, fresh.get("milestone")).valid:
        sprint_goal_guard.remove_label(repo, fresh)
    return None


def complete(repo: str, number: int) -> dict:
    """Classify one issue, and write the line when the case is case 1."""
    issue = call("GET", f"repos/{repo}/issues/{number}")
    if issue.get("state") != "open" or "pull_request" in issue:
        return {"number": number, "reason": None, "action": "not_open"}
    answer = classify(issue)
    if answer["action"] != "rewritten":
        return answer
    return write_line(repo, issue, answer["line"]) or answer


def write_goal(repo: str, number: int, goal: int) -> dict:
    """--goal: write goal `goal` of the issue's sprint; ValueError when it cannot be."""
    issue = call("GET", f"repos/{repo}/issues/{number}")
    milestone = issue.get("milestone")
    if issue.get("state") != "open" or "pull_request" in issue:
        raise ValueError(f"#{number} is not an open issue")
    if not is_sprint(milestone):
        raise ValueError(f"#{number} is not in an open sprint")
    goals = sprint_goals(milestone.get("description")) or {}
    if goal not in goals:
        raise ValueError(f"the sprint {milestone['title']} has no goal {goal}")
    line = goal_line_text(milestone["title"].strip(), goal, goals[goal])
    stopped = write_line(repo, issue, line)
    if stopped:
        return stopped
    return {"number": number, "reason": None, "action": "written", "line": line}


def marked_numbers(repo: str) -> list[int]:
    """The open issues of the current sprint that carry needs:sprint-goal."""
    nodes = open_issue_nodes(repo)
    sprint = current_sprint(nodes)
    return [
        n["number"]
        for n in nodes
        if n["milestone"]
        and n["milestone"]["title"] == sprint
        and LABEL in [label["name"] for label in n["labels"]["nodes"]]
    ]


def main(argv: list[str]) -> int:
    """Prints the answer for each issue; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("numbers", type=issue_number, nargs="*", help="issue numbers")
    parser.add_argument(
        "--goal", type=int, metavar="K", help="write goal K (one issue)"
    )
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    if args.goal is not None and len(args.numbers) != 1:
        parser.error("--goal needs exactly one issue number")
    repo = args.repo or current_repo()
    results, failed = [], False
    try:
        numbers = args.numbers or marked_numbers(repo)
    except SystemExit as error:  # gh_rest exits with gh's message
        print(f"::error::{error}", file=sys.stderr)
        return 1
    for number in numbers:
        try:
            if args.goal is None:
                results.append(complete(repo, number))
            else:
                results.append(write_goal(repo, number, args.goal))
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        except GitHubError as error:
            failed = True
            print(f"::error::#{number}: {error}", file=sys.stderr)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
