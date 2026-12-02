"""The pipeline's one rule for the current sprint, shared by every script that needs it.

The current sprint is the open milestone with the lowest number that still has an open
issue (../reference/pipeline.md, "ספרינטים"). A pull request does not count: GitHub's
`milestone.open_issues` counts open PRs too, so a sprint whose last issue closed while a
PR stayed open would still read as current there (claude-config #164).

The milestone named TRIAGE is never the current sprint, even when it is the only one
with open issues: it holds what Dolev has not placed in a real sprint yet (S-1.86).

rank_issues.py and pipeline_info.py both call this function.
"""

TRIAGE = "Triage"
TRIAGE_DESCRIPTION = "1. כל משימה כאן משובצת בספרינט אמיתי."


def current_sprint(issues: list[dict]) -> str | None:
    """Title of the current sprint among `issues`, or None when no milestone qualifies.

    `issues` are open issues, as REST items or as the GraphQL-shaped nodes of
    gh_rest.py: each with a `milestone` of `number`, `title` and `state` (in any case),
    or None. Items that are pull requests, or that are not open, are skipped.
    """
    milestones = {
        m["number"]: m["title"]
        for item in issues
        if "pull_request" not in item
        and str(item.get("state", "open")).lower() == "open"
        and (m := item.get("milestone"))
        and str(m["state"]).lower() == "open"
        and m["title"] != TRIAGE
    }
    return milestones[min(milestones)] if milestones else None
