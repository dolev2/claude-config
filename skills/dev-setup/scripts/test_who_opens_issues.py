"""The table of when a task is opened, updated or closed (S-1.135).

The table is complete, every place that opens or closes an issue has a row, every skill
that does so points at it, and a row marked "not built yet" points at an open part.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
TABLE = ROOT / "skills/dev-setup/reference/who-opens-issues.md"
SPEC = ROOT / "docs/specs/claude-config.md"
POINTER = "reference/who-opens-issues.md"

# S-1.135's nine reasons, each by the parts its row names.
REASONS = {
    "idea": {"S-1.12"},
    "merged spec": {"S-1.102"},
    "changed or deleted part": {"S-1.34"},
    "split": {"S-1.66", "S-1.140"},
    "bug": {"S-1.5"},
    "follow-up": {"S-1.47"},
    "check after deploy": {"S-1.132"},
    "model lookback": {"S-1.107"},
    "epic": {"S-1.141", "S-1.144"},
}

# A command that opens or closes an issue, in a script and in a document or skill.
SCRIPT_COMMAND = re.compile(r'"state=closed"|/issues",\s*"-X",\s*"POST"')
DOC_COMMAND = re.compile(r"gh issue (?:create|close)\b|-f state=closed\b")
# Files with such a command that need no row, each with its reason.
EXCEPTIONS = {
    "cloud.md": "the table that translates gh commands to REST, not a reason to open",
}

# The skills that open, update or close a task, and any other that runs `dev-issue`.
SKILLS = (
    "dev-issue",
    "dev-plan",
    "dev-code",
    "dev-ship",
    "dev-spec",
    "dev-next",
    "dev-orchestrate",
    "dev-sprint-plan",
)
# Skills that name `dev-issue` without opening anything.
SKILL_EXCEPTIONS = {
    "dev-setup": "installs the pipeline; names dev-issue as one of its skills",
}

NOT_BUILT = re.compile(r"עוד לא נבנה: (S-\d+\.\d+)")


def rows(table: str) -> list[list[str]]:
    lines = [line for line in table.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def missing_reasons(table: str) -> list[str]:
    named = [set(re.findall(r"S-\d+\.\d+", row[-1])) for row in rows(table)]
    return [
        reason
        for reason, parts in REASONS.items()
        if not all(any(part in cell for cell in named) for part in parts)
    ]


def commands_without_row(files: dict[str, str], table: str) -> list[str]:
    """The names of the files that open or close an issue and have no row."""
    cells = " ".join(cell for row in rows(table) for cell in row)
    missing = []
    for path, text in files.items():
        file = Path(path)
        pattern = SCRIPT_COMMAND if file.suffix == ".py" else DOC_COMMAND
        name = file.parent.name if file.name == "SKILL.md" else file.name
        if name in EXCEPTIONS or not pattern.search(text):
            continue
        if f"`{name}`" not in cells:
            missing.append(path)
    return missing


def skills_without_pointer(skills: dict[str, str]) -> list[str]:
    """`skills` maps a skill's name to its SKILL.md."""
    missing = []
    for name, text in skills.items():
        body = text.split("\n---\n", 1)[-1]
        opens = name in SKILLS or "dev-issue" in body or DOC_COMMAND.search(body)
        if opens and name not in SKILL_EXCEPTIONS and POINTER not in body:
            missing.append(name)
    return missing


def stale_marks(table: str, spec: str) -> list[str]:
    """Parts marked "not built yet" that are Done, or are not in the spec."""
    stale = []
    for part in NOT_BUILT.findall(table):
        found = re.search(
            rf"^#+ {re.escape(part)} · .*\n+\*\*מצב:\*\* (\S+)", spec, re.MULTILINE
        )
        if not found or found.group(1) == "Done":
            stale.append(part)
    return stale


def pipeline_files() -> dict[str, str]:
    paths = [
        *ROOT.glob("skills/**/*.py"),
        *ROOT.glob("skills/**/*.md"),
        *ROOT.glob("hooks/*.py"),
    ]
    return {
        str(path.relative_to(ROOT)): path.read_text(encoding="utf-8")
        for path in paths
        if not path.name.startswith("test_") and path != TABLE
        if "synced" not in path.parts
    }


def table() -> str:
    return TABLE.read_text(encoding="utf-8")


def test_table_has_every_reason_and_no_empty_cell():
    assert missing_reasons(table()) == []
    assert all(len(row) == 6 and all(row) for row in rows(table()))


def test_every_place_that_opens_or_closes_has_a_row():
    assert commands_without_row(pipeline_files(), table()) == []


@pytest.mark.parametrize(
    "path, text",
    [
        ("skills/x/scripts/opener.py", 'gh_api(f"repos/{r}/issues", "-X", "POST")'),
        ("skills/x/closer.md", "gh api -X PATCH r/issues/1 -f state=closed"),
        ("skills/x-opens/SKILL.md", "gh issue create --title t"),
    ],
)
def test_a_command_with_no_row_is_named(path, text):
    assert commands_without_row({path: text}, table()) == [path]


def test_every_skill_that_opens_or_closes_points_at_the_table():
    skills = {
        path.parent.name: path.read_text(encoding="utf-8")
        for path in ROOT.glob("skills/dev-*/SKILL.md")
    }
    assert set(SKILLS) <= set(skills)
    assert skills_without_pointer(skills) == []


def test_a_skill_that_runs_dev_issue_without_the_pointer_fails():
    assert skills_without_pointer({"dev-new": "---\n---\nrun `dev-issue`"}) == [
        "dev-new"
    ]


def test_no_mark_is_left_on_a_built_part():
    assert stale_marks(table(), SPEC.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "state, stale",
    [("**מצב:** פתוח (#1)", []), ("**מצב:** Done (#1)", ["S-9.1"])],
)
def test_the_mark_passes_on_an_open_part_only(state, stale):
    spec = f"#### S-9.1 · חלק\n{state}\n"
    assert stale_marks("עוד לא נבנה: S-9.1", spec) == stale


def test_the_mark_fails_on_an_unknown_part():
    assert stale_marks("עוד לא נבנה: S-9.9", "") == ["S-9.9"]
