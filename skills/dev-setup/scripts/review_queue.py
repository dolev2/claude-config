"""Which ready PRs go to the pre-merge reviewer and which to Dolev's window (S-2.29).

sprint_state.py runs `annotate()` over its `merge_queue`. A PR ready to merge goes one
of two ways: to the reviewer (S-1.99), one at a time, or, when it needs Dolev (S-1.98),
to the orchestrator's permission window (S-2.18). A check keeps no memory, so every
fact comes from GitHub:

    route            "reviewer" or "dolev", from merge_route.py
    review           the reviewer's mark on the current head (review_marks.py), or None
    reviewer_skipped the orchestrator wrote `<!-- reviewer-not-opened: <sha> -->` for
                     this head (a reviewer that could not be opened)
    window           the PR comes up in the window: route dolev, a reviewer that passed
                     it on, or a reviewer that was not opened. `window_line` says why

and two keys for the whole queue: `review_open`, at most one PR for a new reviewer, and
`reviewer_active`, true while a reviewer is at work, so no merge runs in the window
beside it (the reviewer does not re-check a main branch that moved, decision 728).
"""

import re
from collections.abc import Callable

from follow_ups import issue_number
from open_questions import open_questions
from review_marks import DOLEV
from watch_children import MARKER

SKIPPED = re.compile(r"^<!--\s*reviewer-not-opened:\s*([0-9a-f]{7,40})\s*-->\s*$", re.M)
NOT_READY_MERGE = {"dirty", "unknown"}
MANY_PROPOSALS = "הסוקר שלפני המיזוג לא נפתח: ה-PR מכיל כמה הצעות."


def skipped_heads(comments: list[dict]) -> set[tuple[int, str]]:
    """(issue, head sha) of every orchestrator comment that says no reviewer opened."""
    return {
        (issue_number(c), sha)
        for c in comments
        if MARKER in (c.get("body") or "")
        for sha in SKIPPED.findall(c.get("body") or "")
    }


def is_skipped(skipped: set[tuple[int, str]], number: int, head_sha: str) -> bool:
    """Whether no reviewer was opened for `number` at `head_sha`."""
    return any(issue == number and head_sha.startswith(sha) for issue, sha in skipped)


def window_of(entry: dict) -> tuple[bool, str]:
    """(whether the PR comes up in the window, the line that says why)."""
    review = entry["review"]
    if entry["route"] == "dolev":
        return True, entry["route_line"]
    if review and review["mark"] == DOLEV:
        text = "הסוקר העביר לדולב"
        text += f": {review['reason']}" if review["reason"] else ""
        text += f" ({review['url']})" if review.get("url") else ""
        return True, text
    if entry["reviewer_skipped"]:
        return True, "הסוקר שלפני המיזוג לא נפתח: התגובה על ה-head הזה אומרת למה."
    return False, ""


def ready_for_reviewer(
    entry: dict, billing_on: bool, pending: set[int], body_of: Callable[[int], str]
) -> bool:
    """The conditions of the merge's step 6.1, for a PR that is not in the window."""
    ci_ok = entry["ci"] != "failure" if billing_on else entry["ci"] == "success"
    numbers = entry.get("numbers") or [entry["number"]]
    boxes = (
        False
        if entry.get("kind") == "spec"
        else bool(open_questions(body_of(entry["number"])))
    )
    return (
        ci_ok
        and entry["mergeable_state"] not in NOT_READY_MERGE
        and not (set(numbers) & pending)
        and not boxes
    )


def annotate(
    queue: list[dict],
    route_of: Callable[[dict], dict],
    review_of: Callable[[dict], dict | None],
    skipped: set[tuple[int, str]],
    reviewing: set[int],
    billing_on: bool,
    pending: set[int],
    body_of: Callable[[int], str],
) -> dict:
    """Add route, review and window to each entry; return the two queue-wide keys.

    `route_of(entry)` is merge_route.route()'s answer; `review_of(entry)` the mark of
    the reviewer on the entry's head. The entries are changed in place.
    """
    for entry in queue:
        found = route_of(entry)
        entry["route"], entry["route_line"] = found["route"], found["line"]
        entry["review"] = review_of(entry)
        entry["reviewer_skipped"] = is_skipped(
            skipped, entry["number"], entry["head_sha"]
        )
        entry["window"], entry["window_line"] = window_of(entry)
    open_for_reviewer = [
        e
        for e in queue
        if not e["window"]
        and e["review"] is None
        and e["number"] not in reviewing
        and ready_for_reviewer(e, billing_on, pending, body_of)
    ]
    first = open_for_reviewer[:1]
    return {
        "review_open": []
        if reviewing
        else [{"number": e["number"], "pr": e["pr"]} for e in first],
        "reviewer_active": bool(reviewing),
    }
