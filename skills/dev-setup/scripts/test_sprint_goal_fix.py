"""sprint_goal_fix.py: completes a marked sprint-goal line (S-6.4)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import sprint_goal_fix as fix
from sprint_goal_guard import LABEL, GitHubError

SCRIPT = Path(__file__).resolve().parent / "sprint_goal_fix.py"
GOALS = "1. לוח מהיר.\n2. פחות טעינה."
SPRINT = {"number": 12, "title": "ייצוב", "state": "open", "description": GOALS}
VALID = "מטרה בספרינט: ייצוב · 2. פחות טעינה."
PLAN = "### Plan\n\n- **אפיון:** x.md S-1.1\n\n"


def body(*lines, tail="### שאלות פתוחות\n\n_אין שאלות פתוחות._\n"):
    context = "\n".join(("אפיון: x.md S-1.1", *lines))
    return f"### מה רוצים\n\nמשהו.\n\n### הקשר / קישורים\n\n{context}\n\n{PLAN}{tail}"


def issue(number=7, text=None, milestone=SPRINT, labels=(LABEL,), state="open"):
    return {
        "number": number,
        "state": state,
        "body": body(VALID) if text is None else text,
        "milestone": milestone,
        "labels": [{"name": n} for n in labels],
    }


class FakeGitHub:
    """The issues of one repo, behind the script's call()."""

    def __init__(self, *issues):
        self.issues = {i["number"]: i for i in issues}
        self.writes = []
        self.failing = set()
        self.concurrent = {}  # number -> body a person writes after the first read
        self.reads = {}
        self.labels_removed = []

    def __call__(self, method, path, data=None):
        number = int(path.split("/issues/")[1].split("/")[0])
        if "/labels/" in path:
            self.labels_removed.append(number)
            return None
        if number in self.failing:
            raise GitHubError(f"HTTP 502 on #{number}")
        issue = self.issues[number]
        if method == "GET":
            self.reads[number] = self.reads.get(number, 0) + 1
            if self.reads[number] == 2 and number in self.concurrent:
                issue["body"] = self.concurrent[number]
            return json.loads(json.dumps(issue))
        self.writes.append((method, number))
        issue["body"] = data["body"]
        return None


@pytest.fixture
def github(monkeypatch):
    def make(*issues):
        fake = FakeGitHub(*issues)
        monkeypatch.setattr(fix, "call", fake)
        monkeypatch.setattr(fix.sprint_goal_guard, "call", fake)
        return fake

    return make


def test_an_old_name_is_rewritten_from_the_milestone(github):
    fake = github(issue(text=body("מטרה בספרינט: ישן · 2. נוסח ישן.")))
    answer = fix.complete("o/r", 7)
    assert answer["action"] == "rewritten"
    assert answer["reason"] == "old_name"
    assert answer["line"] == VALID
    assert VALID in fake.issues[7]["body"]
    assert fake.writes == [("PATCH", 7)]


def test_an_old_wording_is_rewritten(github):
    fake = github(issue(text=body("מטרה בספרינט: ייצוב · 2. נוסח ישן.")))
    answer = fix.complete("o/r", 7)
    assert (answer["reason"], answer["action"]) == ("old_wording", "rewritten")
    assert VALID in fake.issues[7]["body"]


def test_an_old_name_with_a_number_that_does_not_exist_is_a_choice(github):
    fake = github(issue(text=body("מטרה בספרינט: ישן · 9. משהו.")))
    answer = fix.complete("o/r", 7)
    assert answer["action"] == "choose"
    assert answer["goals"] == {1: "לוח מהיר.", 2: "פחות טעינה."}
    assert fake.writes == []


@pytest.mark.parametrize(
    ("lines", "reason"),
    [
        ((), "missing"),
        (("מטרה בספרינט: ייצוב · 9. משהו.",), "no_such_goal"),
        (("מטרה בספרינט: ייצוב · בלי מספר",), "no_goal"),
        ((VALID, "מטרה בספרינט: ייצוב · 1. לוח מהיר."), "several_lines"),
    ],
)
def test_no_fitting_goal_is_a_choice_and_nothing_is_written(github, lines, reason):
    fake = github(issue(text=body(*lines)))
    answer = fix.complete("o/r", 7)
    assert (answer["reason"], answer["action"]) == (reason, "choose")
    assert answer["current_sprint_only"] is None
    assert fake.writes == []


