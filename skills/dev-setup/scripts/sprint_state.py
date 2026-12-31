"""The state of the current sprint as one JSON object, for the sprint orchestrator.

Run from anywhere inside the repo, with any Python 3.11+ (stdlib only) and a logged-in
`gh`:

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/sprint_state.py"                    # nothing claimed yet
    python "$S/sprint_state.py" --claimed 164,172  # issues that already have a session
    python "$S/sprint_state.py" --spec             # plus spec_gaps (claude-config #227)
    python "$S/sprint_state.py" --may-code 467     # may this child code #467 now?
    python "$S/sprint_state.py" --may-code 467 --wait 30
    python "$S/sprint_state.py" --may-evals 467 --wait 30

The orchestrator (claude-config #150) keeps no memory between checks: every check runs
this and rebuilds its picture from GitHub. Which issue already has a child session is
not on GitHub, so the orchestrator reads it from the `issue:<N>` tags of this repo's
sessions (the `repo:<owner>/<name>` tag) and passes it in --claimed (claude-config
#174). A claimed issue outside the sprint holds nothing back: its planned files are
not read.

The keys:

    limits           {children, wip}: the ceilings of params.md (S-1.112)
    free_children    limits.children minus the issues in --claimed, never below 0:
                     how many children the orchestrator may still open
    dispatch         ready for a child session: Claude's turn, no open blocker, not an
                     umbrella, not costs-money, not paused, not claimed, no file shared
                     with work in flight. A spec child first (status "spec", S-2.14):
                     one row for every proposal waiting, `numbers` all of them,
                     written in one spec PR (S-1.95); then repairs, then bugs, then
                     ready plans, then plans to write; in each, the order of S-1.3
                     (rank_issues.py). A child that plans also codes, in the same turn
                     (S-2.17): before the code it checks the same state itself, with
                     --may-code. Each row has `model` and `effort`: the row of
                     models.md its child opens with (S-1.104), `spec` for a spec child
                     and `code` for any other, one that plans and codes too; a repair
                     round, a task with an escalation marker and a task labelled
                     strong-model open on `escalated` (S-1.105)
    held_by_evals    would be in dispatch, but runs the skill evals while another child
                     does: {number, by: [the issues running them]}. One at a time, the
                     account's usage limit is shared (S-2.28, sprint_evals.py); a child
                     that only touches a skill is not held
    held_by_goal     would be in dispatch, but marked needs:sprint-goal, and its
                     sprint-goal line is still not valid: {number, reason, label}.
                     The line is checked itself, not only the label: the guard
                     (S-6.2) sets and removes the label, and the gate must not wait
                     on Actions that did not run. A label with a valid line, or a
                     broken line with no label, holds nothing (S-6.4,
                     sprint_goal_fix.py). Proposals are not held: the part speaks of
                     planning and code only
    held_by_overlap  would be in dispatch, but shares a planned file with work in flight
                     (claimed, in review, or earlier in dispatch), so it runs after it.
                     Work in flight counts its planned files and the files its Plan's
                     branch already changed (claude-config #203). The spec file is no
                     overlap between tasks; while a spec is in flight, the proposals
                     waiting wait on it, with the spec file, and go to the next spec
                     child together
    proposals        the sprint's approved proposals (backlog, in its milestone,
                     S-2.14): {number, title, stage, pr, parts, waits_on}, stage
                     waiting, writing, questions, review, exempt or breakdown
                     (sprint_proposals.py). parts: the open spec parts on
                     origin/<default> that already name the issue; with any, the
                     stage is breakdown, its spec already merged (S-1.102). An
                     exempt one (spec_exempt.py, S-1.136) gets no spec child. In
                     dependency order (S-2.27): a blocker first, then by number;
                     waits_on: its open blockers that are proposals too
    proposal_cycles  groups of proposals that block each other, each by number; they
                     come out by number, and the opening picture says so (S-2.27)
    blocked          Claude's turn, waiting on an open blocker; paused_blockers: the
                     blockers Dolev paused, so the wait is his
    umbrellas        would be in dispatch, but a sub-issue is still open: the issue
                     and its open sub-issues (#N, or owner/name#N in another repo)
    waiting_dolev    plan questions and PRs to review
    merge_queue      in review with an open PR: its head, mergeable_state and CI.
                     CI "billing" is a failure GitHub caused by billing (S-1.53).
                     mergeable_state "unknown" means GitHub is still computing it:
                     not yet, ask again next check (cloud.md). overlaps: the other
                     work in flight that shares a file the PR changes,
                     [{number, files}]. A spec PR ready for review is here too,
                     with "kind": "spec", one row per PR: `numbers` the proposals
                     it writes (S-1.95). declined: Dolev declined this merge at
                     this head in the orchestrator's permission window (S-2.18,
                     merge_declines.py); a new head brings the PR back
                     Each entry also has route/route_line (merge_route.py),
                     review (the reviewer's mark on this head, review_marks.py),
                     reviewer_skipped and window/window_line (S-2.29,
                     review_queue.py): window is true for a PR that comes up in the
                     permission window, with the line that says why
    review_open      at most one {number, pr}: the next ready PR for a new reviewer
                     (S-2.29); empty while --reviewing names an issue
    reviewer_active  true while --reviewing is not empty: no merge in the window
    on_hold          costs-money, until Dolev approves the expense
    paused           Claude's turn, but labelled `paused`: only Dolev pauses and resumes
                     an issue (S-1.3). Not in on_hold, which is "costs money",
                     even with costs-money too (as in rank_issues.py)
    findings         audit_sprint.py's findings, as data
    pipeline_sha     the last commit on the pipeline's main that touched what is read
                     from disk on every use (pipeline_shas.py): when it moves, the
                     orchestrator refreshes ~/.claude and reads the skills again
    session_sha      the last commit on the pipeline's main that touched what a session
                     loads once, at its start (pipeline_shas.py): when it moves, the
                     orchestrator hands the sprint to a new orchestrator (S-2.12,
                     orchestrate.md, "שינוי בצינור באמצע ספרינט")
    billing_flag     null while the billing flag is off (or could not be read, with a
                     warning); while it is on, {since, source, run, notice}, notice
                     being the line Dolev sees (billing_flag.py, S-1.53)
    follow_ups       the follow-up tasks of the children's hand-offs not yet asked in
                     the window, open and closed issues of the sprint alike, and
    follow_up_gaps   the hand-offs not in the format: follow_ups.py (S-2.16)
    spec_gaps        only with --spec: spec_check.py's gaps between ALL open issues and
                     the specs on origin/<default>, as [{path, line, message}]. An
                     error in a spec file is not here: that is CI's job (spec_check.py).
                     Specs that could not be read are one gap that says so. An issue
                     exempt from the spec-first rule needs no line (spec_exempt.py)

--may-evals <N> prints only {may_run_evals, holders} and exits 0 when #N may run the
skill evals now, 1 when another evals child is at work (S-2.28): Dolev's request in a
PR waits for it, and the child writes that in a comment. --wait works as --may-code.

--may-code <N> prints only {may_code, wip: {in_review, open}, overlaps} and exits 0 when
the child that just planned #N may code it, 1 when not (S-2.17). The WIP gate comes
first: WIP_LIMIT or more issues of the repo in `status:in-review` close it, and then the
overlaps are not read. A child does not know which issues are claimed (session tags are
not its to read), so the work in flight is every other sprint issue in review, and every
other sprint issue whose Plan's branch already changed files. --wait [minutes] checks
again every 5 minutes while only an overlap holds it, until it may code or time is
up (no number: `overlap-wait` of params.md).
"""

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import billing_flag
import follow_ups
import merge_declines
import models
import params
import review_marks
import review_queue
import spec_exempt
import sprint_evals
from audit_sprint import SprintIssue, audit, is_shared_doc, sprint_issue
from gh_rest import api, current_repo, open_issue_nodes
from goal_line import REASONS, check
from issue_body import SPECS_DIR, plan_branch, sections
from merge_route import GOES_TO_REVIEWER, route
from pipeline_shas import CACHE, pipeline_shas
from rank_issues import (
    Issue,
    current_sprint,
    parse_issue,
    rank,
    with_started_umbrellas,
)
from spec_check import exempt_rule, gaps, git, parse_spec, spec_files_at
from sprint_evals import hold_by_evals
from sprint_github import branch_files, pr_files, pr_status, spec_prs
from sprint_goal_guard import LABEL as GOAL_LABEL
from sprint_proposals import IN_FLIGHT, proposals, spec_merge_queue, spec_split
from sprint_rule import no_sprint_message, refuse_triage

