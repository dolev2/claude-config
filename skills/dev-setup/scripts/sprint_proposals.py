"""The approved proposals of a sprint and the stage of each, for sprint_state.py.

S-2.14 (claude-config #296): a backlog proposal Dolev put in the sprint's milestone is
approved for a spec, with no new label (docs/decisions/749-one-issue-lifecycle.md).
The orchestrator sends the proposals waiting for a spec one spec child before any
other child, and that child writes them all in one spec PR (S-1.95,
docs/decisions/706-several-proposals-one-spec-pr.md). One spec is in flight at a time,
since every spec child writes the repo's one spec file and its table of contents.
After its spec merges, each proposal goes on in its own issue (S-1.102): to planning,
or a parent.

The stage of a proposal is read from the spec PRs that reference it (`claude/spec-*`,
`Refs #N`), which sprint_github.spec_prs() reads; here they are passed in, so the logic
is tested without a network:

    waiting    no open or merged spec PR, and no child: it gets a spec child
    writing    a child is working on it (--claimed)
    questions  an open spec PR whose "שאלות פתוחות" section has an unticked box
    review     an open spec PR with no open question: in the merge queue
    exempt     would be waiting, but is exempt from the spec-first rule (S-1.136,
               spec_exempt.py): no spec child; the orchestrator sends it to planning
    breakdown  no open spec PR, and a merged spec PR or an open spec part that already
               names it (`פתוח (#N)`): its spec is on the default branch and it is
               still in the backlog. The orchestrator goes on with it as dev-ship's
               step 8 does, with no question (S-1.102, S-1.66): one part, to planning
               in the same issue; several, a parent with a child per part
"""

from collections.abc import Callable

import models
from dependency_order import dependency_order
from open_questions import open_questions
from rank_issues import parse_issue
from sprint_github import SPEC_BRANCH

BACKLOG = "backlog"
SPEC_PROMPT = "תכתוב אפיון ל-{}"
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
    prs: list[dict],
    is_claimed: bool,
    parts: list[str] | None = None,
    exempt: bool = False,
) -> tuple[str, dict | None]:
    """(stage, the spec PR it is read from or None), from the proposal's spec PRs.

    `prs` are [{number, state, branch, body, headSha}], state "open", "merged" or
    "closed". A PR closed without a merge counts for nothing: the proposal waits again.
    `parts` are the open spec parts whose status line names the issue. An `exempt`
    proposal with no spec PR or part needs none.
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
    if parts or merged:
        return "breakdown", merged
    return ("exempt" if exempt else "waiting"), None


def proposals(
    nodes: list[dict],
    sprint: str,
    claimed: list[int],
    spec_prs_of: Callable[[int], list[dict]],
    open_parts: dict[int, list[str]] | None = None,
    exempt: Callable[[dict], str | None] | None = None,
) -> tuple[list[dict], list[list[int]]]:
    """(every approved proposal of the sprint, the cycles among them).

    Each proposal is {number, title, stage, pr, head_sha, parts, waits_on}, with
    `parts` the open spec parts that name it (`open_parts`, by issue) and `waits_on`
    its open blockers that are approved proposals too, outside its own cycle (the
    cycle is named once, in the cycles). They come in the order of
    S-2.27 (dependency_order.py): a blocker before what waits on it, then by number.
    A blocked proposal only moves down: its spec does not wait for its blockers' code.
    `exempt` is spec_exempt.rule(), over {labels, body} of the issue.
    """
    open_parts = open_parts or {}
    approved = {
        node["number"]: parse_issue(node) for node in nodes if is_proposal(node, sprint)
    }
    titles = {node["number"]: node["title"] for node in nodes}
    exempted = {
        node["number"]
        for node in nodes
        if exempt
        and node["number"] in approved
        and exempt(
            {
                "labels": {label["name"] for label in node["labels"]["nodes"]},
                "body": node.get("body") or "",
            }
        )
    }

    def waits_on(number: int) -> list[int]:
        return [b for b in approved[number].open_blockers if b in approved]

    order, cycles = dependency_order(approved, waits_on)
    cycle_of = {number: set(group) for group in cycles for number in group}
    found = []
    for number in order:
        parts = open_parts.get(number, [])
        name, pr = stage(
            spec_prs_of(number), number in claimed, parts, number in exempted
        )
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

    Every proposal waiting goes to one spec child, which writes them all in one PR
    (S-1.95): one dispatch row, its `number` the first of them and `numbers` all of
    them, in the order of S-2.27 (`found` comes in it). One spec in flight at a time:
    two would write the same file and table of contents and meet in a rebase conflict.
    While one is in flight (a child writing it, or its PR still open), every waiting
    one is held, and they all go to the next spec child together.
    """
    writing = [p["number"] for p in found if p["stage"] in IN_FLIGHT]
    waiting = [p for p in found if p["stage"] == "waiting"]
    if not waiting:
        return [], []
    if writing:
        return [], [
            {"number": p["number"], "with": writing, "files": [spec_file]}
            for p in waiting
        ]
    numbers = [p["number"] for p in waiting]
    return [
        {
            "number": numbers[0],
            "numbers": numbers,
            "title": waiting[0]["title"],
            "status": "spec",
            "kind": None,
            "waiting": [],
            "prompt": SPEC_PROMPT.format(", ".join(f"#{n}" for n in numbers)),
            **models.child("spec"),
        }
    ], []


def spec_merge_queue(
    found: list[dict], spec_file: str, status_of: Callable[[dict], dict]
) -> list[dict]:
    """The merge_queue rows of spec PRs ready for review, like a task's PR.

    One row per PR: the proposals one PR writes (S-1.95, each with its `Refs`) share
    it, so `number` is the first of them and `numbers` all of them. A PR with any
    proposal still `writing` or at `questions` is no row yet. `overlaps` names
    the proposals whose spec is in flight in another PR or a child: they write the
    same file. A code task never counts, since its PR changes only the status line of
    its own part (S-2.14).
    """
    in_flight = [p for p in found if p["stage"] in IN_FLIGHT]
    # A PR one of whose proposals is still written (a child pushing to it) or has an
    # open question is not ready, whatever stage its other proposals read.
    not_ready = {p["pr"] for p in in_flight if p["stage"] != "review"}
    rows: dict[int, dict] = {}
    for p in found:
        if p["stage"] != "review" or p["pr"] in not_ready:
            continue
        if p["pr"] in rows:
            rows[p["pr"]]["numbers"].append(p["number"])
            continue
        rows[p["pr"]] = {
            "number": p["number"],
            "numbers": [p["number"]],
            "pr": p["pr"],
            "head_sha": p["head_sha"],
            "kind": "spec",
        } | status_of({"number": p["pr"], "headSha": p["head_sha"]})
    for row in rows.values():
        row["overlaps"] = [
            {"number": other["number"], "files": [spec_file]}
            for other in in_flight
            if other["pr"] != row["pr"]
        ]
    return list(rows.values())
