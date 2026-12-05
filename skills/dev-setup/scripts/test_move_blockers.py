"""move_blockers.py: a proposal's blockers move onto its tasks, and back (S-1.94)."""

import re
import subprocess
import sys
from pathlib import Path

import move_blockers
import pytest
from move_blockers import main, moved_body, moved_line

REPO = "o/r"
OTHER = "https://api.github.com/repos/x/y"


class FakeGitHub:
    """Issues and Blocked by links in memory, behind the gh_rest calls of the script."""

    def __init__(self, issues: dict[int, dict]) -> None:
        self.issues = {
            n: {"state": "open", "body": "", "blocked_by": [], **i}
            for n, i in issues.items()
        }
        self.writes: list[str] = []

    def rest(self, number: int) -> dict:
        issue = self.issues[number]
        found = {"id": 1000 + number, "number": number, "state": issue["state"]}
        found["body"] = issue["body"]
        found["repository_url"] = issue.get(
            "repo_url", f"https://api.github.com/repos/{REPO}"
        )
        return found

    def api(self, path: str) -> dict:
        number = int(re.fullmatch(rf"repos/{REPO}/issues/(\d+)", path)[1])
        return self.rest(number)

    def api_list(self, path: str) -> list[dict]:
        match = re.match(rf"repos/{REPO}/issues/(\d+)/dependencies/(\w+)", path)
        number, kind = int(match[1]), match[2]
        if kind == "blocked_by":
            return [self.rest(n) for n in self.issues[number]["blocked_by"]]
        return [
            self.rest(n) for n, i in self.issues.items() if number in i["blocked_by"]
        ]

    def gh_api(self, path: str, *flags: str) -> str:
        method = flags[flags.index("-X") + 1]
        self.writes.append(method)
        match = re.fullmatch(
            rf"repos/{REPO}/issues/(\d+)(/dependencies/blocked_by(?:/(\d+))?)?", path
        )
        number = int(match[1])
        if method == "PATCH":
            self.issues[number]["body"] = flags[-1].removeprefix("body=")
        elif method == "POST":
            self.issues[number]["blocked_by"].append(
                int(flags[-1].split("=")[1]) - 1000
            )
        elif method == "DELETE":
            self.issues[number]["blocked_by"].remove(int(match[3]) - 1000)
        return "{}"


@pytest.fixture
def github(monkeypatch):
    def install(issues):
        fake = FakeGitHub(issues)
        for name in ("api", "api_list", "gh_api"):
            monkeypatch.setattr(move_blockers, name, getattr(fake, name))
        return fake

    return install


def body(line: str) -> str:
    return f"### מה רוצים\n\nמשהו.\n\n### הקשר / קישורים\n\n{line}\nאפיון: x.md S-1.1\n"


@pytest.mark.parametrize(
    ("line", "targets", "expected"),
    [
        ("תלוי ב: #698.", [712], "תלוי ב: #712."),
        ("תלוי ב: #698.", [712, 713], "תלוי ב: #712, #713."),
        ("תלוי ב: #5, #698, #9.", [712], "תלוי ב: #5, #712, #9."),
        ("תלוי ב: #712, #698.", [712], "תלוי ב: #712."),
        ("תלוי ב: #698, #712.", [712, 713], "תלוי ב: #713, #712."),
        ("תלוי ב: #6981.", [712], "תלוי ב: #6981."),
    ],
)
def test_the_line_moves(line, targets, expected):
    assert moved_line(line, [698], targets) == expected


def test_back_merges_the_tasks_into_the_proposal():
    assert (
        moved_line("תלוי ב: #712, #5, #713.", [712, 713], [698]) == "תלוי ב: #698, #5."
    )


def test_only_the_line_changes_in_the_body():
    before = body("תלוי ב: #698.")
    assert moved_body(before, [698], [712]) == before.replace("#698", "#712")
    assert moved_body("### הקשר / קישורים\n\nבלי שורה.\n", [698], [712]) is None


def test_moves_to_one_task(github):
    fake = github(
        {698: {}, 712: {}, 20: {"blocked_by": [698], "body": body("תלוי ב: #698.")}}
    )
    assert move_blockers.run(REPO, [698], [712], dry_run=False) == ["#20: #698 -> #712"]
    assert fake.issues[20]["blocked_by"] == [712]
    assert fake.issues[20]["body"] == body("תלוי ב: #712.")