DISPATCH_ORDER = ["needs-repair", "ready-to-execute", "explore"]
DOLEV_TURN = ["plan-questions", "in-review"]
# The limits come from reference/params.md (S-1.112): in review at once before a new
# issue waits (git-flow.md, "שער WIP"), children at once per repo, and the minutes
# --wait without a number waits for an overlap.
WIP_LIMIT = params.require("wip-limit")
CHILD_LIMIT = params.require("children")
OVERLAP_WAIT = params.require("overlap-wait")
WAIT_INTERVAL = 5 * 60  # seconds between two checks of --may-code --wait
PROMPTS = {
    "explore": "תחקור את #{}",
    "ready-to-execute": "תקודד את #{}",
    "needs-repair": "תקודד את #{}",
}


def free_children(claimed: list[int], found: list[dict]) -> int:
    """How many children may still open: the ceiling minus the active children.

    The claimed issues are counted, but a spec child is tagged with every proposal it
    writes and is one child (orchestrate-spec.md), so the claimed proposals of one spec
    PR (or of no PR yet) count once.
    """
    spec_groups = {
        p["pr"] for p in found if p["number"] in claimed and p["stage"] in IN_FLIGHT
    }
    spec_claimed = sum(
        1 for p in found if p["number"] in claimed and p["stage"] in IN_FLIGHT
    )
    return max(CHILD_LIMIT - (len(claimed) - spec_claimed + len(spec_groups)), 0)


