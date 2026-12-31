"""issue_body.py: the "אפיון:" line (#226, #238), the one line (S-1.84), and the sprint
goal lines (S-1.85)."""

import pytest
from issue_body import (
    GoalLine,
    dependency_line,
    goal_lines,
    one_line,
    reason_refs,
    spec_line,
    with_goal_line,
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


GOAL_BODY = (
    "### מה רוצים\n\nמשהו.\n\n### הקשר / קישורים\n\n{context}\n\n"
    "### Plan\n\n- **אפיון:** y.md S-9.9\n\n### שאלות פתוחות\n\n- [ ] שאלה\n"
)
NEW = "מטרה בספרינט: ייצוב · 2. פחות טעינה."


def goal_body_of(context):
    return GOAL_BODY.format(context=context)


def test_with_goal_line_replaces_the_line_in_place():
    old = goal_body_of("אפיון: x.md S-1.1\nמטרה בספרינט: ישן · 1. נוסח.\nתלוי ב: #4")
    new = goal_body_of(f"אפיון: x.md S-1.1\n{NEW}\nתלוי ב: #4")
    assert with_goal_line(old, NEW) == new


def test_with_goal_line_makes_several_lines_one_at_the_first_place():
    old = goal_body_of(f"אפיון: x.md S-1.1\n- מטרה בספרינט: א · 1. ב\n{NEW}\nסוף")
    new = goal_body_of(f"אפיון: x.md S-1.1\n{NEW}\nסוף")
    assert with_goal_line(old, NEW) == new


def test_with_goal_line_adds_it_under_the_spec_line():
    old = goal_body_of("תלוי ב: #4\nאפיון: x.md S-1.1\nמקור: #3")
    new = goal_body_of(f"תלוי ב: #4\nאפיון: x.md S-1.1\n{NEW}\nמקור: #3")
    assert with_goal_line(old, NEW) == new


def test_with_goal_line_adds_it_at_the_end_of_a_section_without_a_spec_line():
    old = goal_body_of("מקור: #3\nתלוי ב: #4")
    new = goal_body_of(f"מקור: #3\nתלוי ב: #4\n{NEW}")
    assert with_goal_line(old, NEW) == new


def test_with_goal_line_in_a_last_section_with_no_final_newline():
    old = "### הקשר / קישורים\n\nאפיון: x.md S-1.1"
    assert with_goal_line(old, NEW) == f"{old}\n{NEW}\n"


def test_with_goal_line_works_under_a_second_level_heading():
    old = "## הקשר / קישורים\n\nמקור: #3\n\n## Plan\n\nטקסט\n"
    assert (
        with_goal_line(old, NEW)
        == f"## הקשר / קישורים\n\nמקור: #3\n{NEW}\n\n## Plan\n\nטקסט\n"
    )


def test_with_goal_line_keeps_crlf():
    old = "### הקשר / קישורים\r\n\r\nמקור: #3\r\n"
    assert (
        with_goal_line(old, NEW) == f"### הקשר / קישורים\r\n\r\nמקור: #3\r\n{NEW}\r\n"
    )


def test_with_goal_line_ignores_a_goal_line_outside_the_context():
    old = f"### מה רוצים\n\n{NEW}\n\n### הקשר / קישורים\n\nמקור: #3\n"
    assert (
        with_goal_line(old, NEW)
        == f"### מה רוצים\n\n{NEW}\n\n### הקשר / קישורים\n\nמקור: #3\n{NEW}\n"
    )


def test_with_goal_line_without_a_context_section_gives_none():
    assert with_goal_line("### מה רוצים\n\nמשהו\n", NEW) is None


def test_with_goal_line_goes_above_the_rule_that_closes_the_context():
    old = "### הקשר / קישורים\n\nתלוי ב: #2\n\n---\n### Plan\n\nטקסט\n"
    new = f"### הקשר / קישורים\n\nתלוי ב: #2\n{NEW}\n\n---\n### Plan\n\nטקסט\n"
    assert with_goal_line(old, NEW) == new


@pytest.mark.parametrize(
    "context, blockers, inside",
    [
        ("תלוי ב: #13 (המבנים של המנוע), #14 (מסך הכניסה).", [13, 14], []),
        ("תלוי ב: #4, #7.", [4, 7], []),
        ("תלוי ב: #4 (המנוע), #7.", [4, 7], []),
        ("Depends on: #4 (the engine, see #9)", [4], [9]),
        ("תלוי ב: #4 (ההחלטה (של #9) על המבנה, #8)", [4], [8, 9]),
        ("תלוי ב: #4 (מחליף את #9), #5 (כמו #9)", [4, 5], [9]),
        ("תלוי ב: #4 (המנוע, #7", [4, 7], []),
        ("תלוי ב: #4 (כמו owner/name#9, חלק S-1.2)", [4], []),
        ("תלוי ב: אין.", [], []),
        ("אפיון: docs/specs/a.md S-1.1 (#9)", None, []),
    ],
)
def test_a_reason_in_parentheses_is_not_a_blocker(context, blockers, inside):
    assert dependency_line(context) == blockers
    assert reason_refs(context) == inside
