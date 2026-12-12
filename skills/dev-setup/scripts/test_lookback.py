"""lookback.py: the look back at the model table every WINDOW merges (S-1.107)."""

import json
from argparse import Namespace
from pathlib import Path

import lookback
import pytest

START = "2026-12-07T18:04:46Z"


def stamp(n: int) -> str:
    """The n-th merge time, one minute apart, after START."""
    return f"2026-12-08T10:{n:02d}:00Z"


def pulls(count: int) -> list[dict]:
    """Search results for `count` merged pull requests."""
    return [
        {"number": n, "pull_request": {"merged_at": stamp(n)}} for n in range(count)
    ]


def row(cost: float, tokens: float = 1000) -> dict:
    """A usage report row."""
    return {"tokens": tokens, "cost": cost, "models": ["opus"], "priced": True}


def task(number: int, repair: bool = False, escalated: tuple = ()) -> dict:
    """A measured task with a record."""
    record = {
        "repair": repair,
        "escalations": [{"stage": s, "reason": "x"} for s in escalated],
    }
    return {"repo": "o/r", "issue": number, "records": [record]}


@pytest.fixture
def github(monkeypatch, tmp_path: Path):
    """A fake GitHub and report: `merged`, `looks`, `bugs`, `tasks`, and `writes`."""
    state = {
        "merged": pulls(30),
        "looks": [],
        "bugs": [],
        "tasks": [task(n) for n in range(30)],
        "after": {"spec": row(1.0), "plan": row(2.0), "code": row(0.5)},
        "writes": [],
        "recent": [],
        "late": [],
        "gets": 0,
    }

    def fake_search(query: str) -> list[dict]:
        if "is:pr" in query:
            return state["merged"]
        if "label:bug" in query:
            return state["bugs"]
        return state["looks"]

    def fake_api(path: str, *flags: str) -> str:
        if "-X" not in flags:
            state["gets"] += 1
            late = state["gets"] > 1 and state["late"]
            return json.dumps(state["late"] if late else state["recent"])
        state["writes"].append((path, flags))
        return json.dumps({"number": 900 + len(state["writes"])})

    base = tmp_path / "b.json"
    base.write_text(json.dumps({"period": {"to": START}}), encoding="utf-8")
    state["baseline"] = str(base)
    monkeypatch.setattr(lookback, "search", fake_search)
    monkeypatch.setattr(lookback, "gh_api", fake_api)
    monkeypatch.setattr(lookback, "triage_number", lambda repo: 7)
    monkeypatch.setattr(
        lookback.usage,
        "build_report",
        lambda args: ("REPORT", state["after"], state["tasks"]),
    )
    return state


def run(github, *extra: str) -> int:
    """Runs `check` on o/r with the fake baseline."""
    return lookback.main(
        ["check", "--repo", "o/r", "--baseline", github["baseline"], *extra]
    )


def closed(github) -> bool:
    """Whether the proposal was closed after it opened."""
    return any("state=closed" in flags for _, flags in github["writes"][1:])


def test_29_merges_print_nothing(github, capsys):
    github["merged"] = pulls(29)
    assert run(github) == 0
    assert capsys.readouterr().out == ""
    assert github["writes"] == []


def test_the_30th_opens_a_proposal_in_triage(github, capsys):
    assert run(github) == 0
    path, flags = github["writes"][0]
    assert path == "repos/o/r/issues"
    assert "milestone=7" in flags
    assert "labels[]=status:backlog" in flags
    assert "#901" in capsys.readouterr().out


def test_the_31st_merge_starts_the_next_window(github):
    """The look ends at the 30th merge; a look found at that time counts from it."""
    github["merged"] = pulls(30)
    github["looks"] = [
        {
            "number": 1,
            "title": f"{lookback.TITLE}: x",
            "body": f'<!-- usage-lookback: {{"window_end": "{stamp(29)}"}} -->',
        }
    ]
    assert lookback.previous_end("o/r") == stamp(29)
    github["merged"] = [
        m for m in pulls(31) if m["pull_request"]["merged_at"] > stamp(29)
    ]
    assert run(github) == 0
    assert github["writes"] == []


def test_a_look_with_a_broken_marker_is_not_the_anchor(github):
    github["looks"] = [
        {"title": f"{lookback.TITLE}: x", "number": 1, "body": "no marker"},
        {
            "title": "something else",
            "body": '<!-- usage-lookback: {"window_end": "z"} -->',
        },
    ]
    assert lookback.previous_end("o/r") is None


def test_unmerged_or_old_pulls_are_not_counted(github):
    github["merged"] = [
        {"pull_request": {"merged_at": None}},
        {"pull_request": {"merged_at": START}},
        {"pull_request": {"merged_at": stamp(1)}},
    ]
    assert lookback.merged_since("o/r", START) == [stamp(1)]