def claimed_list(text: str) -> list[int]:
    """--claimed: comma-separated issue numbers; an empty string is none."""
    try:
        return [int(part) for part in text.split(",") if part.strip()]
    except ValueError as err:
        message = f"not a list of issue numbers: {text}"
        raise argparse.ArgumentTypeError(message) from err


def shared_files(a: set[str], b: set[str]) -> list[str]:
    """Files in both sets, without README.md, CLAUDE.md and the spec files.

    A code PR changes only the status line of its own part in the spec, so the spec
    holds no task back (S-2.14); spec children are held apart (sprint_proposals.py).
    """
    return sorted(
        f for f in a & b if not is_shared_doc(f) and not f.startswith(SPECS_DIR)
    )


def no_files(_: object) -> set[str]:
    """The default reader of changed files: nothing read from GitHub."""
    return set()


def never_declined(_number: int, _head_sha: str) -> bool:
    return False


def reviewer_route(_entry: dict) -> dict:
    """The default route of a PR: the reviewer's, with no comments read."""
    return {"route": "reviewer", "line": GOES_TO_REVIEWER}


def no_review(_entry: dict) -> None:
    """The default reader of the reviewer's mark: no review read."""
    return None


def no_prs(_: int) -> list[dict]:
    """The default reader of an issue's spec PRs: nothing read from GitHub."""
    return []


def work_files(
    in_sprint: list[dict],
    audited: dict[int, SprintIssue],
    in_flight: list[int],
    files_of_branch: Callable[[str], set[str]],
) -> dict[int, set[str]]:
    """Each issue's planned files; for work in flight, plus what its branch changed.

    A child may change a file its Plan never named (#196 after #164), so the planned
    list alone misses the overlap (claude-config #203).
    """
    files = {number: issue.files for number, issue in audited.items()}
    for node in in_sprint:
        if node["number"] in in_flight:
            branch = plan_branch(sections(node.get("body") or "").get("plan", ""))
            if branch:
                files[node["number"]] = files[node["number"]] | files_of_branch(branch)
    return files


def overlaps(
    issue: int, changed: set[str], files: dict[int, set[str]], in_flight: list[int]
) -> list[dict]:
    """The other work in flight that shares a file with `changed`: [{number, files}]."""
    found = (
        {"number": other, "files": shared_files(changed, files[other])}
        for other in sorted(set(in_flight) - {issue})
    )
    return [row for row in found if row["files"]]