def test_moves_to_two_tasks_and_adds_before_it_deletes(github):
    fake = github(
        {
            698: {},
            712: {},
            713: {},
            20: {"blocked_by": [698], "body": body("תלוי ב: #698.")},
        }
    )
    lines = move_blockers.run(REPO, [698], [712, 713], dry_run=False)
    assert lines == ["#20: #698 -> #712, #713"]
    assert sorted(fake.issues[20]["blocked_by"]) == [712, 713]
    assert fake.writes == ["POST", "POST", "PATCH", "DELETE"]


def test_a_task_already_linked_is_not_linked_again(github):
    fake = github(
        {
            698: {},
            712: {},
            20: {"blocked_by": [698, 712], "body": body("תלוי ב: #698, #712.")},
        }
    )
    move_blockers.run(REPO, [698], [712], dry_run=False)
    assert fake.issues[20]["blocked_by"] == [712]
    assert fake.issues[20]["body"] == body("תלוי ב: #712.")
    assert "POST" not in fake.writes


def test_an_issue_without_the_line_keeps_its_body(github):
    fake = github({698: {}, 712: {}, 20: {"blocked_by": [698], "body": "בלי שורה.\n"}})
    lines = move_blockers.run(REPO, [698], [712], dry_run=False)
    assert lines == ['#20: #698 -> #712 (no "תלוי ב:" line)']
    assert fake.issues[20]["body"] == "בלי שורה.\n"
    assert fake.issues[20]["blocked_by"] == [712]


def test_a_line_without_the_proposal_is_reported(github):
    fake = github(
        {698: {}, 712: {}, 20: {"blocked_by": [698], "body": body("תלוי ב: #5.")}}
    )
    lines = move_blockers.run(REPO, [698], [712], dry_run=False)
    assert lines == ['#20: #698 -> #712 ("תלוי ב:" line does not name #698)']
    assert fake.issues[20]["body"] == body("תלוי ב: #5.")
    assert fake.issues[20]["blocked_by"] == [712]


def test_no_tasks_only_reports(github):
    fake = github({698: {}, 20: {"blocked_by": [698], "body": body("תלוי ב: #698.")}})
    assert move_blockers.run(REPO, [698], [], dry_run=False) == ["#20: released"]
    assert fake.writes == []


def test_nothing_blocked(github):
    github({698: {}, 712: {}})
    assert move_blockers.run(REPO, [698], [712], dry_run=False) == ["nothing blocked"]


def test_closed_and_other_repo_are_not_touched(github):
    fake = github(
        {
            698: {},
            712: {},
            20: {"blocked_by": [698], "state": "closed"},
            21: {"blocked_by": [698], "repo_url": OTHER},
        }
    )
    assert move_blockers.run(REPO, [698], [712], dry_run=False) == ["nothing blocked"]
    assert fake.writes == []


def test_dry_run_writes_nothing(github):
    fake = github(
        {698: {}, 712: {}, 20: {"blocked_by": [698], "body": body("תלוי ב: #698.")}}
    )
    assert move_blockers.run(REPO, [698], [712], dry_run=True) == ["#20: #698 -> #712"]
    assert fake.writes == []


def test_back_returns_the_blocker_and_keeps_links_between_tasks(github):
    fake = github(
        {
            698: {},
            712: {},
            713: {"blocked_by": [712]},
            20: {"blocked_by": [712, 713], "body": body("תלוי ב: #712, #713.")},
        }
    )
    lines = move_blockers.run(REPO, [712, 713], [698], dry_run=False)
    assert lines == ["#20: #712, #713 -> #698"]
    assert fake.issues[20]["blocked_by"] == [698]
    assert fake.issues[20]["body"] == body("תלוי ב: #698.")
    assert fake.issues[713]["blocked_by"] == [712]


def test_main_back_swaps_sources_and_targets(github, capsys):
    github({698: {}, 712: {}, 20: {"blocked_by": [712], "body": body("תלוי ב: #712.")}})
    assert main(["--back", "698", "#712", "--repo", REPO]) == 0
    assert capsys.readouterr().out == "#20: #712 -> #698\n"


@pytest.mark.parametrize(
    "argv", [["abc", "1"], ["0"], ["-3"], ["--back", "698"], ["698", "698"]]
)
def test_invalid_input_exits_2(argv):
    with pytest.raises(SystemExit) as stop:
        main([*argv, "--repo", REPO])
    assert stop.value.code == 2


def test_the_script_runs_and_rejects_bad_input():
    script = Path(__file__).with_name("move_blockers.py")
    done = subprocess.run(
        [sys.executable, str(script), "x", "--repo", REPO],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2
    assert "invalid issue_number value" in done.stderr
