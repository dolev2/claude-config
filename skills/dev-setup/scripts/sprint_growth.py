"""How much a sprint grew after it started (S-1.83): which issues entered it later.

Usage:
    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/sprint_growth.py"
    python "$S/sprint_growth.py" --milestone "חיסכון בטוקנים" --repo owner/name

Prints one JSON object: `sprint` (the milestone's title), `started_at` (when it became
the current sprint, or null when it has not yet), `total` (its issues, open and closed,
pull requests not counted) and `after_start` (the numbers of the issues that entered it
after it started). With no `--milestone`, the current sprint (sprint_rule.py); with no
current sprint, a line on stderr and exit 1.

A sprint becomes current when no lower open milestone has an open issue (S-1.2), so it
starts when the last issue of the milestones below it closed, open or closed milestones
alike, and never before it was created. An empty milestone is not current under S-1.2;
its creation stands in for the arrival of its first issue. An issue entered the sprint
at its last `milestoned` event to this title, or at its opening when no such event
exists. One that entered by `started_at` is part of the plan. The functions take REST
answers as they are, so dolev-hub's progress (S-1.17 there) loads them and counts the
same thing as the follow-up question.
"""

import argparse
import json
import sys

from gh_rest import api_list, current_repo
from sprint_rule import current_sprint


def is_issue(item: dict) -> bool:
    """True for an issue, False for a pull request in a REST issues list."""
    return "pull_request" not in item


def sprint_start(milestone: dict, earlier: list[dict]) -> str | None:
    """When `milestone` became the current sprint, as GitHub's ISO time, or None.

    `earlier` are the issues, open and closed, of every milestone numbered below it.
    An open one in an open milestone: the sprint has not started. Otherwise the newest
    closing among them, or the milestone's `created_at` when that is later.
    """
    issues = [item for item in earlier if is_issue(item)]
    if any(
        item.get("state") == "open"
        and (item.get("milestone") or {}).get("state", "open") == "open"
        for item in issues
    ):
        return None
    closings = [item["closed_at"] for item in issues if item.get("closed_at")]
    return max([milestone["created_at"], *closings])


def added_at(issue: dict, events: list[dict]) -> str:
    """When `issue` entered its milestone: its last `milestoned` event to that title.

    `events` are the issue's REST events. With no such event (GitHub keeps none for a
    milestone set some other way), the issue's `created_at`.
    """
    title = (issue.get("milestone") or {}).get("title")
    times = [
        event["created_at"]
        for event in events
        if event.get("event") == "milestoned"
        and (event.get("milestone") or {}).get("title") == title
    ]
    return max(times) if times else issue["created_at"]


def growth(
    milestone: dict,
    issues: list[dict],
    earlier: list[dict],
    events: dict[int, list[dict]],
) -> dict:
    """The sprint's growth: its title, start, total and the issues added after start.

    `issues` are the milestone's issues, open and closed; `events` maps an issue number
    to its REST events (a missing number reads as none).
    """
    started = sprint_start(milestone, earlier)
    own = [item for item in issues if is_issue(item)]
    after = (
        sorted(
            item["number"]
            for item in own
            if added_at(item, events.get(item["number"], [])) > started
        )
        if started
        else []
    )
    return {
        "sprint": milestone["title"],
        "started_at": started,
        "total": len(own),
        "after_start": after,
    }


def milestone_issues(repo: str, number: int) -> list[dict]:
    """Every issue and PR of milestone `number`, open and closed."""
    return api_list(f"repos/{repo}/issues?state=all&milestone={number}")


def pick_milestone(milestones: list[dict], title: str | None, repo: str) -> dict | None:
    """The milestone named `title`, or the current sprint's when `title` is None."""
    if title is None:
        title = current_sprint(api_list(f"repos/{repo}/issues?state=open"))
    return next((m for m in milestones if m["title"] == title), None)


def main(argv: list[str]) -> int:
    """Prints the growth of the sprint named in argv as JSON; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--milestone", help="the milestone's title; default: current")
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    repo = args.repo or current_repo()
    milestones = api_list(f"repos/{repo}/milestones?state=all")
    milestone = pick_milestone(milestones, args.milestone, repo)
    if milestone is None:
        print(f"no sprint: {args.milestone or 'no current sprint'}", file=sys.stderr)
        return 1
    earlier = [
        item
        for m in milestones
        if m["number"] < milestone["number"]
        for item in milestone_issues(repo, m["number"])
    ]
    issues = milestone_issues(repo, milestone["number"])
    events = {
        item["number"]: api_list(f"repos/{repo}/issues/{item['number']}/events")
        for item in issues
        if is_issue(item)
    }
    print(json.dumps(growth(milestone, issues, earlier, events), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