def held_by_goal(
    candidates: list[Issue], by_number: dict[int, dict], milestone: dict | None
) -> tuple[list[Issue], list[dict]]:
    """(the candidates that go on, the ones held by a marked sprint-goal line), S-6.4.

    `milestone` is the sprint as REST returns it (title, state, description); None
    holds nothing back. An issue is held only when it carries needs:sprint-goal and
    goal_line.check still finds its line invalid.
    """
    if milestone is None:
        return candidates, []
    go_on, held = [], []
    for issue in candidates:
        node = by_number[issue.number]
        marked = GOAL_LABEL in [label["name"] for label in node["labels"]["nodes"]]
        result = check(node.get("body"), milestone) if marked else None
        if result is None or result.valid:
            go_on.append(issue)
        else:
            held.append(
                {
                    "number": issue.number,
                    "reason": result.reason,
                    "label": REASONS[result.reason],
                }
            )
    return go_on, held


def dispatch_split(
    candidates: list[Issue],
    files: dict[int, set[str]],
    in_flight: list[int],
    evals: set[int] = frozenset(),
    evals_running: list[int] = (),
    escalated: set[int] = frozenset(),
) -> tuple[list[dict], list[dict], list[dict]]:
    """(dispatch, held_by_overlap, held_by_evals), in ranking order.

    A child of an issue in `escalated` (an escalation marker in its comments) or with
    the strong-model label opens on the `escalated` row (S-1.105).

    Each issue put in dispatch counts as in flight for the ones after it, so two
    ready issues that share a file never go out together. `evals` are the issues that
    run the skill evals: one at a time, counting `evals_running` (S-2.28,
    sprint_evals.py). An issue that is not in `evals` is never held by them.
    """
    flying = list(in_flight)
    running = list(evals_running)
    dispatch, held, held_evals = [], [], []
    for issue in candidates:
        clashes = {
            other: shared_files(files[issue.number], files[other]) for other in flying
        }
        clashes = {other: shared for other, shared in clashes.items() if shared}
        if clashes:
            held_on = sorted({f for shared in clashes.values() for f in shared})
            held.append(
                {"number": issue.number, "with": sorted(clashes), "files": held_on}
            )
            continue
        by_evals = hold_by_evals(issue.number, evals, running)
        if by_evals:
            held_evals.append(by_evals)
            continue
        flying.append(issue.number)
        if issue.number in evals:
            running.append(issue.number)
        dispatch.append(
            {
                "number": issue.number,
                "title": issue.title,
                "status": issue.status,
                "kind": issue.kind,
                "waiting": issue.waiting,
                "prompt": PROMPTS[issue.status].format(issue.number),
                **models.child(
                    issue.status,
                    escalated=issue.strong_model or issue.number in escalated,
                ),
            }
        )
    return dispatch, held, held_evals