@pytest.mark.parametrize("label", ["bug", "process"])
def test_a_bug_and_a_process_task_never_get_another_sprint(github, label):
    github(issue(text=body(), labels=(LABEL, label)))
    assert fix.complete("o/r", 7)["current_sprint_only"] == label


def test_a_sprint_without_goals_is_handed_back(github):
    bare = {**SPRINT, "description": ""}
    fake = github(issue(milestone=bare))
    answer = fix.complete("o/r", 7)
    assert answer["action"] == "sprint_goals"
    assert answer["milestone"]["title"] == "ייצוב"
    assert fake.writes == []


def test_a_valid_and_a_superfluous_line_are_left_to_the_guard(github):
    fake = github(issue(7), issue(8, milestone=None))
    assert fix.complete("o/r", 7)["action"] == "valid"
    assert fix.complete("o/r", 8)["action"] == "superfluous"
    assert fake.writes == []


def test_an_issue_that_changed_meanwhile_is_not_written(github):
    old = body("מטרה בספרינט: ישן · 2. נוסח ישן.")
    fake = github(issue(text=old))
    fake.concurrent[7] = body(VALID)
    answer = fix.complete("o/r", 7)
    assert answer["action"] == "changed"
    assert answer["reason"] is None
    assert fake.writes == []


def test_a_body_without_a_context_section_is_not_written(github):
    fake = github(issue(text="### מה רוצים\n\nמשהו.\n"))
    answer = fix.complete("o/r", 7)
    assert answer["reason"] == "missing"
    assert answer["action"] == "choose"
    fake.issues[7]["body"] = "### מה רוצים\n\nמשהו.\n"
    assert fix.write_goal("o/r", 7, 2)["action"] == "no_context"
    assert fake.writes == []


def test_goal_writes_the_chosen_goal_as_the_one_line(github):
    two = body(VALID, "מטרה בספרינט: ייצוב · 1. לוח מהיר.")
    fake = github(issue(text=two))
    answer = fix.write_goal("o/r", 7, 1)
    assert answer["action"] == "written"
    written = fake.issues[7]["body"]
    assert written.count("מטרה בספרינט") == 1
    assert "מטרה בספרינט: ייצוב · 1. לוח מהיר." in written


def test_a_written_valid_line_takes_the_label_off_without_the_workflow(github):
    fake = github(issue(text=body("מטרה בספרינט: ייצוב · 9. ישנה.")))
    fix.write_goal("o/r", 7, 2)
    assert fake.labels_removed == [7]


def test_goal_changes_only_the_goal_line(github):
    text = body(tail="### שאלות פתוחות\n\n- [ ] שאלה של אדם\n")
    fake = github(issue(text=text))
    fix.write_goal("o/r", 7, 2)
    after = fake.issues[7]["body"]
    assert after.replace(f"{VALID}\n", "") == text


@pytest.mark.parametrize(
    "case",
    ["no goal", "closed", "no sprint", "triage"],
)
def test_goal_that_cannot_be_written_raises_and_writes_nothing(github, case):
    options = {
        "no goal": issue(),
        "closed": issue(state="closed"),
        "no sprint": issue(milestone=None),
        "triage": issue(milestone={**SPRINT, "title": "Triage"}),
    }
    fake = github(options[case])
    with pytest.raises(ValueError):
        fix.write_goal("o/r", 7, 9 if case == "no goal" else 2)
    assert fake.writes == []


def test_one_failing_issue_does_not_stop_the_rest(github, capsys):
    fake = github(
        issue(7, text=body("מטרה בספרינט: ישן · 2. נוסח ישן.")),
        issue(8, text=body("מטרה בספרינט: ישן · 2. נוסח ישן.")),
    )
    fake.failing.add(7)
    assert fix.main(["7", "8", "--repo", "o/r"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [row["number"] for row in out] == [8]
    assert VALID in fake.issues[8]["body"]


def test_goal_needs_exactly_one_issue(capsys):
    with pytest.raises(SystemExit) as error:
        fix.main(["7", "8", "--goal", "1", "--repo", "o/r"])
    assert error.value.code == 2


def test_the_command_exits_2_on_a_wrong_goal(github, capsys):
    github(issue())
    assert fix.main(["7", "--goal", "9", "--repo", "o/r"]) == 2


def test_the_script_runs_and_rejects_a_bad_number():
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "abc", "--repo", "o/r"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2
