"""close_parents.py: a parent whose children are all closed closes itself (S-1.108)."""

import close_parents
import pytest


def child(number, state="closed", reason="completed"):
    """A sub-issue as REST lists it."""
    return {
        "number": number,
        "title": f"child {number}",
        "state": state,
        "state_reason": reason,
    }


def parent_issue(number, milestone="W1", total=2, labels=("task", "status:backlog")):
    """An open parent as the issue list shows it."""
    return {
        "number": number,
        "title": f"parent {number}",
        "state": "open",
        "labels": [{"name": name} for name in labels],
        "milestone": {"number": 1, "title": milestone, "state": "open"},
        "sub_issues_summary": {"total": total},
    }


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub: `issues`, `children` by parent, `issue` reads, and the writes."""
    state = {"issues": [], "children": {}, "single": {}, "writes": [], "fail": False}

    def fake_list(path):
        if path.endswith("/sub_issues"):
            return state["children"].get(int(path.split("/")[-2]), [])
        return state["issues"]

    def fake_api(path):
        return state["single"][int(path.rsplit("/", 1)[1])]

    def fake_gh_api(path, *flags):
        if state["fail"]:
            raise SystemExit("gh api failed")
        state["writes"].append((path, flags))
        return "{}"

    monkeypatch.setattr(close_parents, "api_list", fake_list)
    monkeypatch.setattr(close_parents, "api", fake_api)
    monkeypatch.setattr(close_parents, "gh_api", fake_gh_api)
    return state


def run(*argv):
    return close_parents.main(["--repo", "acme/widgets", *argv])


def test_the_rule_by_how_the_children_closed():
    rule = close_parents.close_reason
    assert rule([child(1), child(2, reason="not_planned")]) == "completed"
    assert rule([child(1, reason="not_planned"), child(2, reason="duplicate")]) == (
        "not_planned"
    )
    assert rule([child(1), child(2, state="open", reason=None)]) is None
    assert rule([]) is None
    assert rule([child(1, reason=None)]) == "completed"


def test_a_done_parent_closes_with_a_comment_that_lists_its_children(github, capsys):
    github["issues"] = [parent_issue(5)]
    github["single"] = {5: parent_issue(5)}
    github["children"] = {5: [child(7, reason="not_planned"), child(6)]}
    assert run() == 0
    comment, close, *_labels = github["writes"]
    body = comment[1][-1]
    assert body.index("1. #6 child 6: הושלם") < body.index("2. #7 child 7: לא מתוכנן")
    assert close == (
        "repos/acme/widgets/issues/5",
        ("-X", "PATCH", "-f", "state=closed", "-f", "state_reason=completed"),
    )
    assert capsys.readouterr().out == '#5 parent 5: נסגר כ"הושלם"\n'


def test_all_children_cancelled_closes_the_parent_as_not_planned(github, capsys):
    github["issues"] = [parent_issue(5)]
    github["single"] = {5: parent_issue(5)}
    github["children"] = {5: [child(6, reason="duplicate")]}
    run()
    assert github["writes"][1][1][-1] == "state_reason=not_planned"
    assert len(github["writes"]) == 2, "a cancelled parent keeps its status label"
    assert capsys.readouterr().out == '#5 parent 5: נסגר כ"לא מתוכנן"\n'


def test_a_completed_parent_gets_status_done_without_any_workflow(github):
    labels = ("task", "status:backlog", "needs:sprint-goal")
    github["issues"] = [parent_issue(5, labels=labels)]
    github["single"] = {5: parent_issue(5, labels=labels)}
    github["children"] = {5: [child(6)]}
    assert run() == 0
    assert github["writes"][2:] == [
        ("repos/acme/widgets/issues/5/labels/status:backlog", ("-X", "DELETE")),
        (
            "repos/acme/widgets/issues/5/labels",
            ("-X", "POST", "-f", "labels[]=status:done"),
        ),
    ]


def test_a_parent_already_labelled_done_gets_no_label_write(github):
    labels = ("task", "status:done")
    github["issues"] = [parent_issue(5, labels=labels)]
    github["single"] = {5: parent_issue(5, labels=labels)}
    github["children"] = {5: [child(6)]}
    run()
    assert len(github["writes"]) == 2


def test_an_open_child_leaves_the_parent_alone_and_silent(github, capsys):
    github["issues"] = [parent_issue(5)]
    github["children"] = {5: [child(6), child(7, state="open", reason=None)]}
    assert run() == 0
    assert github["writes"] == []
    assert capsys.readouterr().out == ""


def test_only_current_sprint_parents_with_children_are_read(github):
    github["issues"] = [
        parent_issue(5),
        parent_issue(8, milestone="Triage"),
        parent_issue(9, milestone="W2"),
        parent_issue(10, total=0),
    ]
    github["single"] = {5: parent_issue(5)}
    github["children"] = {5: [child(6)]}
    assert close_parents.parents_of_sprint("acme/widgets") == [5]
    assert run() == 0
    assert len(github["writes"]) == 4  # comment, close, two label writes


def test_child_mode_closes_the_parent_in_any_milestone(github, capsys):
    url = "https://api.github.com/repos/acme/widgets/issues/5"
    github["single"] = {
        6: {"number": 6, "parent_issue_url": url},
        5: parent_issue(5, milestone="Triage"),
    }
    github["children"] = {5: [child(6)]}
    assert run("--child", "6") == 0
    assert capsys.readouterr().out == '#5 parent 5: נסגר כ"הושלם"\n'


def test_child_mode_skips_a_child_without_a_parent_and_a_parent_already_closed(github):
    closed = {**parent_issue(5), "state": "closed"}
    github["single"] = {
        6: {"number": 6, "parent_issue_url": None},
        7: {
            "number": 7,
            "parent_issue_url": "https://api.github.com/repos/acme/widgets/issues/5",
        },
        5: closed,
    }
    github["children"] = {5: [child(7)]}
    assert run("--child", "6", "7") == 0
    assert github["writes"] == []


def test_child_mode_never_touches_a_parent_of_another_repo(github, capsys):
    other = "https://api.github.com/repos/acme/other/issues/5"
    github["single"] = {6: {"number": 6, "parent_issue_url": other}}
    assert run("--child", "6") == 0
    assert github["writes"] == []
    assert "acme/other" in capsys.readouterr().err


def test_dry_run_prints_the_same_line_and_writes_nothing(github, capsys):
    github["issues"] = [parent_issue(5)]
    github["single"] = {5: parent_issue(5)}
    github["children"] = {5: [child(6)]}
    assert run("--dry-run") == 0
    assert github["writes"] == []
    assert capsys.readouterr().out == '#5 parent 5: נסגר כ"הושלם"\n'


def test_exit_codes_for_a_failed_write_and_bad_arguments(github):
    github["issues"] = [parent_issue(5)]
    github["single"] = {5: parent_issue(5)}
    github["children"] = {5: [child(6)]}
    github["fail"] = True
    assert run() == 1
    assert run("--child", "x") == 2