def state(
    nodes: list[dict],
    sprint: str,
    claimed: list[int],
    status_of: Callable[[dict], dict],
    files_of_branch: Callable[[str], set[str]] = no_files,
    files_of_pr: Callable[[int], set[str]] = no_files,
    spec_prs_of: Callable[[int], list[dict]] = no_prs,
    spec_file: str = SPECS_DIR,
    open_parts: dict[int, list[str]] | None = None,
    declined_of: Callable[[int, str], bool] = never_declined,
    evals: set[int] = frozenset(),
    escalated: set[int] = frozenset(),
    sprint_milestone: dict | None = None,
    route_of: Callable[[dict], dict] = reviewer_route,
    review_of: Callable[[dict], dict | None] = no_review,
    skipped: set[tuple[int, str]] = frozenset(),
    reviewing: set[int] = frozenset(),
    billing_on: bool = False,
    pending: set[int] = frozenset(),
    exempt: Callable[[dict], str | None] | None = None,
) -> dict:
    """The sprint's state, with what it reads from GitHub passed in as functions.

    `status_of(pr)` gives mergeable_state and CI of a PR, `files_of_branch(branch)` the
    files a branch changed, `files_of_pr(number)` the files a PR changes, and
    `spec_prs_of(number)` the spec PRs that link an issue (sprint_github.py).
    `open_parts` maps an issue to the open spec parts that name it (open_parts()).
    `declined_of(number, head_sha)` says whether Dolev declined that merge (S-2.18).
    `evals` are the open issues that run the skill evals (sprint_evals.py, S-2.28).
    `escalated` holds the issues with an escalation marker in a comment (S-1.105).
    `sprint_milestone` is the sprint as REST returns it, for held_by_goal (S-6.4).
    `route_of(entry)`, `review_of(entry)`, `skipped` (reviewer_not_opened heads),
    `reviewing` (issues with a reviewer at work), `billing_on` and `pending` (issues
    with a follow-up not yet asked) feed review_queue.annotate (S-2.29).
    `exempt` is spec_exempt.rule(): a proposal it exempts gets no spec child.
    """
    in_sprint = [
        n for n in nodes if n["milestone"] and n["milestone"]["title"] == sprint
    ]
    by_number = {n["number"]: n for n in in_sprint}
    parsed = with_started_umbrellas([parse_issue(n) for n in in_sprint], nodes)
    issues = rank(parsed, DISPATCH_ORDER + DOLEV_TURN)
    paused = {i.number for i in map(parse_issue, nodes) if i.paused}
    audited = {n["number"]: sprint_issue(n) for n in in_sprint}

    claude_turn = [i for i in issues if i.status in DISPATCH_ORDER]
    eligible = [
        i
        for i in claude_turn
        if not i.blocked
        and not i.costs_money
        and not i.paused
        and i.number not in claimed
    ]
    umbrellas = [i for i in eligible if i.umbrella]
    candidates = [i for i in eligible if i not in umbrellas]
    candidates, goal_held = held_by_goal(candidates, by_number, sprint_milestone)
    # Bug-first is a rule for what Claude picks (#202); Dolev's lists keep the tier
    # first, so his questions come in the same order as before.
    dolev_turn = sorted(
        (i for i in issues if i.status in DOLEV_TURN),
        key=lambda i: DOLEV_TURN.index(i.status),
    )
    in_review = [i.number for i in dolev_turn if i.status == "in-review"]
    in_flight = [n for n in claimed if n in audited] + in_review
    files = work_files(in_sprint, audited, in_flight, files_of_branch)
    evals_running = [n for n in claimed if n in evals]
    dispatch, held, held_evals = dispatch_split(
        candidates, files, in_flight, evals, evals_running, escalated
    )
    found, proposal_cycles = proposals(
        nodes, sprint, claimed, spec_prs_of, open_parts, exempt
    )
    # A spec child goes out before any other child (S-2.14).
    spec_dispatch, spec_held = spec_split(found, spec_file)

    merge_queue = [
        {"number": i.number, "pr": pr["number"], "head_sha": pr["headSha"]}
        | status_of(pr)
        | {"overlaps": overlaps(i.number, files_of_pr(pr["number"]), files, in_flight)}
        for i in dolev_turn
        if i.status == "in-review"
        for pr in by_number[i.number]["closingPullRequests"]
    ] + spec_merge_queue(found, spec_file, status_of)
    for entry in merge_queue:
        entry["declined"] = declined_of(entry["number"], entry["head_sha"])
    reviewer_keys = review_queue.annotate(
        merge_queue,
        route_of,
        review_of,
        skipped,
        set(reviewing),
        billing_on,
        set(pending),
        lambda number: (by_number.get(number) or {}).get("body") or "",
    )
    return reviewer_keys | {
        "sprint": sprint,
        "limits": {"children": CHILD_LIMIT, "wip": WIP_LIMIT},
        "free_children": free_children(claimed, found),
        "dispatch": spec_dispatch + dispatch,
        "held_by_goal": goal_held,
        "held_by_overlap": spec_held + held,
        "held_by_evals": held_evals,
        "proposals": [
            {
                key: p[key]
                for key in ("number", "title", "stage", "pr", "parts", "waits_on")
            }
            for p in found
        ],
        "proposal_cycles": proposal_cycles,
        "blocked": [
            {
                "number": i.number,
                "blocked_by": i.open_blockers,
                "outside_blockers": i.outside_blockers,
                "paused_blockers": [n for n in i.open_blockers if n in paused],
            }
            for i in claude_turn
            if i.blocked
        ],
        "waiting_dolev": [
            {"number": i.number, "title": i.title, "status": i.status}
            for i in dolev_turn
        ],
        "merge_queue": merge_queue,
        "umbrellas": [
            {"number": i.number, "open_subs": i.open_subs} for i in umbrellas
        ],
        "on_hold": [i.number for i in claude_turn if i.costs_money and not i.paused],
        "paused": [i.number for i in claude_turn if i.paused],
        "findings": [f.as_dict() for f in audit(list(audited.values()))],
    }


