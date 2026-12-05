"""The approved proposals of a sprint and the stage of each, for sprint_state.py.

S-2.14 (claude-config #296): a backlog proposal Dolev put in the sprint's milestone is
approved for a spec, with no new label (docs/decisions/334-open-part-is-a-task-not-a-
proposal.md, which replaces 296). The orchestrator sends it a spec child before any
other child, one at a time, since every spec child writes the repo's one spec file and
its table of contents.

The stage of a proposal is read from the spec PRs that reference it (`claude/spec-*`,
`Refs #N`), which sprint_github.spec_prs() reads; here they are passed in, so the logic
is tested without a network:

    waiting    no open or merged spec PR, and no child: it gets a spec child
    writing    a child is working on it (--claimed)
    questions  an open spec PR whose "שאלות פתוחות" section has an unticked box
    review     an open spec PR with no open question: in the merge queue
    replan     an open spec part already names it (`פתוח (#N)`), and no open spec PR:
               it is that part's task, sent back to the backlog by the planning gate
               before the part existed. Not broken down and no spec child: the
               orchestrator asks Dolev to send it back to planning (#334)
    breakdown  a merged spec PR, and the proposal is still open: it waits to be
               broken down, which the orchestrator does with no question (S-1.66)
"""

from collections.abc import Callable

from dependency_order import dependency_order
from open_questions import open_questions
from rank_issues import parse_issue
from sprint_github import SPEC_BRANCH

BACKLOG = "backlog"
SPEC_PROMPT = "תכתוב אפיון ל-#{}"
# A spec in these stages is being written: its open PR, or a child, holds the file.
IN_FLIGHT = ("writing", "questions", "review")


def is_proposal(node: dict, sprint: str) -> bool:
    """An approved proposal: open, `status:backlog`, in the sprint's milestone.

    Not a bug (it points at the part it breaks), not an umbrella (its sub-issues are
    the work, as #221 is), and not costs-money. An issue the planning gate sent back
    to the backlog with its milestone kept is one too (Dolev's answer on #296).
    """
    issue = parse_issue(node)
    return (
        issue.milestone == sprint
        and issue.status == BACKLOG
        and issue.kind != "bug"
        and not issue.umbrella
        and not issue.costs_money
        and not issue.paused
    )


def has_open_question(pr_body: str) -> bool:
    """True when the PR body's "שאלות פתוחות" section holds an open question.

    The same reader as the gate's (S-1.75), so the two never disagree.
    """
    return bool(open_questions(pr_body, boxes_only=True))


def stage(
    prs: list[dict], is_claimed: bool, parts: list[str] | None = None
) -> tuple[str, dict | None]:
    """(stage, the spec PR it is read from or None), from the proposal's spec PRs.

    `prs` are [{number, state, branch, body, headSha}], state "open", "merged" or
    "closed". A PR closed without a merge counts for nothing: the proposal waits again.
    `parts` are the open spec parts whose status line names the issue.
    """
    specs = [pr for pr in prs if pr["branch"].startswith(SPEC_BRANCH)]
    open_pr = next((pr for pr in specs if pr["state"] == "open"), None)
    merged = next((pr for pr in specs if pr["state"] == "merged"), None)
    if is_claimed:
        return "writing", open_pr
    if open_pr:
        return (
            "questions" if has_open_question(open_pr["body"]) else "review"
        ), open_pr
    if parts:
        return "replan", None
    if merged:
        return "breakdown", merged
    return "waiting", None


def proposals(
    nodes: list[dict],
    sprint: str,
    claimed: list[int],
    spec_prs_of: Callable[[int], list[dict]],
    open_parts: dict[int, list[str]] | None = None,
) -> tuple[list[dict], list[list[int]]]:
    """(every approved proposal of the sprint, the cycles among them).

    Each proposal is {number, title, stage, pr, head_sha, parts, waits_on}, with
    `parts` the open spec parts that name it (`open_parts`, by issue) and `waits_on`
    its open blockers that are approved proposals too, outside its own cycle (the
    cycle is named once, in the cycles). They come in the order of
    S-2.27 (dependency_order.py): a blocker before what waits on it, then by number.
    A blocked proposal only moves down: its spec does not wait for its blockers' code.
    """
    open_parts = open_parts or {}
    approved = {
        node["number"]: parse_issue(node) for node in nodes if is_proposal(node, sprint)
    }
    titles = {node["number"]: node["title"] for node in nodes}

    def waits_on(number: int) -> list[int]:
        return [b for b in approved[number].open_blockers if b in approved]

    order, cycles = dependency_order(approved, waits_on)
    cycle_of = {number: set(group) for group in cycles for number in group}
    found = []
    for number in order:
        parts = open_parts.get(number, [])
        name, pr = stage(spec_prs_of(number), number in claimed, parts)
        found.append(
            {
                "number": number,
                "title": titles[number],
                "stage": name,
                "pr": pr["number"] if pr else None,
                "head_sha": pr["headSha"] if pr else None,
                "parts": parts,
                "waits_on": [
                    b for b in waits_on(number) if b not in cycle_of.get(number, ())
                ],
            }
        )
    return found, cycles


def spec_split(found: list[dict], spec_file: str) -> tuple[list[dict], list[dict]]:
    """(dispatch, held_by_overlap) of the proposals waiting for a spec child.

    One spec at a time: two would write the same file and table of contents and meet
    in a rebase conflict. `found` comes in the order of S-2.27, so the first one
    waiting is the one the others wait on. While one is in flight (a child writing
    it, or its PR still open), every waiting one is held.
    """
    writing = [p["number"] for p in found if p["stage"] in IN_FLIGHT]
    dispatch, held = [], []
    for proposal in (p for p in found if p["stage"] == "waiting"):
        if writing:
            held.append(
                {"number": proposal["number"], "with": writing, "files": [spec_file]}
            )
            continue
        writing = [proposal["number"]]
        dispatch.append(
            {
                "number": proposal["number"],
                "title": proposal["title"],
                "status": "spec",
                "kind": None,
                "waiting": [],
                "prompt": SPEC_PROMPT.format(proposal["number"]),
            }
        )
    return dispatch, held


def spec_merge_queue(
    found: list[dict], spec_file: str, status_of: Callable[[dict], dict]
) -> list[dict]:
    """The merge_queue rows of spec PRs ready for review, like a task's PR.

    `overlaps` names the other proposals whose spec is in flight (a child writing it,
    or an open spec PR): they write the same file. A code task never counts, since its
    PR changes only the status line of its own part (S-2.14).
    """
    in_flight = [p for p in found if p["stage"] in IN_FLIGHT]
    return [
        {
            "number": p["number"],
            "pr": p["pr"],
            "head_sha": p["head_sha"],
            "kind": "spec",
        }
        | status_of({"number": p["pr"], "headSha": p["head_sha"]})
        | {
            "overlaps": [
                {"number": other["number"], "files": [spec_file]}
                for other in in_flight
                if other["number"] != p["number"]
            ]
        }
        for p in found
        if p["stage"] == "review"
    ]
