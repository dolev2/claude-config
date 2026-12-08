"""sprint_evals.py: who runs the skill evals now (S-2.28, claude-config #708)."""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprint_evals  # noqa: E402
from test_sprint_state import node, numbers, run, sprint_state  # noqa: E402

MARK = "הרצת תרחישים: כן"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (MARK, True),
        (f"goal\n\n{MARK}\n\nmore", True),
        (f"  {MARK}  ", True),
        (f"`{MARK}`", False),
        (f"אפשר לכתוב {MARK} כדי לבקש", False),
        ("הרצת תרחישים: לא", False),
        ("", False),
        (None, False),
    ],
)
def test_marked_needs_the_line_alone(text, expected):
    assert sprint_evals.marked(text) is expected


SPEC = """#### S-1.1 · evals at the end
**מצב:** פתוח (#5)

**מתי היא נעשית:** בסוף הספרינט, אחרי ההרצה המלאה.

#### S-1.2 · ordinary
**מצב:** פתוח (#6)

הוא נעשה כרגיל.

#### S-1.3 · done at the end, but done
**מצב:** Done (#7)

**מתי היא נעשית:** בסוף הספרינט.
"""


def test_a_part_done_at_the_end_of_the_sprint_names_its_issue():
    assert sprint_evals.end_of_sprint_issues({"s.md": SPEC}) == {5}


def test_eval_issues_reads_body_comment_and_spec_for_open_issues_only():
    nodes = [node(1), node(2), node(3), node(4)]
    nodes[1]["body"] += f"\n{MARK}\n"
    found = sprint_evals.eval_issues(nodes, [(3, MARK), (99, MARK)], {4, 98})
    assert found == {2, 3, 4}


def test_hold_by_evals():
    assert sprint_evals.hold_by_evals(2, {1, 2}, [1]) == {"number": 2, "by": [1]}
    assert sprint_evals.hold_by_evals(2, {1, 2}, [2]) is None
    assert sprint_evals.hold_by_evals(2, {1, 2}, []) is None
    assert sprint_evals.hold_by_evals(3, {1, 2}, [1]) is None


# The dispatch gate: one evals child at a time.


def test_two_ready_evals_issues_go_out_one_after_the_other():
    result = run(node(1, files=["a.py"]), node(2, files=["b.py"]), evals={1, 2})
    assert numbers(result["dispatch"]) == [1]
    assert result["held_by_evals"] == [{"number": 2, "by": [1]}]


def test_the_held_issue_names_the_child_that_runs():
    result = run(
        node(1, files=["a.py"]), node(2, files=["b.py"]), claimed=[1], evals={1, 2}
    )
    assert numbers(result["dispatch"]) == []
    assert result["held_by_evals"] == [{"number": 2, "by": [1]}]


def test_a_skill_issue_without_the_line_opens_beside_an_evals_child():
    result = run(
        node(1, files=["a.py"]),
        node(2, files=["b.py"], labels=("task", "area:skills")),
        claimed=[1],
        evals={1},
    )
    assert numbers(result["dispatch"]) == [2]
    assert result["held_by_evals"] == []


def test_an_evals_issue_claimed_by_itself_does_not_hold_itself():
    result = run(node(1, files=["a.py"]), claimed=[1], evals={1})
    assert result["held_by_evals"] == []


def test_a_claimed_evals_child_holds_every_evals_issue():
    result = run(
        node(2, files=["b.py"]),
        node(3, files=["c.py"]),
        node(4, files=["d.py"]),
        claimed=[1],
        evals={1, 2, 3},
    )
    assert numbers(result["dispatch"]) == [4]
    assert [h["number"] for h in result["held_by_evals"]] == [2, 3]


def test_without_evals_issues_nothing_changes():
    result = run(node(1, files=["a.py"]), node(2, files=["b.py"]))
    assert numbers(result["dispatch"]) == [1, 2]
    assert result["held_by_evals"] == []


def test_an_issue_held_by_overlap_does_not_take_the_evals_slot():
    result = run(
        node(1, files=["a.py"]),
        node(2, files=["a.py"]),
        node(3, files=["c.py"]),
        claimed=[],
        evals={2, 3},
        branches={},
    )
    # 1 and 2 share a file: 2 waits for 1 by overlap, so 3 may take the slot.
    assert numbers(result["dispatch"]) == [1, 3]
    assert numbers(result["held_by_overlap"]) == [2]
    assert result["held_by_evals"] == []


# --may-evals: Dolev's request in a PR waits for another evals child (question 3).

state_mod = sprint_state


def may_evals(*nodes, number=1, evals=(), branches=None):
    branches = branches or {}
    return state_mod.may_run_evals(
        list(nodes),
        "W1",
        number,
        set(evals),
        lambda branch: set(branches.get(branch, ())),
    )


def test_another_evals_child_with_changed_files_holds_the_run():
    result = may_evals(
        node(1, branch="claude/issue-1-x"),
        node(2),
        number=2,
        evals={1},
        branches={"claude/issue-1-x": ["a.py"]},
    )
    assert result == {"may_run_evals": False, "holders": [1]}


def test_two_waiting_evals_children_do_not_hold_each_other():
    branches = {"claude/issue-1-x": ["a.py"], "claude/issue-2-x": ["b.py"]}
    nodes = (node(1, branch="claude/issue-1-x"), node(2, branch="claude/issue-2-x"))
    assert may_evals(*nodes, number=1, evals={1, 2}, branches=branches)["may_run_evals"]
    assert may_evals(*nodes, number=2, evals={1, 2}, branches=branches)["holders"] == [
        1
    ]


def test_an_evals_issue_with_no_commits_does_not_hold_the_run():
    result = may_evals(node(1), node(2, branch="claude/issue-2-x"), evals={2})
    assert result == {"may_run_evals": True, "holders": []}


def test_an_evals_issue_already_in_review_does_not_hold_the_run():
    result = may_evals(
        node(1),
        node(2, "in-review", branch="claude/issue-2-x"),
        evals={2},
        branches={"claude/issue-2-x": ["a.py"]},
    )
    assert result["may_run_evals"] is True


def test_a_child_that_only_touches_a_skill_does_not_hold_the_run():
    result = may_evals(
        node(1),
        node(2, branch="claude/issue-2-x", labels=("task", "area:skills")),
        branches={"claude/issue-2-x": ["a.py"]},
    )
    assert result["may_run_evals"] is True


def test_waiting_for_evals_stops_when_the_holder_is_done():
    answers = iter(
        [
            {"may_run_evals": False, "holders": [2]},
            {"may_run_evals": True, "holders": []},
        ]
    )
    slept = []
    result = state_mod.wait_to_code(
        lambda: next(answers), 30, sleep=slept.append, key="may_run_evals"
    )
    assert result["may_run_evals"] is True
    assert slept == [300]
