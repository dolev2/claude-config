"""sprint_goal_guard.py: the guard of S-6.2, its shared action and the workflow."""

import subprocess
import sys
from pathlib import Path

import pytest
import sprint_goal_guard as guard_module
from sprint_goal_guard import LABEL, GitHubError, guard, main

SCRIPTS = Path(__file__).resolve().parent
SCRIPT = SCRIPTS / "sprint_goal_guard.py"
ACTION = SCRIPTS.parent / "actions" / "sprint-goal-guard" / "action.yml"
WORKFLOW = SCRIPTS.parents[2] / ".github" / "workflows" / "sprint-goal-guard.yml"
REPO = "o/r"
GOALS = "1. לוח מהיר.\n2. פחות טעינה."
SPRINT = {"title": "ייצוב", "state": "open", "description": GOALS}
VALID = "מטרה בספרינט: ייצוב · 2. פחות טעינה."


def body(*lines):
    context = "\n".join(("אפיון: x.md S-1.1", *lines))
    return f"### מה רוצים\n\nמשהו.\n\n### הקשר / קישורים\n\n{context}\n"


class FakeGitHub:
    """The issues, labels and comments of one repo, behind the guard's call()."""

    def __init__(self, issues):
        self.issues = {i["number"]: i for i in issues}
        self.comments = {n: [] for n in self.issues}
        self.writes = []
        self.failing = set()
        self.reads = {}  # number -> changes applied on the second read of the issue
        self.missing_label = False

    def __call__(self, method, path, data=None):
        number = int(path.split("/issues/")[1].split("/")[0].split("?")[0])
        if number in self.failing:
            raise GitHubError(f"HTTP 502 on #{number}")
        issue = self.issues[number]
        if method == "GET" and "/comments" in path:
            page = int(path.rsplit("page=", 1)[1])
            return self.comments[number][(page - 1) * 100 : page * 100]
        if method == "GET":
            if number in self.reads and self.reads[number][0] == 1:
                issue.update(self.reads.pop(number)[1])
            elif number in self.reads:
                self.reads[number][0] += 1
            return {**issue, "labels": [{"name": n} for n in issue["labels"]]}
        self.writes.append((method, path))
        if method == "PATCH":
            issue["body"] = data["body"]
        elif method == "POST" and path.endswith("/labels"):
            issue["labels"] = sorted({*issue["labels"], *data["labels"]})
        elif method == "POST" and path.endswith("/comments"):
            self.comments[number].append(
                {"body": data["body"], "user": {"type": "Bot"}}
            )
        elif method == "DELETE":
            if self.missing_label:
                raise GitHubError("gh: Label does not exist (HTTP 404)")
            assert path.endswith("/labels/needs%3Asprint-goal")
            issue["labels"].remove(LABEL)
        return None


def issue(number=7, text=None, milestone=SPRINT, labels=(), state="open"):
    return {
        "number": number,
        "state": state,
        "body": body(VALID) if text is None else text,
        "milestone": milestone,
        "labels": list(labels),
    }


@pytest.fixture
def github(monkeypatch):
    def make(*issues):
        fake = FakeGitHub(issues)
        monkeypatch.setattr(guard_module, "call", fake)
        return fake

    return make


def test_a_valid_line_takes_the_label_off(github):
    fake = github(issue(labels=[LABEL, "task"]))
    assert "removed" in guard(REPO, 7)
    assert fake.issues[7]["labels"] == ["task"]
    assert fake.comments[7] == []


def test_a_valid_line_without_the_label_changes_nothing(github):
    fake = github(issue())
    guard(REPO, 7)
    assert fake.writes == []


@pytest.mark.parametrize(
    "milestone",
    [None, {"title": "Triage", "state": "open"}, {**SPRINT, "state": "closed"}],
    ids=["no-milestone", "triage", "closed-sprint"],
)
def test_a_superfluous_line_is_deleted_quietly(github, milestone):
    fake = github(issue(milestone=milestone, labels=[LABEL]))
    guard(REPO, 7)
    assert fake.issues[7]["body"] == body()
    assert fake.issues[7]["labels"] == []
    assert fake.comments[7] == []


@pytest.mark.parametrize(
    ("text", "milestone", "reason"),
    [
        (body(), SPRINT, "missing"),
        (body("מטרה בספרינט: Sprint 3 · 2. פחות טעינה."), SPRINT, "old_name"),
        (body("מטרה בספרינט: ייצוב · 9. אין כזו."), SPRINT, "no_such_goal"),
        (body("מטרה בספרינט: ייצוב · 2. פחות."), SPRINT, "old_wording"),
        (body("מטרה בספרינט: ייצוב · לא מתאימה"), SPRINT, "no_goal"),
        (body(VALID, VALID), SPRINT, "several_lines"),
        (body(VALID), {**SPRINT, "description": "בלי רשימה"}, "sprint_without_goals"),
    ],
)
def test_any_other_reason_labels_and_comments(github, text, milestone, reason):
    fake = github(issue(text=text, milestone=milestone))
    guard(REPO, 7)
    assert fake.issues[7]["labels"] == [LABEL]
    [comment] = fake.comments[7]
    assert guard_module.REASONS[reason] in comment["body"]
    assert f"<!-- sprint-goal-guard: {reason} -->" in comment["body"]


