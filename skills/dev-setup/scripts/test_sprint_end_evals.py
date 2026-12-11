"""sprint_end_evals.py: does the full skill-evals run of the sprint's end come now."""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprint_end_evals  # noqa: E402

SKILL = "skills/dev-code/SKILL.md"
OTHER = "hooks/guard_main_folder.py"


def row(number, title="t"):
    return {"number": number, "title": title}


def test_a_merged_pr_that_touches_a_skill_runs_its_cases():
    answer = sprint_end_evals.decide([], set(), {SKILL, OTHER})
    assert answer["run"] is True
    assert answer["tags"] == ["dev-code"]
    assert answer["reason"] == ""


def test_pipeline_docs_run_every_skill():
    answer = sprint_end_evals.decide([], set(), {"skills/dev-setup/reference/tests.md"})
    assert answer["run"] is True
    assert len(answer["tags"]) > 1


@pytest.mark.parametrize(
    "files", [{OTHER}, {"evals/README.md"}, set()], ids=["code", "guide", "no-prs"]
)
def test_nothing_that_triggers_the_evals_means_no_run_and_says_so(files):
    answer = sprint_end_evals.decide([], set(), files)
    assert answer["run"] is False
    assert answer["reason"] == sprint_end_evals.NOTHING_TOUCHED


def test_an_open_sprint_issue_holds_the_run_back():
    answer = sprint_end_evals.decide([row(5)], set(), {SKILL})
    assert answer["run"] is False
    assert answer["reason"] == sprint_end_evals.NOT_FINISHED
    assert answer["open"] == [row(5)]


def test_an_open_evals_task_alone_does_not_hold_the_run_back():
    answer = sprint_end_evals.decide([row(7)], {7}, {SKILL})
    assert answer["run"] is True
    assert answer["open"] == []


def test_an_evals_task_beside_another_open_issue_still_waits():
    answer = sprint_end_evals.decide([row(7), row(8)], {7}, {SKILL})
    assert answer["run"] is False
    assert answer["open"] == [row(8)]


def test_a_repo_without_evals_never_runs(monkeypatch):
    monkeypatch.setattr(sprint_end_evals, "RUN_PY", HERE / "missing" / "run.py")
    answer = sprint_end_evals.decide([], set(), {SKILL})
    assert answer["run"] is False
    assert answer["reason"] == sprint_end_evals.NO_EVALS


def pull(number, body, merged=True):
    return {
        "number": number,
        "body": body,
        "head": {"sha": f"sha{number}"},
        "merged_at": "2026-12-01T00:00:00Z" if merged else None,
    }


def fake_github(monkeypatch, issues, pulls, files):
    monkeypatch.setattr(
        sprint_end_evals.follow_ups, "fetch", lambda repo, sprint: (issues, [], pulls)
    )
    monkeypatch.setattr(sprint_end_evals, "specs_or_warning", lambda base: ({}, None))
    monkeypatch.setattr(sprint_end_evals, "pr_files", lambda repo, n: files[n])


def issue(number, state):
    return {"number": number, "title": f"i{number}", "state": state, "body": ""}


def test_reads_the_files_of_merged_prs_of_closed_issues_only(monkeypatch):
    fake_github(
        monkeypatch,
        [issue(1, "closed"), issue(2, "closed")],
        [pull(11, "Closes #1"), pull(12, "Closes #2", merged=False)],
        {11: {SKILL}, 12: {OTHER}},
    )
    answer = sprint_end_evals.read_sprint("o/r", "S", "main")
    assert answer["run"] is True
    assert answer["touched"] == [SKILL]


def test_a_sprint_with_an_open_issue_is_not_finished(monkeypatch):
    fake_github(monkeypatch, [issue(1, "open")], [], {})
    answer = sprint_end_evals.read_sprint("o/r", "S", "main")
    assert answer["run"] is False
    assert answer["open"] == [row(1, "i1")]


def test_main_prints_json(monkeypatch, capsys):
    monkeypatch.setattr(sprint_end_evals, "api", lambda p: {"default_branch": "main"})
    fake_github(
        monkeypatch, [issue(1, "closed")], [pull(11, "Closes #1")], {11: {SKILL}}
    )
    sprint_end_evals.main(["--sprint", "S", "--repo", "o/r"])
    assert json.loads(capsys.readouterr().out)["run"] is True


def test_main_exits_2_when_github_cannot_be_read(monkeypatch, capsys):
    def broken(path):
        raise SystemExit("gh api failed")

    monkeypatch.setattr(sprint_end_evals, "api", broken)
    with pytest.raises(SystemExit) as exit_info:
        sprint_end_evals.main(["--sprint", "S", "--repo", "o/r"])
    assert exit_info.value.code == 2
    assert "gh api failed" in capsys.readouterr().err
