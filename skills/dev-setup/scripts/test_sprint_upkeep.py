"""sprint_upkeep.py: the workflows' jobs, run locally on the sprint (S-1.113)."""

import pytest
import sprint_upkeep

SPRINT = {"number": 4, "title": "W1", "state": "open"}
LATER = {"number": 9, "title": "W2", "state": "open"}


def issue(
    number, state="open", labels=("task", "status:explore"), reason=None, **extra
):
    """An issue as the REST list shows it."""
    return {
        "number": number,
        "title": f"issue {number}",
        "state": state,
        "state_reason": reason,
        "milestone": extra.pop("milestone", SPRINT),
        "labels": [{"name": name} for name in labels],
        **extra,
    }


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub: open and closed lists, the guard's answers, and the writes."""
    state = {"open": [], "closed": [], "guard": {}, "marked": [], "guarded": []}

    def fake_list(path):
        return state["closed"] if "state=closed" in path else state["open"]

    def fake_guard(repo, number):
        state["guarded"].append(number)
        return state["guard"].get(number, f"#{number}: valid")

    def fake_mark_done(repo, item):
        state["marked"].append(item["number"])

    monkeypatch.setattr(sprint_upkeep, "api_list", fake_list)
    monkeypatch.setattr(sprint_upkeep, "guard", fake_guard)
    monkeypatch.setattr(sprint_upkeep, "mark_done", fake_mark_done)
    return state


def run():
    return sprint_upkeep.main(["--repo", "acme/widgets"])


@pytest.mark.parametrize(
    ("labels", "reason", "expected"),
    [
        (("task", "status:in-review"), "completed", True),
        (("task", "status:backlog"), None, False),
        (("decision",), "completed", True),
        (("task", "status:done"), "completed", False),
        (("task", "status:in-review"), "not_planned", False),
        (("task",), "completed", False),
    ],
)
def test_which_closed_issue_needs_done(labels, reason, expected):
    closed = issue(1, state="closed", labels=labels, reason=reason)
    assert sprint_upkeep.needs_done(closed) is expected


def test_a_hand_closed_issue_gets_done_and_a_line(github, capsys):
    github["open"] = [issue(2)]
    github["closed"] = [
        issue(5, "closed", ("task", "status:in-review"), "completed"),
        issue(3, "closed", ("task", "status:done"), "completed"),
    ]
    assert run() == 0
    assert github["marked"] == [5]
    assert capsys.readouterr().out == "#5 issue 5: קיבל status:done\n"


def test_the_guard_runs_on_every_open_issue_of_the_sprint_only(github, capsys):
    github["open"] = [issue(2), issue(7), issue(8, milestone=LATER)]
    github["guard"] = {7: "#7: wrong_goal, labelled and commented"}
    assert run() == 0
    assert github["guarded"] == [2, 7]
    assert capsys.readouterr().out == (
        "מטרת הספרינט: #7: wrong_goal, labelled and commented\n"
    )


def test_no_sprint_does_nothing(github, capsys):
    github["open"] = [issue(2, milestone=None)]
    assert run() == 0
    assert github["guarded"] == []
    assert capsys.readouterr().out == ""


def test_a_github_failure_exits_1(github, monkeypatch):
    github["open"] = [issue(2)]

    def broken(repo, number):
        raise sprint_upkeep.GitHubError("boom")

    monkeypatch.setattr(sprint_upkeep, "guard", broken)
    assert run() == 1


def test_lines_before_a_failure_are_printed(github, monkeypatch, capsys):
    github["open"] = [issue(2), issue(7)]
    github["guard"] = {2: "#2: wrong_goal, labelled and commented"}

    def guard_then_fail(repo, number):
        if number == 7:
            raise sprint_upkeep.GitHubError("boom")
        return github["guard"][number]

    monkeypatch.setattr(sprint_upkeep, "guard", guard_then_fail)
    assert run() == 1
    assert capsys.readouterr().out == (
        "מטרת הספרינט: #2: wrong_goal, labelled and commented\n"
    )


def test_bad_arguments_exit_2():
    assert sprint_upkeep.main(["--nope"]) == 2