def test_an_old_wording_comment_gives_the_line_to_copy(github):
    fake = github(issue(text=body("מטרה בספרינט: ייצוב · 2. פחות.")))
    guard(REPO, 7)
    assert f"`{VALID}`" in fake.comments[7][0]["body"]


def test_the_same_reason_twice_comments_once(github):
    fake = github(issue(text=body()))
    guard(REPO, 7)
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1
    assert fake.issues[7]["labels"] == [LABEL]


def test_another_reason_comments_again(github):
    fake = github(issue(text=body()))
    guard(REPO, 7)
    fake.issues[7]["body"] = body("מטרה בספרינט: Sprint 3 · 2. פחות טעינה.")
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


def test_a_closed_issue_is_left_alone(github):
    fake = github(issue(text=body(), state="closed"))
    guard(REPO, 7)
    assert fake.writes == []


def test_one_failing_issue_does_not_stop_the_others(github, capsys):
    fake = github(issue(7, text=body()), issue(8, text=body()))
    fake.failing.add(7)
    assert main(["7", "8", "--repo", REPO]) == 1
    assert fake.issues[8]["labels"] == [LABEL]
    assert "#7" in capsys.readouterr().err


def test_main_exits_0_when_all_pass(github):
    github(issue())
    assert main(["#7", "--repo", REPO]) == 0


@pytest.mark.parametrize("arg", ["x", "0", "-3"])
def test_the_script_rejects_a_bad_number(arg):
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", REPO, "--", arg],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 2


def test_the_action_runs_the_script_from_its_home():
    text = ACTION.read_text(encoding="utf-8")
    script = "${{ github.action_path }}/../../scripts/sprint_goal_guard.py"
    assert script in text
    assert (ACTION.parent / "../../scripts/sprint_goal_guard.py").resolve() == SCRIPT


def test_the_workflow_listens_to_every_change_of_the_spec():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "types: [opened, milestoned, demilestoned, edited, reopened]" in text
    assert "actions/sprint-goal-guard@main" in text
    assert "issues: write" in text


def test_a_superfluous_line_put_back_in_a_sprint_meanwhile_stays(github):
    fake = github(issue(milestone=None))
    fake.reads[7] = [0, {"milestone": SPRINT}]
    assert "meanwhile" in guard(REPO, 7)
    assert fake.writes == []


def test_a_label_taken_off_by_hand_meanwhile_is_not_a_failure(github):
    fake = github(issue(labels=[LABEL]))
    fake.missing_label = True
    assert "removed" in guard(REPO, 7)


def test_a_pull_request_is_left_alone(github):
    fake = github({**issue(text=body()), "pull_request": {}})
    guard(REPO, 7)
    assert fake.writes == []


def test_fixed_then_broken_again_comments_again(github):
    fake = github(issue(text=body()))
    guard(REPO, 7)
    fake.issues[7]["body"] = body(VALID)
    guard(REPO, 7)
    fake.issues[7]["body"] = body()
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2
    assert fake.issues[7]["labels"] == [LABEL]


def test_a_marked_issue_is_not_labelled_twice(github):
    fake = github(issue(text=body()))
    guard(REPO, 7)
    guard(REPO, 7)
    assert [w for w in fake.writes if w[1].endswith("/labels")] == [
        ("POST", "repos/o/r/issues/7/labels")
    ]


def test_a_person_quoting_the_marker_does_not_silence_the_guard(github):
    fake = github(issue(text=body(), labels=[LABEL]))
    quote = "<!-- sprint-goal-guard: missing -->"
    fake.comments[7].append({"body": quote, "user": {"type": "User"}})
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


def test_the_newest_guard_comment_is_found_past_the_first_page(github):
    fake = github(issue(text=body(), labels=[LABEL]))
    bot = {"user": {"type": "Bot"}}
    fake.comments[7] = [{"body": "x", **bot}] * 100 + [
        {"body": "<!-- sprint-goal-guard: missing -->", **bot}
    ]
    guard(REPO, 7)
    assert len(fake.comments[7]) == 101


def test_the_workflow_skips_a_title_only_edit():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "github.event.action != 'edited' || github.event.changes.body" in text
