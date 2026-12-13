"""Does, for the current sprint, what the pipeline's workflows do, so nothing waits on
GitHub Actions (S-1.113): they may not run while the account's billing is blocked.

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/sprint_upkeep.py"                  # the current sprint
    python "$S/sprint_upkeep.py" --repo owner/name

Two jobs, the same rules as the workflows they back up:
1. An issue of the sprint closed as "completed" that still has another status label
   (closed by hand, with no merge) gets status:done, by the close-out action's rule.
2. Every open issue of the sprint goes through the sprint-goal guard (S-6.2), as
   sprint-goal-guard.yml does on each change. The guard's own rules keep a second run
   quiet: a label already right stays, and the same reason gets no second comment.

dev-next and the orchestrator run it right after close_parents.py. It prints one line
per issue it changed, and nothing when nothing changed. Exit 0 is done, 1 is GitHub not
read or not written (the lines before it still hold), 2 is bad arguments.
"""

import argparse
import sys
from collections.abc import Iterator

from close_parents import DONE_LABEL, mark_done, status_labels
from gh_rest import api_list, current_repo
from sprint_goal_guard import GitHubError, guard
from sprint_rule import current_sprint

# Guard lines that report no change: they stay out of the output.
QUIET_ENDINGS = (": valid", ": not an open issue, left as it is")


def sprint_milestone(open_issues: list[dict]) -> int | None:
    """The number of the current sprint's milestone, or None when there is none."""
    title = current_sprint(open_issues)
    for issue in open_issues:
        milestone = issue.get("milestone") or {}
        if title and milestone.get("title") == title:
            return milestone["number"]
    return None


def needs_done(issue: dict) -> bool:
    """Whether a closed issue was completed but still carries an earlier status.

    The rule of the close-out action (`actions/close-out/close_out.py`,
    `needs_done_label`): closed as completed, a pipeline issue (a status:* label or
    `decision`), and no status:done yet.
    """
    names = [label["name"] for label in issue.get("labels", [])]
    is_pipeline_issue = "decision" in names or bool(status_labels(issue))
    return (
        "pull_request" not in issue
        and (issue.get("state_reason") or "").lower() == "completed"
        and is_pipeline_issue
        and DONE_LABEL not in names
    )


def close_out(repo: str, milestone: int) -> Iterator[str]:
    """Give status:done to the sprint's completed issues that lack it.

    Yields each issue's line right after its write, so a later failure still leaves
    the lines of what already changed.
    """
    closed = api_list(f"repos/{repo}/issues?milestone={milestone}&state=closed")
    for issue in sorted(closed, key=lambda item: item["number"]):
        if needs_done(issue):
            mark_done(repo, issue)
            yield f"#{issue['number']} {issue['title']}: קיבל {DONE_LABEL}"


def guard_goals(repo: str, open_issues: list[dict], milestone: int) -> Iterator[str]:
    """Run the goal guard on each open issue of the sprint; yield each line that
    changed something, right after that issue's run."""
    numbers = sorted(
        issue["number"]
        for issue in open_issues
        if "pull_request" not in issue
        and (issue.get("milestone") or {}).get("number") == milestone
    )
    for number in numbers:
        line = guard(repo, number)
        if not line.endswith(QUIET_ENDINGS):
            yield line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return 2 if stop.code else 0
    try:
        repo = args.repo or current_repo()
        open_issues = api_list(f"repos/{repo}/issues?state=open")
        milestone = sprint_milestone(open_issues)
        if milestone is None:
            return 0
        for line in close_out(repo, milestone):
            print(line, flush=True)
        for line in guard_goals(repo, open_issues, milestone):
            print(f"מטרת הספרינט: {line}", flush=True)
    except (SystemExit, GitHubError) as stop:
        print(getattr(stop, "code", None) or stop, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
