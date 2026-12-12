"""Tests for review_queue.py: reviewer or window for each ready PR (S-2.29)."""

import pytest
import review_marks
import review_queue

DOLEV_ROUTE = {"route": "dolev", "line": "המשימה עולה כסף."}
REVIEWER_ROUTE = {"route": "reviewer", "line": "הולך לסוקר"}


def entry(number, pr=None, ci="success", state="clean", **extra):
    pr = pr or number + 100
    return {
        "number": number,
        "pr": pr,
        "head_sha": f"sha{pr}",
        "ci": ci,
        "mergeable_state": state,
        "declined": False,
    } | extra


def annotate(queue, routes=None, reviews=None, skipped=(), reviewing=(), **kw):
    routes = routes or {}
    reviews = reviews or {}
    return review_queue.annotate(
        queue,
        lambda e: routes.get(e["number"], REVIEWER_ROUTE),
        lambda e: reviews.get(e["number"]),
        set(skipped),
        set(reviewing),
        kw.get("billing_on", False),
        set(kw.get("pending", ())),
        kw.get("body_of", lambda number: ""),
    )


def mark(name, reason="", url="https://x/r"):
    return {"mark": name, "url": url, "reason": reason}


def test_a_ready_reviewer_pr_is_open_for_a_reviewer_and_not_in_the_window():
    queue = [entry(1)]
    keys = annotate(queue)
    assert keys == {"review_open": [{"number": 1, "pr": 101}], "reviewer_active": False}
    assert queue[0]["window"] is False


def test_only_the_first_ready_pr_is_open():
    keys = annotate([entry(1), entry(2)])
    assert [r["number"] for r in keys["review_open"]] == [1]


def test_a_pr_that_is_not_ready_is_skipped_for_the_next():
    queue = [entry(1, ci="pending"), entry(2, state="dirty"), entry(3)]
    assert [r["number"] for r in annotate(queue)["review_open"]] == [3]


def test_a_pending_follow_up_or_open_box_holds_the_pr():
    boxes = "### שאלות פתוחות\n\n- [ ] שאלה?\n"
    queue = [entry(1), entry(2), entry(3)]
    keys = annotate(queue, pending={1}, body_of=lambda n: boxes if n == 2 else "")
    assert [r["number"] for r in keys["review_open"]] == [3]


@pytest.mark.parametrize(
    ("ci", "billing_on", "ready"),
    [("success", False, True), ("billing", False, False), ("billing", True, True)]
    + [("pending", True, True), ("failure", True, False)],
)
def test_ci_and_the_billing_flag(ci, billing_on, ready):
    keys = annotate([entry(1, ci=ci)], billing_on=billing_on)
    assert bool(keys["review_open"]) is ready


def test_an_active_reviewer_closes_review_open_and_is_reported():
    keys = annotate([entry(1), entry(2)], reviewing={1})
    assert keys == {"review_open": [], "reviewer_active": True}


def test_a_dolev_route_is_in_the_window_with_its_line():
    queue = [entry(1)]
    keys = annotate(queue, routes={1: DOLEV_ROUTE})
    assert queue[0]["window"] is True
    assert queue[0]["window_line"] == "המשימה עולה כסף."
    assert keys["review_open"] == []


def test_a_reviewer_that_passed_it_on_puts_it_in_the_window_with_the_reason():
    queue = [entry(1)]
    annotate(queue, reviews={1: mark("dolev", "התוכנית משתנה")})
    assert queue[0]["window"] is True
    assert queue[0]["window_line"] == ("הסוקר העביר לדולב: התוכנית משתנה (https://x/r)")


def test_a_pr_the_reviewer_approved_is_neither_in_the_window_nor_open():
    queue = [entry(1)]
    keys = annotate(queue, reviews={1: mark("approved")})
    assert queue[0]["window"] is False
    assert keys["review_open"] == []


def test_a_reviewer_that_was_not_opened_for_this_head_goes_to_the_window():
    queue = [entry(1), entry(2)]
    annotate(queue, skipped={(1, "sha101"), (2, "other")})
    assert [e["window"] for e in queue] == [True, False]
    assert queue[0]["reviewer_skipped"] is True


def test_skipped_heads_read_only_orchestrator_comments():
    url = "https://api.github.com/repos/a/b/issues/1"
    comments = [
        {
            "issue_url": url,
            "body": "<!-- orchestrator -->\n<!-- reviewer-not-opened: abc1234 -->",
        },
        {"issue_url": url, "body": "<!-- reviewer-not-opened: def5678 -->"},
    ]
    assert review_queue.skipped_heads(comments) == {(1, "abc1234")}


def test_a_spec_pr_with_a_box_in_its_issue_is_not_checked_for_boxes():
    boxes = "### שאלות פתוחות\n\n- [ ] שאלה?\n"
    queue = [entry(1, kind="spec", numbers=[1])]
    keys = annotate(queue, body_of=lambda n: boxes)
    assert [r["number"] for r in keys["review_open"]] == [1]


def test_the_marks_of_the_reviewer_are_the_ones_the_queue_reads():
    assert review_queue.DOLEV == review_marks.DOLEV