def may_code(
    nodes: list[dict],
    sprint: str,
    number: int,
    files_of_branch: Callable[[str], set[str]] = no_files,
) -> dict:
    """May the child that planned #number code it now: {may_code, wip, overlaps}.

    The gate counts the whole repo, as dev-code does; the overlap reads only the
    sprint, the work a child of the same orchestrator may be doing.
    """
    by_number = {n["number"]: n for n in nodes}
    if number not in by_number:
        raise ValueError(f"#{number} is not an open issue")
    in_review = sorted(
        i.number
        for i in map(parse_issue, nodes)
        if i.status == "in-review" and i.number != number
    )
    wip = {"in_review": in_review, "open": len(in_review) < WIP_LIMIT}
    if not wip["open"]:
        return {"may_code": False, "wip": wip, "overlaps": []}
    others = [
        n
        for n in nodes
        if n["number"] != number
        and n["milestone"]
        and n["milestone"]["title"] == sprint
    ]
    files = {number: sprint_issue(by_number[number]).files}
    in_flight = []
    for node in others:
        branch = plan_branch(sections(node.get("body") or "").get("plan", ""))
        changed = files_of_branch(branch) if branch else set()
        files[node["number"]] = sprint_issue(node).files | changed
        if changed or parse_issue(node).status == "in-review":
            in_flight.append(node["number"])
    found = overlaps(number, files[number], files, in_flight)
    return {"may_code": not found, "wip": wip, "overlaps": found}


def may_run_evals(
    nodes: list[dict],
    sprint: str,
    number: int,
    evals: set[int],
    files_of_branch: Callable[[str], set[str]] = no_files,
) -> dict:
    """May #number run the skill evals now: {may_run_evals, holders} (S-2.28).

    A holder is another sprint issue that runs the evals, is still Claude's turn, and
    whose branch already changed files: its child is at work. Only a lower-numbered
    issue holds, so two children that both wait never deadlock. Dolev's own request in a
    PR waits for it too, even when he asked for it by name.
    """
    holders = []
    for node in nodes:
        other = node["number"]
        # Lower number first, so two waiting children never hold each other.
        if other >= number or other not in evals:
            continue
        if not node["milestone"] or node["milestone"]["title"] != sprint:
            continue
        if parse_issue(node).status not in DISPATCH_ORDER:
            continue
        branch = plan_branch(sections(node.get("body") or "").get("plan", ""))
        if branch and files_of_branch(branch):
            holders.append(other)
    return {"may_run_evals": not holders, "holders": sorted(holders)}


def wait_to_code(
    check: Callable[[], dict],
    minutes: float,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    key: str = "may_code",
) -> dict:
    """check() again every WAIT_INTERVAL while only an overlap holds the code.

    A closed WIP gate returns at once: waiting is the orchestrator's, in its window.
    `key` names the answer: "may_run_evals" for --may-evals, which has no WIP gate.
    """
    deadline = clock() + minutes * 60
    while True:
        result = check()
        wip_open = result.get("wip", {"open": True})["open"]
        if result[key] or not wip_open or clock() >= deadline:
            return result
        sleep(min(WAIT_INTERVAL, max(deadline - clock(), 0)))


def escalated_issues(comments: list[dict]) -> set[int]:
    """The issues that have an escalation marker in a comment (models.py, S-1.105)."""
    return {
        merge_declines.issue_number(c)
        for c in comments
        if models.escalation_marks([c.get("body") or ""])
    }


def spec_gaps(
    nodes: list[dict],
    files: dict[str, str],
    exempt: Callable[[dict], str | None] | None = None,
) -> list[dict]:
    """spec_check's gaps between the open issues `nodes` and the spec `files`.

    Every open issue counts, not only the sprint's: a spec part is covered by any open
    issue that points at it. The parse errors of a file are dropped (CI reports them).
    """
    specs = {path: parse_spec(text)[0] for path, text in files.items()}
    issues = [
        {
            "number": n["number"],
            "labels": {label["name"] for label in n["labels"]["nodes"]},
            "body": n.get("body") or "",
        }
        for n in nodes
    ]
    return [finding._asdict() for finding in gaps(specs, issues, exempt)]


