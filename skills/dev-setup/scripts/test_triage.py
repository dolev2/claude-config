"""triage.py: every open issue with no milestone moves into Triage (S-1.86)."""

import pytest
import triage


def issue(number, milestone=None, pr=False):
    """An open issue (or PR) as REST lists it."""
    found = {"number": number, "title": f"issue {number}", "milestone": milestone}
    return {**found, "pull_request": {}} if pr else found


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub: `issues` and `milestones` to list, and the writes made."""
    state = {"issues": [], "milestones": [], "writes": []}

    def fake_list(path):
        return state["milestones"] if "/milestones" in path else state["issues"]

    def fake_api(path, *flags):
        state["writes"].append((path, flags))
        return "9\n" if path.endswith("/milestones") else "{}"

    monkeypatch.setattr(triage, "api_list", fake_list)
    monkeypatch.setattr(triage, "gh_api", fake_api)
    return state


def run(*argv):
    return triage.main(["--repo", "acme/widgets", *argv])


def test_an_issue_without_a_milestone_moves_with_a_comment(github, capsys):
    github["milestones"] = [{"number": 4, "title": "Triage", "state": "open"}]
    github["issues"] = [issue(7), issue(3, milestone={"number": 2, "title": "W1"})]
    assert run() == 0
    assert github["writes"] == [
        ("repos/acme/widgets/issues/7", ("-X", "PATCH", "-F", "milestone=4")),
        (
            "repos/acme/widgets/issues/7/comments",
            ("-X", "POST", "-f", f"body={triage.COMMENT}"),
        ),
    ]
    assert capsys.readouterr().out == "#7 issue 7\n"


def test_a_pull_request_is_left_alone(github, capsys):
    github["issues"] = [issue(5, pr=True)]
    assert run() == 0
    assert github["writes"] == []
    assert capsys.readouterr().out == ""


def test_a_missing_triage_milestone_is_opened_with_its_description(github):
    github["milestones"] = [{"number": 1, "title": "Triage sprint", "state": "open"}]
    github["issues"] = [issue(7)]
    run()
    path, flags = github["writes"][0]
    assert path == "repos/acme/widgets/milestones"
    assert "title=Triage" in flags
    assert f"description={triage.TRIAGE_DESCRIPTION}" in flags
    assert github["writes"][1][1][-1] == "milestone=9"


def test_a_closed_triage_milestone_is_reopened(github):
    github["milestones"] = [{"number": 4, "title": "Triage", "state": "closed"}]
    github["issues"] = [issue(7)]
    run()
    assert github["writes"][0] == (
        "repos/acme/widgets/milestones/4",
        ("-X", "PATCH", "-f", "state=open"),
    )
    assert github["writes"][1][1][-1] == "milestone=4"


def test_ensure_milestone_only_prints_its_number(github, capsys):
    github["milestones"] = [{"number": 4, "title": "Triage", "state": "open"}]
    github["issues"] = [issue(7)]
    assert run("--ensure-milestone") == 0
    assert github["writes"] == []
    assert capsys.readouterr().out == "4\n"


def test_dry_run_writes_nothing(github, capsys):
    github["issues"] = [issue(8), issue(7)]
    assert run("--dry-run") == 0
    assert github["writes"] == []
    assert capsys.readouterr().out == "#7 issue 7\n#8 issue 8\n"


def test_nothing_to_move_reads_no_milestones(github):
    github["issues"] = [issue(3, milestone={"number": 2, "title": "W1"})]
    assert run() == 0
    assert github["writes"] == []
