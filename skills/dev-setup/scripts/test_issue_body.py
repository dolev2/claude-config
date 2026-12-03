"""issue_body.py: the "אפיון:" line (#226, #238), the one line (S-1.84), and the sprint
goal lines (S-1.85)."""

import pytest
from issue_body import (
    GoalLine,
    dependency_line,
    goal_lines,
    one_line,
    spec_line,
    without_goal_lines,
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
        ("מטרה בספרינט: Sprint 3 · 2. לוח מהיר", [GoalLine("Sprint 3", 2, "לוח מהיר")]),
        ("- **מטרה בספרינט:** Sprint 3 · 1. משהו", [GoalLine("Sprint 3", 1, "משהו")]),
        (
            "מטרה בספרינט: Sprint 3·3. בלי רווחים",
            [GoalLine("Sprint 3", 3, "בלי רווחים")],
        ),
        (
            "מטרה בספרינט: Sprint 3 · לא מתאימה למטרות הספרינט",
            [GoalLine("Sprint 3", None, "לא מתאימה למטרות הספרינט")],
        ),
        ("מטרה בספרינט: Sprint 3", [GoalLine("Sprint 3", None, "")]),
        (
            "מטרה בספרינט: א · 1. x\nמטרה בספרינט: ב · 2. y",
            [GoalLine("א", 1, "x"), GoalLine("ב", 2, "y")],
        ),
        ("", []),
    ],
    ids=[
        "a-goal",
        "bold-bullet",
        "no-spaces",
        "no-number",
        "no-goal-part",
        "two",
        "none",
    ],
)
def test_goal_lines(line, expected):
    assert goal_lines(goal_body(line)) == expected


def test_goal_lines_reads_only_the_context():
    body = "### מה רוצים\n\nמטרה בספרינט: Sprint 3 · 1. x\n\n### הקשר / קישורים\n\n-\n"
    assert goal_lines(body) == []
    assert goal_lines(None) == []


@pytest.mark.parametrize(
    "line",
    [
        "מטרה בספרינט: Sprint 3 · 2. לוח מהיר",
        "- **מטרה בספרינט:** Sprint 3 · 1. משהו",
        "מטרה בספרינט: א · 1. x\nמטרה בספרינט: ב · 2. y",
    ],
    ids=["one", "bold-bullet", "two"],
)
def test_without_goal_lines_deletes_only_them(line):
    expected = "### מה רוצים\n\nמשהו.\n\n### הקשר / קישורים\n\nאפיון: x.md S-1.1\n"
    assert without_goal_lines(goal_body(line)) == expected


def test_without_goal_lines_keeps_the_rest_as_it_was():
    body = (
        "### מה רוצים\r\n\r\nמטרה בספרינט: S · 1. נשאר\r\n\r\n"
        "### הקשר / קישורים\r\n\r\nתלוי ב: #1.\r\nמטרה בספרינט: S · 1. x\r\n"
        "\r\n---\r\n### Plan\r\n"
    )
    assert without_goal_lines(body) == body.replace("מטרה בספרינט: S · 1. x\r\n", "")


def test_without_goal_lines_leaves_a_body_without_a_line_alone():
    body = goal_body("תלוי ב: #3.")
    assert without_goal_lines(body) == body
    assert without_goal_lines("") == ""
