"""sprint_growth.py: when a sprint started, and which issues entered it after."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import sprint_growth
from sprint_growth import added_at, growth, main, sprint_start

SCRIPT = Path(__file__).resolve().parent / "sprint_growth.py"
MILESTONE = {"number": 3, "title": "Sprint 3", "created_at": "2026-11-01T00:00:00Z"}


def issue(number, state="closed", closed_at=None, created_at="2026-11-02T00:00:00Z"):
    return {
        "number": number,
        "state": state,
        "closed_at": closed_at,
        "created_at": created_at,
        "milestone": {"title": "Sprint 3"},
    }


def milestoned(at, title="Sprint 3"):
    return {"event": "milestoned", "created_at": at, "milestone": {"title": title}}


@pytest.mark.parametrize(
    ("earlier", "expected"),
    [
        ([], "2026-11-01T00:00:00Z"),
        ([issue(1, "open")], None),
        (
            [
                issue(1, closed_at="2026-11-05T00:00:00Z"),
                issue(2, closed_at="2026-11-09T00:00:00Z"),
            ],
            "2026-11-09T00:00:00Z",
        ),
        ([{**issue(1, "open"), "pull_request": {}}], "2026-11-01T00:00:00Z"),
        ([issue(1, closed_at="2026-10-20T00:00:00Z")], "2026-11-01T00:00:00Z"),
        (
            [{**issue(1, "open"), "milestone": {"title": "Old", "state": "closed"}}],
            "2026-11-01T00:00:00Z",
        ),
    ],
    ids=[
        "first-sprint",
        "an-earlier-issue-open",
        "latest-closing",
        "a-pr-not-counted",
        "closed-before-it-was-created",
        "open-issue-of-a-closed-milestone",
    ],
)
def test_sprint_start(earlier, expected):
    assert sprint_start(MILESTONE, earlier) == expected


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([milestoned("2026-11-03T00:00:00Z")], "2026-11-03T00:00:00Z"),
        (
            [milestoned("2026-11-03T00:00:00Z"), milestoned("2026-11-07T00:00:00Z")],
            "2026-11-07T00:00:00Z",
        ),
        ([milestoned("2026-11-08T00:00:00Z", "Sprint 9")], "2026-11-02T00:00:00Z"),
        ([], "2026-11-02T00:00:00Z"),
    ],
    ids=["one-event", "the-last-event", "another-milestone", "no-event"],
)
def test_added_at(events, expected):
    assert added_at(issue(5), events) == expected


def test_growth_splits_the_plan_from_what_entered_after():
    earlier = [issue(1, closed_at="2026-11-05T00:00:00Z")]
    issues = [issue(5, "open"), issue(6, "open"), {**issue(7), "pull_request": {}}]
    events = {
        5: [milestoned("2026-11-04T00:00:00Z")],
        6: [milestoned("2026-11-06T00:00:00Z")],
    }

    assert growth(MILESTONE, issues, earlier, events) == {
        "sprint": "Sprint 3",
        "started_at": "2026-11-05T00:00:00Z",
        "total": 2,
        "after_start": [6],
    }


def test_growth_of_a_sprint_that_has_not_started():
    issues = [issue(5, "open")]
    events = {5: [milestoned("2026-11-30T00:00:00Z")]}

    result = growth(MILESTONE, issues, [issue(1, "open")], events)

    assert (result["started_at"], result["after_start"], result["total"]) == (
        None,
        [],
        1,
    )


def fake_lists(monkeypatch, answers):
    def api_list(path):
        for prefix, answer in answers.items():
            if path.startswith(prefix):
                return answer
        raise AssertionError(path)

    monkeypatch.setattr(sprint_growth, "api_list", api_list)


def test_cli_prints_the_current_sprint(monkeypatch, capsys):
    current = {**MILESTONE, "state": "open"}
    earlier = {"number": 2, "title": "Sprint 2", "state": "closed"}
    fake_lists(
        monkeypatch,
        {
            "repos/o/r/milestones": [earlier, current],
            "repos/o/r/issues?state=open": [
                {**issue(5, "open"), "milestone": {**current}}
            ],
            "repos/o/r/issues?state=all&milestone=2": [
                issue(1, closed_at="2026-11-05T00:00:00Z")
            ],
            "repos/o/r/issues?state=all&milestone=3": [issue(5, "open")],
            "repos/o/r/issues/5/events": [milestoned("2026-11-06T00:00:00Z")],
        },
    )

    assert main(["--repo", "o/r"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "sprint": "Sprint 3",
        "started_at": "2026-11-05T00:00:00Z",
        "total": 1,
        "after_start": [5],
    }


def test_cli_without_a_current_sprint_exits_1(monkeypatch, capsys):
    fake_lists(
        monkeypatch,
        {"repos/o/r/milestones": [], "repos/o/r/issues?state=open": []},
    )

    assert main(["--repo", "o/r"]) == 1
    assert "no sprint" in capsys.readouterr().err


# A sprint name in Hebrew, with spaces and punctuation (S-6.5).

HEBREW_SPRINT = "ייצוב: שלב 2 (א')"
HEBREW_LISTS = {
    "repos/o/r/milestones": [
        {"number": 2, "title": "ייצוב", "state": "open"},
        {**MILESTONE, "title": HEBREW_SPRINT, "state": "open"},
    ],
    "repos/o/r/issues?state=all&milestone=2": [],
    "repos/o/r/issues?state=all&milestone=3": [issue(5, "open")],
    "repos/o/r/issues/5/events": [milestoned("2026-11-06T00:00:00Z", HEBREW_SPRINT)],
}


def test_cli_with_a_hebrew_sprint_name(monkeypatch, capsys):
    fake_lists(monkeypatch, HEBREW_LISTS)
    assert main(["--repo", "o/r", "--milestone", HEBREW_SPRINT]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "sprint": HEBREW_SPRINT,
        "started_at": "2026-11-01T00:00:00Z",
        "total": 1,
        "after_start": [5],
    }


FAKE_GH = """#!{python}
import json, sys
answers = json.loads({answers!r})
path = sys.argv[-1]
base, _, query = path.partition("per_page=100&page=")
base = base.rstrip("?&")
found = [rows for prefix, rows in answers.items() if base.startswith(prefix)]
print(json.dumps(found[0] if found and query == "1" else []))
"""


@pytest.mark.skipif(os.name == "nt", reason="the fake gh is a POSIX script")
def test_the_script_prints_a_hebrew_name_on_a_console_that_is_not_utf8(tmp_path):
    # Windows' console is not UTF-8 when PYTHONIOENCODING is unset: the script itself
    # makes its output UTF-8, so a Hebrew sprint name prints and does not crash.
    gh = tmp_path / "gh"
    answers = json.dumps(HEBREW_LISTS, ensure_ascii=False)
    gh.write_text(FAKE_GH.format(python=sys.executable, answers=answers), "utf-8")
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    env["PYTHONIOENCODING"] = "ascii"
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", "o/r", "--milestone", HEBREW_SPRINT],
        capture_output=True,
        env=env,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert json.loads(done.stdout.decode("utf-8"))["sprint"] == HEBREW_SPRINT
