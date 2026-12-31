"""sprint_proposals.py: which backlog issues are approved proposals, and their stage."""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import spec_exempt  # noqa: E402
import sprint_proposals  # noqa: E402

GATE_BODY = (
    "### מה רוצים\n\ngoal\n\n### הקשר / קישורים\n\nאפיון: docs/specs/r.md S-1.2\n\n"
    "---\n### Plan\n\n_טרם נכתבה תוכנית._\n"
)


def node(
    number=1,
    status="backlog",
    labels=(),
    milestone="W1",
    subs=(),
    body="",
    blocked_by=(),
):
    names = [f"status:{status}", *labels] if status else list(labels)
    return {
        "number": number,
        "title": f"issue {number}",
        "body": body,
        "labels": {"nodes": [{"name": name} for name in names]},
        "milestone": {"number": 1, "title": milestone, "state": "OPEN"}
        if milestone
        else None,
        "blockedBy": {"nodes": [{"number": n, "state": "OPEN"} for n in blocked_by]},
        "blocking": {"nodes": []},
        "subIssues": {"nodes": [{"number": n, "state": "OPEN"} for n in subs]},
    }


def pr(number=40, state="open", branch="claude/spec-x", questions="_אין._"):
    return {
        "number": number,
        "state": state,
        "branch": branch,
        "body": f"Refs #1\n\n### שאלות פתוחות\n{questions}\n",
        "headSha": f"sha{number}",
    }


@pytest.mark.parametrize(
    ("issue", "expected"),
    [
        (node(), True),
        (node(body=GATE_BODY), True),
        (node(milestone=None), False),
        (node(milestone="W2"), False),
        (node(labels=("bug",)), False),
        (node(subs=[5]), False),
        (node(labels=("costs-money",)), False),
        (node(labels=("paused",)), False),
        (node(status="explore"), False),
        (node(status=None), False),
    ],
    ids=[
        "backlog-in-sprint",
        "sent-back-by-the-gate",
        "no-milestone",
        "other-sprint",
        "bug",
        "umbrella",
        "costs-money",
        "paused",
        "not-backlog",
        "no-status",
    ],
)
def test_is_proposal(issue, expected):
    assert sprint_proposals.is_proposal(issue, "W1") is expected


@pytest.mark.parametrize(
    ("prs", "claimed", "expected"),
    [
        ([], False, ("waiting", None)),
        ([], True, ("writing", None)),
        ([pr()], True, ("writing", 40)),
        ([pr(questions="- [ ] which?\n- [x] done")], False, ("questions", 40)),
        ([pr(questions="- [x] done")], False, ("review", 40)),
        ([pr(state="merged")], False, ("breakdown", 40)),
        ([pr(state="closed")], False, ("waiting", None)),
        ([pr(branch="claude/issue-1-code")], False, ("waiting", None)),
        ([pr(41, "merged"), pr(42)], False, ("review", 42)),
    ],
    ids=[
        "waiting",
        "writing",
        "writing-a-revision",
        "questions",
        "review",
        "breakdown",
        "closed-unmerged",
        "not-a-spec-branch",
        "open-wins-over-merged",
    ],
)
def test_stage(prs, claimed, expected):
    name, found = sprint_proposals.stage(prs, claimed)
    assert (name, found["number"] if found else None) == expected


@pytest.mark.parametrize(
    ("prs", "claimed", "expected"),
    [
        ([], False, ("breakdown", None)),
        ([pr(state="merged")], False, ("breakdown", 40)),
        ([pr()], False, ("review", 40)),
        ([], True, ("writing", None)),
    ],
    ids=["no-pr", "merged-pr", "open-pr-wins", "claimed-wins"],
)
def test_stage_of_an_issue_an_open_part_names(prs, claimed, expected):
    name, found = sprint_proposals.stage(prs, claimed, ["S-2.3"])
    assert (name, found["number"] if found else None) == expected


def test_a_box_outside_the_questions_section_is_no_question():
    body = "### מה נוסף\n- [ ] a part\n\n### שאלות פתוחות\n_אין._\n"
    assert not sprint_proposals.has_open_question(body)


def test_proposals_are_by_number_with_their_stage():
    nodes = [node(7), node(3), node(5, status="explore"), node(9, milestone="W2")]
    found, cycles = sprint_proposals.proposals(
        nodes, "W1", [7], lambda n: [pr(40)] if n == 3 else []
    )
    assert cycles == []
    assert [(p["number"], p["stage"], p["pr"]) for p in found] == [
        (3, "review", 40),
        (7, "writing", None),
    ]


def test_proposals_carry_the_open_parts_that_name_them():
    found, _ = sprint_proposals.proposals(
        [node(3), node(6)], "W1", [], lambda n: [], {6: ["S-2.3"]}
    )
    assert [(p["number"], p["stage"], p["parts"]) for p in found] == [
        (3, "waiting", []),
        (6, "breakdown", ["S-2.3"]),
    ]


def test_proposals_come_in_dependency_order_with_what_they_wait_on():
    """S-2.27 (#707): a blocker first; a blocker that is no proposal changes nothing."""
    nodes = [
        node(3, blocked_by=[5, 8]),
        node(5),
        node(8, status="ready-to-execute"),
        node(9, blocked_by=[3]),
    ]
    found, cycles = sprint_proposals.proposals(nodes, "W1", [], lambda n: [])
    assert [(p["number"], p["waits_on"]) for p in found] == [
        (5, []),
        (3, [5]),
        (9, [3]),
    ]
    assert cycles == []
    dispatch, held = sprint_proposals.spec_split(found, "f")
    assert [row["numbers"] for row in dispatch] == [[5, 3, 9]]
    assert held == []


