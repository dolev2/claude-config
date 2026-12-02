"""drift_check.py: what an installed repo lacks of the pipeline today (S-1.87)."""

import drift_check
import pytest
from drift_check import TEMPLATES, UNION_LINE


def install(root, *paths):
    """Copies templates into a fake repo, as dev-setup did on the install day."""
    for path in paths:
        template = (drift_check.WORKFLOW_COPIES | drift_check.LINT_COPIES)[path]
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text((TEMPLATES / template).read_text(encoding="utf-8"), "utf-8")


@pytest.fixture
def repo(tmp_path):
    """A repo installed today: workflows, file guide check, union line, a spec."""
    install(tmp_path, *drift_check.WORKFLOW_COPIES, ".github/file_guide_check.py")
    (tmp_path / ".gitattributes").write_text(f"* text=auto\n{UNION_LINE}\n", "utf-8")
    (tmp_path / "docs/specs").mkdir(parents=True)
    (tmp_path / "docs/specs/widgets.md").write_text("# spec\n", "utf-8")
    (tmp_path / ".github/workflows/tests.yml").write_text(
        "steps: spec-check size-check\n", "utf-8"
    )
    return tmp_path


def test_a_repo_installed_today_has_no_drift(repo):
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == []


def test_labels_added_after_the_install_are_drift_not_core():
    names = set(drift_check.CORE_LABELS)
    assert drift_check.missing_labels(names) == [
        "paused",
        "priority:high",
        "has-open-questions",
    ]
    assert "paused" not in drift_check.CORE_LABELS


def test_unread_labels_give_no_label_lines(repo):
    assert drift_check.gaps(repo, None) == []


@pytest.mark.parametrize(
    ("change", "line"),
    [
        (
            lambda r: (r / ".github/workflows/close-out.yml").unlink(),
            "file .github/workflows/close-out.yml missing",
        ),
        (
            lambda r: (r / ".github/workflows/open-questions-gate.yml").write_text(
                "old\n", "utf-8"
            ),
            "file .github/workflows/open-questions-gate.yml differs",
        ),
        (
            lambda r: (r / ".gitattributes").write_text("* text=auto\n", "utf-8"),
            f"file .gitattributes without '{UNION_LINE}'",
        ),
        (
            lambda r: (r / "docs/specs/widgets.md").unlink(),
            "report no spec in docs/specs/ (dev-setup step 8)",
        ),
        (
            lambda r: (r / ".github/workflows/tests.yml").write_text("x\n", "utf-8"),
            "report no spec-check step in .github/workflows/tests.yml"
            " (dev-setup step 8)",
        ),
    ],
)
def test_each_gap_is_one_line(repo, change, line):
    change(repo)
    assert line in drift_check.gaps(repo, set(drift_check.LABELS))


def test_only_the_shared_part_of_a_copy_is_compared(repo):
    path = repo / ".github/file_guide_check.py"
    path.write_text(path.read_text("utf-8") + "\nEXTRA = 1\n", "utf-8")
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == []


def test_the_home_of_the_templates_keeps_its_own_workflows(repo):
    (repo / drift_check.HOME_OF_TEMPLATES).mkdir(parents=True)
    (repo / ".github/workflows/close-out.yml").write_text("own\n", "utf-8")
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == []


def test_fix_writes_the_template_and_keeps_the_local_part(repo):
    path = repo / ".github/file_guide_check.py"
    local = "# --- local ---\nCOVERED_BY_PATTERN = ['tests/*']\n"
    path.write_text("old shared part\n" + local, "utf-8")
    (repo / ".github/workflows/close-out.yml").unlink()
    (repo / ".gitattributes").write_text("* text=auto", "utf-8")

    written = drift_check.fix_files(repo)

    assert sorted(written) == [
        ".gitattributes",
        ".github/file_guide_check.py",
        ".github/workflows/close-out.yml",
    ]
    assert path.read_text("utf-8").endswith(local)
    assert (repo / ".gitattributes").read_text(
        "utf-8"
    ) == f"* text=auto\n{UNION_LINE}\n"
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == []


def test_fix_never_touches_the_spec_first_order(repo):
    (repo / "docs/specs/widgets.md").unlink()
    assert drift_check.fix_files(repo) == []
    assert not list((repo / "docs/specs").iterdir())


def test_create_labels_sends_the_table_and_reports_failures(monkeypatch):
    calls = []

    def gh_run(*args):
        calls.append(args)
        return (1, "", "HTTP 422") if "name=paused" in args else (0, "", "")

    monkeypatch.setattr(drift_check, "gh_run", gh_run)
    failed = drift_check.create_labels("acme/widgets", ["paused", "priority:high"])
    assert failed == ["FAILED paused: HTTP 422"]
    assert "color=b60205" in calls[1]
    assert all("repos/acme/widgets/labels" in call for call in calls)
