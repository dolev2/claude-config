"""Tests for models.py: the table of S-1.104, the skills' heads, a session's model."""

import json
import subprocess
import sys
from pathlib import Path

import models
import pytest

SCRIPT = Path(models.__file__)
TABLE = """# models

| המפתח | סוג העבודה | הסקיל | המודל | המאמץ |
|---|---|---|---|---|
| `spec` | אפיון | `dev-spec` | `opus` | `high` |
| `code` | קידוד | `dev-code` | `sonnet` | `medium` |
| `plan` | תכנון | `dev-plan` | `opus` | `high` |
| `escalated` | קידוד שנתקע | | `opus` | `high` |
| `code-review` | הסוקר | | `opus` | `high` |

| עמודה | אחרת |
|---|---|
| `x` | y |
"""


def skill(root: Path, name: str, head: str) -> None:
    folder = root / name
    folder.mkdir()
    (folder / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: d\n{head}---\n\n# body\nmodel: x\n",
        encoding="utf-8",
    )


def test_parse_table_reads_only_the_model_table():
    rows = models.parse_table(TABLE)
    assert list(rows) == ["spec", "code", "plan", "escalated", "code-review"]
    assert rows["code-review"] == {
        "key": "code-review",
        "work": "הסוקר",
        "skill": "",
        "model": "opus",
        "effort": "high",
    }


@pytest.mark.parametrize(
    ("key", "model", "effort"),
    [
        ("spec", "opus", "high"),
        ("plan", "opus", "high"),
        ("code", "sonnet", "medium"),
        ("code-review", "opus", "high"),
        ("escalated", "opus", "high"),
        ("merge-review", "opus", "high"),
        ("merge", "sonnet", "low"),
        ("orchestrate", "opus", "medium"),
        ("next", "sonnet", "low"),
        ("status", "haiku", "low"),
        ("search", "haiku", "low"),
    ],
)
def test_the_real_table_has_the_row_of_the_spec(key, model, effort):
    """The table of S-1.104 (Dolev, 7.12.2026), as reference/models.md holds it."""
    row = models.row(key)
    assert (row["model"], row["effort"]) == (model, effort)


def test_unknown_key_and_status_raise():
    with pytest.raises(models.UnknownKeyError):
        models.row("nope")
    with pytest.raises(models.UnknownKeyError):
        models.child("in-review")


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("spec", {"model": "opus", "effort": "high"}),
        ("explore", {"model": "sonnet", "effort": "medium"}),
        ("ready-to-execute", {"model": "sonnet", "effort": "medium"}),
        ("needs-repair", {"model": "opus", "effort": "high"}),
    ],
)
def test_child_opens_on_its_row(status, expected):
    """A child that plans and codes opens on the code row (#763, question 1)."""
    assert models.child(status, models.parse_table(TABLE)) == expected


@pytest.mark.parametrize(
    ("model_id", "family"),
    [
        ("claude-sonnet-5-5", "sonnet"),
        ("claude-opus-5[1m]", "opus"),
        ("haiku", "haiku"),
        ("gpt-x", "gpt-x"),
        (None, ""),
    ],
)
def test_family(model_id, family):
    assert models.family(model_id) == family


@pytest.mark.parametrize(
    ("keys", "configured", "current", "served", "reason"),
    [
        (("code",), "sonnet", "claude-sonnet-5-5", "claude-sonnet-5-5", None),
        (("code",), None, None, None, None),
        (("code", "plan"), "sonnet", "claude-sonnet-5-5", "claude-opus-5-5", None),
        (
            ("code",),
            "sonnet",
            "claude-opus-5-5",
            None,
            "השירות החליף מודל: עכשיו opus, ובטבלה sonnet",
        ),
        (
            ("code",),
            "claude-sonnet-5-5",
            "claude-sonnet-5-5",
            "claude-haiku-5-5",
            "השירות החליף מודל: בתור האחרון haiku, ובטבלה sonnet",
        ),
        (("code",), "opus", "opus", "opus", "נפתח על opus, ובטבלה sonnet"),
    ],
)
def test_session_mismatch(keys, configured, current, served, reason):
    rows = models.parse_table(TABLE)
    assert models.session_mismatch(keys, configured, current, served, rows) == reason