def test_the_window_ends_at_the_30th_merge(github):
    github["merged"] = pulls(33)
    run(github)
    body = dict(f.split("=", 1) for f in github["writes"][0][1] if "=" in f)["body"]
    assert f'"window_end": "{stamp(29)}"' in body


def test_fewer_than_30_measured_tasks_closes_the_proposal(github):
    github["tasks"] = [task(n) for n in range(12)]
    run(github)
    body = github["writes"][0][1][5]
    assert "נמדדו 12 משימות מתוך 30" in body
    assert closed(github)


def test_nothing_to_propose_closes_it_with_the_report(github):
    """A repair round blocks the cheaper suggestion: only the top stage shows."""
    github["tasks"] = [task(n, repair=True) for n in range(30)]
    run(github)
    body = github["writes"][0][1][5]
    assert "הטבלה נשארת" in body
    assert "REPORT" in body
    assert closed(github)


def test_a_strong_stage_that_never_failed_keeps_the_proposal_open(github):
    run(github)
    body = github["writes"][0][1][5]
    assert "אולי אפשר להוזיל" in body
    assert not closed(github)


def test_a_bug_in_the_window_blocks_the_cheaper_suggestion(github):
    github["bugs"] = [{"number": 5, "body": "breaks #3"}]
    run(github)
    assert "אולי אפשר להוזיל" not in github["writes"][0][1][5]
    assert closed(github)


def test_bug_naming_no_task_of_the_window_is_ignored():
    assert lookback.findings({"spec": row(1)}, [task(1)], [])["cheapen"] == ["spec"]


def test_escalation_share_is_checked_at_the_line(github):
    share = 0.25
    count = 30
    just = int(count * share)  # 7 of 30 is below, 8 is above
    below = [task(n, escalated=("code",)) for n in range(just)]
    rest = [task(n) for n in range(100, 100 + count - just)]
    found = lookback.findings({"code": row(1)}, below + rest, [])
    assert found["escalating"] == []
    above = [task(n, escalated=("code",)) for n in range(just + 1)]
    rest = [task(n) for n in range(100, 100 + count - just - 1)]
    found = lookback.findings({"code": row(1)}, above + rest, [])
    assert found["escalating"] == ["code"]


def test_no_escalation_data_gives_no_escalation_finding():
    found = lookback.findings({"code": row(1)}, [task(n) for n in range(30)], [])
    assert found["escalating"] == []


def test_the_top_stage_ignores_the_shared_plan_code_row():
    after = {"plan_code": row(9), "plan": row(3), "code": row(1)}
    assert lookback.findings(after, [task(1)], [])["top"] == "plan"


def test_a_twin_look_with_the_same_window_end_is_closed(github):
    """A look from another session appears after this one opened: the higher closes."""
    marker = json.dumps({"window_end": stamp(29)})
    github["late"] = [
        {
            "number": 3,
            "title": f"{lookback.TITLE}: x",
            "body": f"<!-- usage-lookback: {marker} -->",
        }
    ]
    run(github)
    assert closed(github)


def test_a_broken_marker_does_not_stop_the_check(github):
    github["looks"] = [
        {
            "number": 4,
            "title": f"{lookback.TITLE}: x",
            "body": "<!-- usage-lookback: {oops -->",
        }
    ]
    assert lookback.previous_end("o/r") is None
    assert run(github) == 0


def test_a_look_opened_a_moment_ago_is_found_by_rest(github):
    marker = json.dumps({"window_end": stamp(5)})
    github["recent"] = [
        {
            "number": 8,
            "title": f"{lookback.TITLE}: x",
            "body": f"<!-- usage-lookback: {marker} -->",
        }
    ]
    assert lookback.previous_end("o/r") == stamp(5)


def test_the_report_gets_the_end_of_the_window(github, monkeypatch):
    seen = {}

    def spy(args):
        seen["until"] = args.until
        return "REPORT", github["after"], github["tasks"]

    monkeypatch.setattr(lookback.usage, "build_report", spy)
    github["merged"] = pulls(33)
    run(github)
    assert seen["until"] == stamp(29)


def test_dry_run_writes_nothing(github, capsys):
    assert run(github, "--dry-run") == 0
    assert github["writes"] == []
    assert "REPORT" in capsys.readouterr().out


def test_a_github_failure_exits_1(github, monkeypatch, capsys):
    def broken(query: str) -> list:
        raise RuntimeError("HTTP 502")

    monkeypatch.setattr(lookback, "search", broken)
    assert run(github) == 1
    assert "HTTP 502" in capsys.readouterr().err


def test_without_a_baseline_the_check_exits_1(github, tmp_path):
    github["baseline"] = str(tmp_path / "none.json")
    assert run(github) == 1


def test_namespace_is_accepted_by_check(github):
    args = Namespace(repo="o/r", dry_run=True, baseline=github["baseline"])
    assert lookback.check(args) == 0