def test_proposals_in_a_cycle_come_by_number_and_are_named():
    """A cycle is named once: its members do not wait on each other in the rows."""
    nodes = [
        node(4, blocked_by=[2]),
        node(2, blocked_by=[4, 7]),
        node(7),
        node(9, blocked_by=[4]),
    ]
    found, cycles = sprint_proposals.proposals(nodes, "W1", [], lambda n: [])
    assert [(p["number"], p["waits_on"]) for p in found] == [
        (7, []),
        (2, [7]),
        (4, []),
        (9, [4]),
    ]
    assert cycles == [[2, 4]]


def test_spec_split_sends_every_waiting_proposal_to_one_spec_child():
    """S-1.95 (#706): one child, one PR, in the order `found` comes in."""
    found = [
        {"number": 4, "title": "b", "stage": "waiting"},
        {"number": 3, "title": "a", "stage": "waiting"},
        {"number": 6, "title": "c", "stage": "breakdown"},
        {"number": 7, "title": "d", "stage": "waiting"},
    ]
    dispatch, held = sprint_proposals.spec_split(found, "docs/specs/r.md")
    assert dispatch == [
        {
            "number": 4,
            "numbers": [4, 3, 7],
            "title": "b",
            "status": "spec",
            "kind": None,
            "waiting": [],
            "prompt": "תכתוב אפיון ל-#4, #3, #7",
            "model": "opus",
            "effort": "high",
        }
    ]
    assert held == []


def test_spec_split_of_one_proposal_names_it_alone():
    found = [{"number": 3, "title": "a", "stage": "waiting"}]
    dispatch, _ = sprint_proposals.spec_split(found, "f")
    assert (dispatch[0]["numbers"], dispatch[0]["prompt"]) == ([3], "תכתוב אפיון ל-#3")


@pytest.mark.parametrize("in_flight", ["writing", "questions", "review"])
def test_an_open_spec_holds_the_next_proposal(in_flight):
    found = [
        {"number": 3, "title": "a", "stage": in_flight},
        {"number": 4, "title": "b", "stage": "waiting"},
        {"number": 5, "title": "c", "stage": "waiting"},
    ]
    dispatch, held = sprint_proposals.spec_split(found, "f")
    assert dispatch == []
    assert held == [
        {"number": 4, "with": [3], "files": ["f"]},
        {"number": 5, "with": [3], "files": ["f"]},
    ]


def test_spec_split_with_nothing_waiting_is_empty():
    found = [{"number": 3, "title": "a", "stage": "breakdown"}]
    assert sprint_proposals.spec_split(found, "f") == ([], [])


def clean(pr):
    return {"mergeable_state": "clean", "ci": "success"}


def review(number, pr, stage="review"):
    return {"number": number, "stage": stage, "pr": pr, "head_sha": f"sha{pr}"}


def test_spec_merge_queue_one_row_per_pr():
    """S-1.95 (#706): proposals one PR writes are one row; another PR overlaps."""
    found = [review(3, 40), review(4, 40), review(5, 41), review(6, None, "writing")]
    rows = sprint_proposals.spec_merge_queue(found, "f", clean)
    assert [(r["number"], r["numbers"], r["pr"]) for r in rows] == [
        (3, [3, 4], 40),
        (5, [5], 41),
    ]
    assert rows[0]["overlaps"] == [
        {"number": 5, "files": ["f"]},
        {"number": 6, "files": ["f"]},
    ]
    assert rows[1]["overlaps"] == [
        {"number": 3, "files": ["f"]},
        {"number": 4, "files": ["f"]},
        {"number": 6, "files": ["f"]},
    ]


def test_spec_merge_queue_with_nothing_in_review_is_empty():
    found = [review(3, None, "waiting")]
    assert sprint_proposals.spec_merge_queue(found, "f", clean) == []


@pytest.mark.parametrize("other", ["writing", "questions"])
def test_a_spec_pr_with_a_proposal_not_ready_is_no_row(other):
    """One proposal of the PR still written or asked about holds the whole PR."""
    found = [review(3, 40), review(4, 40, other)]
    assert sprint_proposals.spec_merge_queue(found, "f", clean) == []


def test_an_exempt_proposal_gets_no_spec_child():
    nodes = [node(1, labels=("process",)), node(2)]
    exempt = spec_exempt.rule("o/r", "")
    found, _ = sprint_proposals.proposals(
        nodes, "W1", [], lambda number: [], exempt=exempt
    )
    assert [(p["number"], p["stage"]) for p in found] == [(1, "exempt"), (2, "waiting")]
    dispatch, _ = sprint_proposals.spec_split(found, "docs/specs/r.md")
    assert [row["numbers"] for row in dispatch] == [[2]]


@pytest.mark.parametrize(
    ("prs", "claimed", "parts", "expected"),
    [
        ([], False, None, "exempt"),
        ([], True, None, "writing"),
        ([], False, ["S-1.1"], "breakdown"),
        ([pr()], False, None, "review"),
    ],
)
def test_the_stage_of_an_exempt_proposal(prs, claimed, parts, expected):
    assert sprint_proposals.stage(prs, claimed, parts, True)[0] == expected
