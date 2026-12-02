"""issue_body.py: the "אפיון:" line (#226, #238), the one line (S-1.84), and the sprint
goal (S-1.85)."""

import pytest
from issue_body import (
    dependency_line,
    milestone_goals,
    one_line,
    spec_line,
    sprint_goal,
)


@pytest.mark.parametrize(
    "context, expected",
    [
        ("אפיון: docs/specs/pipeline.md S-3.2", ("docs/specs/pipeline.md", ["S-3.2"])),
        (
            "תלוי ב: #4\nאפיון: `docs/specs/a.md` S-1.1, S-1.2, S-1.1",
            ("docs/specs/a.md", ["S-1.1", "S-1.2"]),
        ),
        ("Spec: docs/specs/a.md S-2.1", ("docs/specs/a.md", ["S-2.1"])),
        ("- אפיון: docs/specs/a.md S-2.1", ("docs/specs/a.md", ["S-2.1"])),
        ("- **אפיון:** docs/specs/a.md S-2.1", ("docs/specs/a.md", ["S-2.1"])),
        (
            "אפיון: [docs/specs/a.md](docs/specs/a.md) S-1.1",
            ("docs/specs/a.md", ["S-1.1"]),
        ),
        (
            "אפיון: https://github.com/o/r/blob/main/docs/specs/a.md S-1.1",
            ("docs/specs/a.md", ["S-1.1"]),
        ),
        ("אפיון: S-2.1", ("", ["S-2.1"])),
        ("אפיון: docs/specs/a.md", ("docs/specs/a.md", [])),
        ("תלוי ב: #4\nשום דבר על אפיון כאן", None),
        ('- **איפה באפיון:** פרק 1, בקבוצה "השלבים", ליד S-1.15', None),
        ("", None),
    ],
)
def test_spec_line(context, expected):
    assert spec_line(context) == expected


def test_spec_line_leaves_the_dependency_line_alone():
    context = "תלוי ב: #4, #7\nאפיון: docs/specs/a.md S-1.1"
    assert dependency_line(context) == [4, 7]


@pytest.mark.parametrize(
    "body, expected",
    [
        (
            "### בשורה אחת\n\nאפשר לראות מה בוצע.\n\n### מה רוצים\nx",
            "אפשר לראות מה בוצע.",
        ),
        ("## בשורה אחת\n**שורה מודגשת**\nשורה שנייה\n", "שורה מודגשת"),
        ("### In one line\n- A line.\n", "A line."),
        ("### בשורה אחת\n**אפשר** לראות `x` עכשיו\n", "אפשר לראות x עכשיו"),
        ("### בשורה אחת\n\n_No response_\n\n### מה רוצים\nx", ""),
        ("### בשורה אחת\n\n### מה רוצים\nx", ""),
        ("### מה רוצים\nx", ""),
        ("", ""),
        (None, ""),
    ],
    ids=[
        "text",
        "first-line-only",
        "english",
        "marks-inside",
        "blank-form",
        "empty",
        "missing",
        "empty-body",
        "none",
    ],
)
def test_one_line(body, expected):
    assert one_line(body) == expected


def goal_body(line):
    return f"### מה רוצים\n\nמשהו.\n\n### הקשר / קישורים\n\nאפיון: x.md S-1.1\n{line}\n"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("מטרה בספרינט: Sprint 3 · 2. לוח מהיר", 2),
        ("מטרה בספרינט: Sprint 3 · לא מתאימה למטרות הספרינט", 0),
        ("- **מטרה בספרינט:** Sprint 3 · 1. משהו", 1),
        ("מטרה בספרינט: Sprint 9 · 2. לוח מהיר", None),
        ("מטרה בספרינט: Sprint 3 · משהו בלי מספר", None),
        ("מטרה בספרינט: Sprint 3·3. בלי רווחים", 3),
        ("מטרה בספרינט: Sprint 3", None),
        ("", None),
    ],
    ids=[
        "a-goal",
        "not-fitting",
        "bold-bullet",
        "another-sprint",
        "no-number",
        "no-spaces-around-the-dot",
        "no-goal-part",
        "none",
    ],
)
def test_sprint_goal(line, expected):
    assert sprint_goal(goal_body(line), "Sprint 3") == expected


@pytest.mark.parametrize(
    ("line", "sprint", "expected"),
    [
        ("מטרה בספרינט: Sprint 1 - OCPP server · 6. מסך", "ספרינט 1 - שרת OCPP", 6),
        ("מטרה בספרינט: Sprint 1 - OCPP server · 6. מסך", "ספרינט 2 - עומסים", None),
        ("מטרה בספרינט: Triage · 1. x", "Triage", 1),
        ("מטרה בספרינט: Triage · 1. x", "ספרינט 1", None),
        ("מטרה בספרינט: ספרינט 1 · 2. x", "Backlog", None),
    ],
    ids=[
        "renamed-milestone",
        "another-number",
        "same-name-no-number",
        "name-without-number",
        "sprint-without-number",
    ],
)
def test_sprint_goal_survives_a_rename(line, sprint, expected):
    assert sprint_goal(goal_body(line), sprint) == expected


def test_sprint_goal_reads_only_the_context():
    body = "### מה רוצים\n\nמטרה בספרינט: Sprint 3 · 1. x\n\n### הקשר / קישורים\n\n-\n"
    assert sprint_goal(body, "Sprint 3") is None
    assert sprint_goal(None, "Sprint 3") is None


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("הספרינט הזה:\n1. לוח מהיר\n2. בלי באגים\n", {1: "לוח מהיר", 2: "בלי באגים"}),
        ("", {}),
        (None, {}),
        ("רק משפט, בלי רשימה.", {}),
        ("1. ראשונה\n2. שנייה\n   1. תת-סעיף\n   3. עוד\n", {1: "ראשונה", 2: "שנייה"}),
    ],
    ids=["opening-and-list", "empty", "none", "no-list", "nested-items-skipped"],
)
def test_milestone_goals(description, expected):
    assert milestone_goals(description) == expected