def repo_specs(base: str) -> dict[str, str]:
    """The spec files on origin/<base>: the local clone may be behind GitHub.

    They are read from the clone of the current directory, which is the repo the
    orchestrator runs in; --repo naming another repo does not move them.
    """
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    # Best effort: offline, the last fetched origin/<base> is still worth reading.
    subprocess.run(["git", "-C", str(root), "fetch", "-q", "origin", base], timeout=120)
    return spec_files_at(root, f"origin/{base}")


def repo_exempt(repo: str, base: str) -> Callable[[dict], str | None]:
    """spec_exempt's rule, with the CLAUDE.md on origin/<base> (repo_specs fetched it).

    Not read: nothing is marked, and the other two exemptions still hold.
    """
    try:
        root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    except (ValueError, OSError) as err:
        print(f"CLAUDE.md not read, no repo is marked exempt: {err}", file=sys.stderr)
        return spec_exempt.rule(repo, "")
    return exempt_rule(root, f"origin/{base}", repo)


def specs_or_warning(base: str) -> tuple[dict[str, str], str | None]:
    """(the spec files, None), or ({}, why they were not read): the check goes on.

    Like spec_check.py's "issues not read", specs not read only warn (Dolev's answer
    on #226): with --spec it is one gap, and no proposal is seen at its breakdown.
    """
    try:
        return repo_specs(base), None
    except (ValueError, OSError, subprocess.TimeoutExpired) as err:
        return {}, f"spec files not read: {err}"


def open_parts(files: dict[str, str]) -> dict[int, list[str]]:
    """Each issue an open part's status line names (`פתוח (#N)`) → those parts' ids."""
    found: dict[int, list[str]] = {}
    for text in files.values():
        for part in parse_spec(text)[0]:
            for number in part.open_issues if part.status == "open" else ():
                found.setdefault(number, []).append(part.id)
    return found


def sprint_milestone(repo: str, nodes: list[dict], sprint: str) -> dict | None:
    """The sprint's milestone as REST returns it, or None when it cannot be read.

    The nodes carry no description and an upper-case state, so goal_line.check cannot
    read them (S-6.4). A failed read only warns: no issue is held by its goal then.
    """
    number = next(
        (
            n["milestone"]["number"]
            for n in nodes
            if n["milestone"] and n["milestone"]["title"] == sprint
        ),
        None,
    )
    try:
        return api(f"repos/{repo}/milestones/{number}") if number else None
    except SystemExit as err:  # gh_api exits with gh's error
        print(f"sprint milestone not read, no goal check: {err}", file=sys.stderr)
        return None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--milestone", help="defaults to the current sprint")
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    parser.add_argument(
        "--claimed",
        type=claimed_list,
        default=[],
        help="comma-separated issues that already have a child session",
    )
    parser.add_argument(
        "--spec", action="store_true", help="add spec_gaps (the specs on origin)"
    )
    parser.add_argument(
        "--may-code",
        type=int,
        metavar="N",
        help="only: may the child that planned #N code it now (exit 0) or not (1)",
    )
    parser.add_argument(
        "--wait",
        type=float,
        nargs="?",
        const=OVERLAP_WAIT,
        metavar="MINUTES",
        help="with --may-code: check again every 5 minutes while an overlap holds it"
        " (no number: overlap-wait of params.md)",
    )
    parser.add_argument(
        "--reviewing",
        type=claimed_list,
        default=[],
        help="comma-separated issues whose PR has a reviewer at work (S-2.29)",
    )
    parser.add_argument(
        "--may-evals",
        type=int,
        metavar="N",
        help="only: may #N run the skill evals now (exit 0) or does another child (1)",
    )
    args = parser.parse_args(argv)
    if args.wait is not None and args.may_code is None and args.may_evals is None:
        parser.error("--wait needs --may-code or --may-evals")

    refuse_triage(args.milestone)
    repo = args.repo or current_repo()
    nodes = open_issue_nodes(repo, with_body=True)
    sprint = args.milestone or current_sprint(nodes)
    if sprint is None:
        sys.exit(no_sprint_message(nodes))
    base = api(f"repos/{repo}")["default_branch"]
    if args.may_code is not None:
        print_may_code(repo, base, sprint, args.may_code, args.wait or 0, nodes)
    if args.may_evals is not None:
        print_may_evals(repo, base, sprint, args.may_evals, args.wait or 0, nodes)
    # Read on every run, not only with --spec: a proposal an open part already names
    # is at its breakdown, not a spec to write (S-1.102).
    files, unread = specs_or_warning(base)
    exempt = repo_exempt(repo, base)
    # One read of the comments, for the follow-ups and the declined merges.
    issues, comments, pulls = follow_ups.fetch(repo, sprint)
    declined = merge_declines.declined_heads(comments)
    evals = sprint_evals.eval_issues(
        nodes,
        [(follow_ups.issue_number(c), c.get("body") or "") for c in comments],
        sprint_evals.end_of_sprint_issues(files),
    )
    shas = pipeline_shas(CACHE)
    billing = billing_flag.current(CACHE)
    follow = follow_ups.collect(issues, comments, pulls)
    result = state(
        nodes,
        sprint,
        args.claimed,
        lambda pr: pr_status(repo, pr),
        lambda branch: branch_files(repo, base, branch),
        lambda number: pr_files(repo, number),
        lambda number: spec_prs(repo, number),
        f"{SPECS_DIR}{repo.split('/')[-1]}.md",
        open_parts(files),
        lambda number, sha: merge_declines.is_declined(declined, number, sha),
        evals,
        escalated_issues(comments),
        sprint_milestone(repo, nodes, sprint),
        reviewer_routes(issues, comments),
        lambda entry: review_marks.review_on_head(
            review_marks.reviews_of(repo, entry["pr"]), entry["head_sha"]
        ),
        review_queue.skipped_heads(comments),
        set(args.reviewing),
        billing is not None,
        {task["issue"] for task in follow["follow_ups"]},
        exempt,
    )
    result |= shas
    result["billing_flag"] = billing
    result |= follow
    if args.spec:
        warning = {"path": None, "line": None, "message": unread}
        result["spec_gaps"] = [warning] if unread else spec_gaps(nodes, files, exempt)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def reviewer_routes(issues: list[dict], comments: list[dict]) -> Callable[[dict], dict]:
    """route_of for state(): merge_route.route() over the comments already read.

    A spec PR with several proposals goes to Dolev: the guard wants one issue, as in
    dev-spec step 9 (S-2.29).
    """
    by_number = {i["number"]: i for i in issues}

    def route_of(entry: dict) -> dict:
        numbers = entry.get("numbers") or [entry["number"]]
        if len(numbers) > 1:
            return {"route": "dolev", "line": review_queue.MANY_PROPOSALS}
        number = entry["number"]
        issue = by_number.get(number) or {"number": number, "labels": []}
        own = [c for c in comments if follow_ups.issue_number(c) == number]
        return route(issue, own, spec=entry.get("kind") == "spec")

    return route_of