def test_skill_gaps_pass_when_the_head_matches(tmp_path):
    rows = models.parse_table(TABLE)
    skill(tmp_path, "dev-spec", "model: opus\neffort: high\n")
    skill(tmp_path, "dev-code", "model: sonnet\neffort: medium\n")
    skill(tmp_path, "dev-plan", "model: opus\neffort: high\n")
    assert models.skill_gaps(rows, tmp_path) == []


def test_skill_gaps_say_what_to_change(tmp_path):
    rows = models.parse_table(TABLE)
    skill(tmp_path, "dev-spec", "model: sonnet\neffort: high\n")
    skill(tmp_path, "dev-code", "model: sonnet\n")
    gaps = models.skill_gaps(rows, tmp_path)
    assert gaps[0].startswith("dev-spec/SKILL.md: set `model: opus`")
    assert "found sonnet" in gaps[0]
    assert gaps[1].startswith("dev-code/SKILL.md: set `effort: medium`")
    assert "found nothing" in gaps[1]
    assert gaps[2].startswith("dev-plan: no SKILL.md")
    assert len(gaps) == 3


def test_every_skill_in_the_tree_matches_its_row():
    """The frontmatter is a copy of reference/models.md, and this keeps it one."""
    assert models.skill_gaps(models.table(), models.SKILLS_DIR) == []


def test_dev_plan_forks_so_planning_runs_on_its_own_model():
    """Through the Skill tool a skill keeps the session model unless it forks."""
    text = (models.SKILLS_DIR / "dev-plan" / "SKILL.md").read_text(encoding="utf-8")
    assert models.frontmatter(text).get("context") == "fork"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_cli_row_child_session_and_unknown():
    row = run("row", "status")
    assert row.returncode == 0
    assert json.loads(row.stdout)["model"] == "haiku"
    assert json.loads(run("child", "explore").stdout) == {
        "model": "sonnet",
        "effort": "medium",
    }
    match = run("session", "task", "--configured", "sonnet", "--served", "opus")
    assert (match.returncode, json.loads(match.stdout)["match"]) == (0, True)
    off = run("session", "spec", "--configured", "claude-sonnet-5-5")
    assert off.returncode == 1
    assert json.loads(off.stdout)["reason"] == "נפתח על sonnet, ובטבלה opus"
    own = run("session", "orchestrate", "--current", "claude-sonnet-5-5")
    assert json.loads(own.stdout)["reason"] == (
        "השירות החליף מודל: עכשיו sonnet, ובטבלה opus"
    )
    assert run("session", "in-review").returncode == 2
    unknown = run("row", "nope")
    assert unknown.returncode == 2
    assert "nope" in unknown.stderr
    assert run("check").returncode == 0


def test_stage_row_by_label_and_marker():
    """S-1.105: the label or an escalation marker moves a task to the strong row."""
    marker = "<!-- escalation: code בדיקות אדומות פעמיים -->"
    assert models.stage_row(["task"], ["שלום"]) == "code"
    assert models.stage_row(["task", "strong-model"], []) == "escalated"
    assert models.stage_row(["task"], ["x", marker]) == "escalated"
    # the label removed after an escalation does not send the task back
    assert models.stage_row([], [marker]) == "escalated"
    # a marker with no stage is no marker
    assert models.stage_row([], ["<!-- escalation: -->"]) == "code"


def test_escalation_marks_read_stage_and_reason():
    body = "טקסט\n<!-- escalation: code בדיקות אדומות -->"
    assert models.escalation_marks([body, None]) == [
        {"stage": "code", "reason": "בדיקות אדומות"}
    ]


def test_child_escalated_opens_a_code_child_on_the_strong_row():
    rows = models.parse_table(TABLE)
    strong = {"model": "opus", "effort": "high"}
    assert models.child("ready-to-execute", rows, escalated=True) == strong
    assert models.child("explore", rows, escalated=True) == strong
    # a spec child is not a code child: the flag leaves it alone
    assert models.child("spec", rows, escalated=True) == strong


def test_cli_session_escalation_note():
    out = run("session", "task", "--escalation", "override", "--configured", "opus")
    assert (out.returncode, json.loads(out.stdout)["note"]) == (0, "עקיפה")
    assert run("session", "task", "--configured", "opus").returncode == 1


def test_marker_must_start_a_line_and_name_a_stage():
    """A quoted marker, or one with no stage before a later `-->`, is no marker."""
    quoted = "הפורמט הוא `<!-- escalation: code סיבה -->` בתגובה"
    record = "<!-- escalation: -->\n<!-- stage-usage: {} -->"
    assert models.escalation_marks([quoted, record]) == []
