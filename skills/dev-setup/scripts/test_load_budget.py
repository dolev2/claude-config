"""Tests for load_budget.py: what a skill loads, and the budget check (S-7.1)."""

import json
import subprocess
import sys
from pathlib import Path

import load_budget
import pytest

SCRIPT = Path(load_budget.__file__)


def write(root: Path, path: str, text: str) -> None:
    """Writes a file under root, creating its folders."""
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small tree: a base, two rules (one by paths), and one skill with Read first."""
    write(tmp_path, "CLAUDE.md", "a" * 100)
    write(tmp_path, "rules/always.md", "b" * 50)
    write(tmp_path, "env/cloud.md", "f" * 20)
    write(tmp_path, "env/windows.md", "g" * 70)
    write(tmp_path, "rules/python.md", "---\npaths:\n  - '**/*.py'\n---\n" + "c" * 500)
    write(tmp_path, "skills/dev-setup/reference/pipeline.md", "d" * 200)
    write(tmp_path, "docs/specs/README.md", "e" * 30)
    skill = (
        "# Skill\n\n## Read first\n\nRead `pipeline.md`, `missing.md`, "
        "`$HOME/.claude/docs/specs/README.md` and the repo's `CLAUDE.md`.\n\n"
        "## Steps\n\nLater, `unread.md`.\n"
    )
    write(tmp_path, "skills/dev-x/SKILL.md", skill)
    write(tmp_path, "skills/dev-setup/scripts/load_budget.json", "{}")
    return tmp_path


def measured(root: Path) -> dict[str, dict[str, int]]:
    """The measurement of the working tree."""
    return load_budget.collect(root, None)


def test_base_counts_always_loaded_rules_and_the_largest_env_file(repo: Path) -> None:
    assert measured(repo)["base"] == {
        "CLAUDE.md": 100,
        "rules/always.md": 50,
        "env/windows.md": 70,
    }


def test_skill_counts_read_first_files_and_the_base(repo: Path) -> None:
    files = measured(repo)["dev-x"]
    assert set(files) == {
        "skills/dev-x/SKILL.md",
        "skills/dev-setup/reference/pipeline.md",
        "docs/specs/README.md",
        "CLAUDE.md",
        "rules/always.md",
        "env/windows.md",
    }


def test_a_file_named_after_read_first_is_not_counted(repo: Path) -> None:
    files = measured(repo)["dev-x"]
    assert str(load_budget.REFERENCE_DIR / "unread.md") not in files


def test_skill_without_read_first_counts_itself_and_the_base(tmp_path: Path) -> None:
    write(tmp_path, "CLAUDE.md", "a" * 10)
    write(tmp_path, "skills/dev-y/SKILL.md", "y" * 20)
    assert sum(measured(tmp_path)["dev-y"].values()) == 30


def test_hebrew_is_counted_in_utf8_bytes() -> None:
    assert load_budget.size("שלום") == 8


@pytest.mark.parametrize(
    ("budget", "enforced", "fails"),
    [
        (10, True, True),  # enforced and over: fails
        (10, False, False),  # over but not enforced yet: only reported
        (10_000, True, False),  # enforced and under: passes
    ],
)
def test_check_fails_only_an_enforced_overrun(
    budget: int, enforced: bool, fails: bool
) -> None:
    now = {"dev-x": {"a.md": 600, "b.md": 300, "c.md": 100, "d.md": 50}}
    budgets = {"dev-x": {"budget": budget, "enforced": enforced}}
    _, failures = load_budget.check(now, budgets)
    assert bool(failures) is fails


def test_failure_names_the_biggest_files() -> None:
    now = {"dev-x": {"a.md": 600, "b.md": 300, "c.md": 100, "d.md": 50}}
    _, failures = load_budget.check(now, {"dev-x": {"budget": 1, "enforced": True}})
    assert "a.md" in failures[0] and "c.md" in failures[0] and "d.md" not in failures[0]


def test_entry_without_budget_is_reported_not_failed() -> None:
    lines, failures = load_budget.check({"dev-new": {"a.md": 5000}}, {})
    assert failures == [] and "| dev-new |" in lines[-1]


def test_table_has_a_before_column_with_a_base_ref() -> None:
    now = {"dev-x": {"a.md": 2048}}
    lines, _ = load_budget.check(now, {}, before={"dev-x": {"a.md": 4096}})
    assert "לפני" in lines[0] and lines[-1] == "| dev-x | 4KB | 2KB | אין | לא |"


def run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    """Runs the script on a tree."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_cli_exit_codes(repo: Path) -> None:
    budget_file = repo / "skills/dev-setup/scripts/load_budget.json"
    assert run(repo).returncode == 0
    budget_file.write_text(json.dumps({"dev-x": {"budget": 1, "enforced": True}}))
    result = run(repo)
    assert result.returncode == 1 and "::error::dev-x" in result.stdout


def test_cli_reads_a_git_ref(repo: Path) -> None:
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "base"], check=True)
    write(repo, "skills/dev-setup/reference/pipeline.md", "d" * 20)
    result = run(repo, "--base", "HEAD")
    assert result.returncode == 0 and "| dev-x |" in result.stdout


def test_repo_budget_file_covers_every_skill() -> None:
    root = load_budget.ROOT
    budgets = json.loads((root / load_budget.BUDGET_FILE).read_text(encoding="utf-8"))
    assert set(budgets) == set(load_budget.collect(root, None))


def test_repo_base_is_enforced_and_inside_its_budget() -> None:
    root = load_budget.ROOT
    budgets = json.loads((root / load_budget.BUDGET_FILE).read_text(encoding="utf-8"))
    base = budgets[load_budget.BASE]
    total = sum(load_budget.collect(root, None)[load_budget.BASE].values())
    assert base["enforced"] and total <= base["budget"]