def print_may_evals(
    repo: str, base: str, sprint: str, number: int, wait: float, nodes: list[dict]
) -> None:
    """--may-evals: print the answer and exit 0 (may run) or 1; 2 if #N is not open."""
    if number not in {n["number"] for n in nodes}:
        print(f"#{number} is not an open issue", file=sys.stderr)
        sys.exit(2)
    files, _ = specs_or_warning(base)
    _, comments, _ = follow_ups.fetch(repo, sprint)
    evals = sprint_evals.eval_issues(
        nodes,
        [(follow_ups.issue_number(c), c.get("body") or "") for c in comments],
        sprint_evals.end_of_sprint_issues(files),
    )
    rounds = iter([nodes])

    def check() -> dict:
        fresh = next(rounds, None) or open_issue_nodes(repo, with_body=True)
        return may_run_evals(
            fresh, sprint, number, evals, lambda b: branch_files(repo, base, b)
        )

    result = wait_to_code(check, wait, key="may_run_evals")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["may_run_evals"] else 1)


def print_may_code(
    repo: str, base: str, sprint: str, number: int, wait: float, nodes: list[dict]
) -> None:
    """--may-code: print the answer and exit 0 (may code) or 1; 2 when #N is not open.

    The first round uses `nodes`, already read; each later round of --wait reads the
    issues again: the overlap ends on GitHub.
    """
    rounds = iter([nodes])

    def check() -> dict:
        fresh = next(rounds, None) or open_issue_nodes(repo, with_body=True)
        return may_code(fresh, sprint, number, lambda b: branch_files(repo, base, b))

    try:
        result = wait_to_code(check, wait)
    except ValueError as err:
        print(err, file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["may_code"] else 1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
