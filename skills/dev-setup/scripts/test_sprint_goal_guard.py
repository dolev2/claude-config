"""sprint_goal_guard.py: the guards of S-6.2 and S-6.3, their action and workflow."""

import subprocess
import sys
from pathlib import Path

import pytest
import sprint_goal_guard as guard_module
from sprint_goal_guard import LABEL, GitHubError, guard, main
from sprint_upkeep import guard_goals

SCRIPTS = Path(__file__).resolve().parent
SCRIPT = SCRIPTS / "sprint_goal_guard.py"
ACTION = SCRIPTS.parent / "actions" / "sprint-goal-guard" / "action.yml"
WORKFLOW = SCRIPTS.parents[2] / ".github" / "workflows" / "sprint-goal-guard.yml"
TEMPLATE = (
    SCRIPTS.parent / "templates" / ".github" / "workflows" / "sprint-goal-guard.yml"
)
REPO = "o/r"
LISTING = "repos/o/r/issues?milestone=12&state=open&per_page=100&page=1"
GOALS = "1. לוח מהיר.\n2. פחות טעינה."
SPRINT = {"number": 12, "title": "ייצוב", "state": "open", "description": GOALS}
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
        self.author = "Bot"  # the account type the guard's comments are written from
        self.signature = ""  # what the environment appends to every comment
        self.listed = []  # the paths of the milestone listings read

    def list_milestone(self, path):
        """GET issues?milestone=N&state=open: its open issues, PRs too."""
        self.listed.append(path)
        if "milestone" in self.failing:
            raise GitHubError("HTTP 502 on the listing")
        milestone = int(path.split("milestone=")[1].split("&")[0])
        page = int(path.rsplit("page=", 1)[1])
        found = [
            {**i, "labels": [{"name": n} for n in i["labels"]]}
            for i in self.issues.values()
            if i["state"] == "open"
            and (i["milestone"] or {}).get("number") == milestone
        ]
        return found[(page - 1) * 100 : page * 100]

    def as_read(self, issue):
        """An issue in the shape GitHub returns it, with its labels as objects."""
        return {**issue, "labels": [{"name": n} for n in issue["labels"]]}

    def __call__(self, method, path, data=None):
        if "/issues?milestone=" in path:
            return self.list_milestone(path)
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
            written = data["body"] + self.signature
            self.comments[number].append(
                {"body": written, "user": {"type": self.author}}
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
    assert f"<!-- sprint-goal-guard: {reason} " in comment["body"]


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
    types = "opened, milestoned, demilestoned, edited, reopened, labeled, unlabeled"
    assert f"types: [{types}]" in text
    assert "actions/sprint-goal-guard@main" in text
    assert "issues: write" in text


def test_only_the_bug_and_process_labels_run_the_guard():
    """S-6.2: a label of another kind (status, area, needs:sprint-goal) runs nothing."""
    for path in (WORKFLOW, TEMPLATE):
        text = path.read_text(encoding="utf-8")
        job = text[text.index("guard-issue:") : text.index("guard-sprint:")]
        condition = job[job.index("if: >-") : job.index("runs-on")]
        assert (
            'contains(fromJSON(\'["bug","process"]\'), github.event.label.name)'
            in condition
        )
        gate = '!contains(fromJSON(\'["labeled","unlabeled"]\'), github.event.action)'
        assert gate in condition


def test_a_skipped_label_event_never_cancels_a_real_run():
    """Its own group: a body edit right before a status label is not cancelled."""
    for path in (WORKFLOW, TEMPLATE):
        text = path.read_text(encoding="utf-8")
        job = text[text.index("guard-issue:") : text.index("guard-sprint:")]
        group = job[job.index("group:") : job.index("cancel-in-progress")]
        assert '!contains(fromJSON(\'["bug","process"]\')' in group
        assert (
            'contains(fromJSON(\'["labeled","unlabeled"]\'), github.event.action)'
            in group
        )
        assert "'-ignored'" in group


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


SIGNATURE = "\n\n---\n_Generated by [Claude Code](https://claude.ai/code/session_x)_"


def explanation(reason="missing", of=None, *, fingerprinted=True):
    """A whole comment as the guard writes it, for the issue of (body() by default)."""
    text = guard_module.comment_text(reason, of or FakeGitHub([]).as_read(issue()))
    printed = f" {guard_module.fingerprint(text)}" if fingerprinted else ""
    return f"{text}\n\n<!-- sprint-goal-guard: {reason}{printed} -->"


def comment(text, author="User"):
    return {"body": text, "user": {"type": author}}


@pytest.mark.parametrize("signature", ["", SIGNATURE], ids=["computer", "cloud"])
def test_a_second_run_from_a_person_s_account_comments_once(github, signature):
    fake = github(issue(text=body()))
    fake.author, fake.signature = "User", signature
    guard(REPO, 7)
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1


@pytest.mark.parametrize(("first", "second"), [("Bot", "User"), ("User", "Bot")])
def test_runs_from_actions_and_a_computer_comment_once(github, first, second):
    fake = github(issue(text=body()))
    fake.author = first
    guard(REPO, 7)
    fake.author = second
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1


def test_the_sprint_upkeep_run_twice_comments_once(github):
    fake = github(issue(text=body()))
    fake.author, fake.signature = "User", SIGNATURE
    for _ in range(2):
        list(guard_goals(REPO, fake.list_milestone(LISTING), 12))
    assert len(fake.comments[7]) == 1


def test_another_reason_after_a_person_s_signed_comment_comments_again(github):
    fake = github(issue(text=body()))
    fake.author, fake.signature = "User", SIGNATURE
    guard(REPO, 7)
    fake.issues[7]["body"] = body("מטרה בספרינט: Sprint 3 · 2. פחות טעינה.")
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


@pytest.mark.parametrize(
    "quoted",
    [
        lambda c: "\n".join(f"> {line}" for line in c.split("\n")),
        lambda c: c[c.index("\n\n") + 2 :],
        lambda c: f"ראו:\n\n{c}",
        lambda c: f"{c}\n\nלמה זה חזר?",
    ],
    ids=["quote", "part", "words-before", "words-after"],
)
def test_a_person_quoting_an_explanation_does_not_silence_the_guard(github, quoted):
    fake = github(issue(text=body(), labels=[LABEL]))
    fake.comments[7].append(comment(quoted(explanation())))
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


def test_a_quote_of_an_old_explanation_does_not_hide_the_reason_back(github):
    fake = github(issue(text=body()))
    guard(REPO, 7)
    first = fake.comments[7][0]["body"]
    fake.issues[7]["body"] = body("מטרה בספרינט: Sprint 3 · 2. פחות טעינה.")
    guard(REPO, 7)
    fake.comments[7].append(comment(f"> {first}"))
    fake.issues[7]["body"] = body()
    guard(REPO, 7)
    assert len(fake.comments[7]) == 4


def test_a_whole_explanation_pasted_as_it_is_counts_as_the_guard_s(github):
    fake = github(issue(text=body(), labels=[LABEL]))
    fake.comments[7].append(comment(explanation()))
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1


def test_words_before_an_old_explanation_do_not_make_it_the_guard_s(github):
    fake = github(issue(text=body()))
    guard(REPO, 7)
    old = explanation("old_name", fingerprinted=False)
    fake.comments[7].append(comment(f"ראו:\n\n{old}"))
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


def test_a_changed_instruction_after_a_person_s_signed_comment_comments_again(github):
    fake = github(issue(text=body()))
    fake.author, fake.signature = "User", SIGNATURE
    rename(fake, "ייצוב 2")
    guard(REPO, 7)
    rename(fake, "ייצוב 3")
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


def test_an_old_explanation_with_another_text_is_commented_once_more(github):
    fake = github(issue(text=body(), labels=[LABEL]))
    old = f"{guard_module.OPENING}אין שורה.**\n\n<!-- sprint-goal-guard: missing -->"
    fake.comments[7].append(comment(old, "Bot"))
    guard(REPO, 7)
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


def test_a_person_quoting_the_marker_does_not_silence_the_guard(github):
    fake = github(issue(text=body(), labels=[LABEL]))
    quote = "<!-- sprint-goal-guard: missing -->"
    fake.comments[7].append({"body": quote, "user": {"type": "User"}})
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


def test_the_newest_guard_comment_is_found_past_the_first_page(github):
    fake = github(issue(text=body(), labels=[LABEL]))
    bot = {"user": {"type": "Bot"}}
    fake.comments[7] = [{"body": "x", **bot}] * 100 + [comment(explanation(), "Bot")]
    guard(REPO, 7)
    assert len(fake.comments[7]) == 101


def test_the_workflow_skips_a_title_only_edit():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "github.event.action != 'edited' || github.event.changes.body" in text


def rename(fake, title):
    """The sprint renamed, as every issue of it now reads its milestone."""
    for i in fake.issues.values():
        if i["milestone"]:
            i["milestone"] = {**i["milestone"], "title": title}


def test_a_renamed_sprint_marks_all_its_open_issues(github):
    fake = github(issue(7), issue(8), issue(9, state="closed"))
    rename(fake, "ייצוב 2")
    assert main(["--milestone", "12", "--repo", REPO]) == 0
    assert fake.issues[7]["labels"] == fake.issues[8]["labels"] == [LABEL]
    assert "שם ישן" in fake.comments[8][0]["body"]
    assert fake.comments[9] == []


def test_a_reworded_goal_marks_only_its_issues(github):
    other = "מטרה בספרינט: ייצוב · 1. לוח מהיר."
    fake = github(issue(7), issue(8, text=body(other)))
    for i in fake.issues.values():
        i["milestone"] = {**SPRINT, "description": "1. לוח מהיר.\n2. פחות טעינה בכלל."}
    main(["--milestone", "12", "--repo", REPO])
    assert fake.issues[7]["labels"] == [LABEL]
    assert "נוסח ישן" in fake.comments[7][0]["body"]
    assert fake.issues[8]["labels"] == []


def test_a_closed_sprint_deletes_the_lines_of_its_open_issues(github):
    fake = github(issue(7), issue(8))
    for i in fake.issues.values():
        i["milestone"] = {**SPRINT, "state": "closed"}
    main(["--milestone", "12", "--repo", REPO])
    assert fake.issues[7]["body"] == fake.issues[8]["body"] == body()
    assert fake.comments[7] == fake.comments[8] == []


def test_a_sprint_without_open_issues_changes_nothing(github, capsys):
    fake = github(issue(7, milestone=None))
    assert main(["--milestone", "12", "--repo", REPO]) == 0
    assert fake.writes == []
    assert "no open issues" in capsys.readouterr().out


def test_a_pull_request_in_the_sprint_is_skipped(github):
    fake = github({**issue(7, text=body()), "pull_request": {}})
    main(["--milestone", "12", "--repo", REPO])
    assert fake.writes == []


def test_the_sprint_listing_reads_every_page(github):
    fake = github(*[issue(n) for n in range(1, 102)])
    rename(fake, "ייצוב 2")
    main(["--milestone", "12", "--repo", REPO])
    assert len(fake.listed) == 2
    assert fake.issues[101]["labels"] == [LABEL]


def test_one_failing_issue_of_a_sprint_does_not_stop_the_others(github):
    fake = github(issue(7), issue(8))
    rename(fake, "ייצוב 2")
    fake.failing.add(7)
    assert main(["--milestone", "12", "--repo", REPO]) == 1
    assert fake.issues[8]["labels"] == [LABEL]


def test_a_failed_sprint_listing_exits_1(github, capsys):
    fake = github(issue(7))
    fake.failing.add("milestone")
    assert main(["--milestone", "12", "--repo", REPO]) == 1
    assert "milestone 12" in capsys.readouterr().err
    assert fake.writes == []


@pytest.mark.parametrize("args", [[], ["7", "--milestone", "12"], ["--milestone", "x"]])
def test_the_script_wants_numbers_or_a_milestone(args):
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", REPO, *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 2


def test_a_sprint_renamed_again_comments_again(github):
    fake = github(issue(7))
    rename(fake, "ייצוב 2")
    guard(REPO, 7)
    rename(fake, "ייצוב 3")
    guard(REPO, 7)
    first, second = fake.comments[7]
    assert "ייצוב 2" in first["body"]
    assert "ייצוב 3" in second["body"]


def test_the_same_reason_and_instruction_stays_quiet(github):
    fake = github(issue(7))
    rename(fake, "ייצוב 2")
    guard(REPO, 7)
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1


def test_an_old_marker_without_a_fingerprint_stays_quiet(github):
    fake = github(issue(7, labels=[LABEL]))
    rename(fake, "ייצוב 2")
    old = explanation("old_name", fake.as_read(fake.issues[7]), fingerprinted=False)
    fake.comments[7].append(comment(old, "Bot"))
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1


def test_the_workflow_listens_to_every_change_of_a_sprint():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "types: [edited, closed, opened]" in text
    assert "github.event.changes.title || github.event.changes.description" in text
    assert "milestone: ${{ github.event.milestone.number || inputs.milestone }}" in text


def test_the_action_passes_the_milestone_on():
    text = ACTION.read_text(encoding="utf-8")
    assert "MILESTONE: ${{ inputs.milestone }}" in text
    assert '--milestone "$MILESTONE"' in text


def test_the_template_is_the_workflow_without_contents_read():
    """S-6.6: every repo gets the guard; the template drops only contents: read."""
    template = TEMPLATE.read_text(encoding="utf-8")
    here = WORKFLOW.read_text(encoding="utf-8")
    assert "contents: read" not in template.replace("`contents: read`", "")
    assert "  issues: write" in template
    assert (
        "dolev2/claude-config/skills/dev-setup/actions/sprint-goal-guard@main"
        in template
    )
    assert "contents: read\n  issues: write" in here

    def without_permissions(text):
        head, rest = text.split("permissions:\n", 1)
        return head + rest.split("jobs:\n", 1)[1]

    assert without_permissions(template) == without_permissions(here)


NO_GOAL = body("מטרה בספרינט: ייצוב · לא מתאימה")


@pytest.mark.parametrize("kind", ["bug", "process"])
def test_a_bug_or_process_task_is_not_offered_another_sprint(github, kind):
    fake = github(issue(text=NO_GOAL, labels=[kind]))
    guard(REPO, 7)
    [comment] = fake.comments[7]
    assert "מטרה חדשה בסוף הרשימה" in comment["body"]
    assert "ספרינט אחר" not in comment["body"]


def test_an_ordinary_task_is_still_offered_another_sprint(github):
    fake = github(issue(text=NO_GOAL, labels=["task"]))
    guard(REPO, 7)
    assert "או ספרינט אחר." in fake.comments[7][0]["body"]


def test_the_instruction_of_an_ordinary_task_keeps_its_fingerprint(github):
    fake = github(issue(text=NO_GOAL, labels=["task"]))
    task = {**fake.issues[7], "labels": [{"name": "task"}]}
    old = (
        "השורה לא מצביעה על מטרה ממוספרת. לבחור מטרה של הספרינט, "
        "ואם אף אחת לא מתאימה: מטרה חדשה בסוף הרשימה, או ספרינט אחר."
    )
    text = guard_module.comment_text("no_goal", task)
    assert old in text
    assert text.count("ספרינט אחר") == 1
    guard(REPO, 7)
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1


def test_a_bug_marked_with_the_old_instruction_is_commented_once_more(github):
    fake = github(issue(text=NO_GOAL, labels=[LABEL, "bug"]))
    before = fake.as_read({**fake.issues[7], "labels": []})
    fake.comments[7].append(comment(explanation("no_goal", before), "Bot"))
    guard(REPO, 7)
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2


@pytest.mark.parametrize("kind", ["bug", "process"])
def test_a_marked_task_that_becomes_a_bug_or_process_is_commented_once_more(
    github, kind
):
    """S-6.2: the kind changed, so the instruction changed, and so does the comment."""
    fake = github(issue(text=NO_GOAL, labels=["task"]))
    guard(REPO, 7)
    assert "או ספרינט אחר." in fake.comments[7][0]["body"]
    fake.issues[7]["labels"] = [LABEL, kind]
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2
    assert "ספרינט אחר" not in fake.comments[7][1]["body"]


def test_a_bug_that_loses_its_label_is_offered_another_sprint_again(github):
    fake = github(issue(text=NO_GOAL, labels=["bug"]))
    guard(REPO, 7)
    fake.issues[7]["labels"] = [LABEL, "task"]
    guard(REPO, 7)
    assert len(fake.comments[7]) == 2
    assert "או ספרינט אחר." in fake.comments[7][1]["body"]


def test_a_marked_issue_with_another_reason_gets_no_comment_when_it_becomes_a_bug(
    github,
):
    fake = github(issue(text=body(), labels=["task"]))
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1
    fake.issues[7]["labels"] = [LABEL, "bug"]
    guard(REPO, 7)
    assert len(fake.comments[7]) == 1


def test_a_valid_issue_that_becomes_a_bug_is_not_written_to(github):
    fake = github(issue(labels=["task"]))
    guard(REPO, 7)
    fake.issues[7]["labels"] = ["bug"]
    guard(REPO, 7)
    assert fake.writes == []
