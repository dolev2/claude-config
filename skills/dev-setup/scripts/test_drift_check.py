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
    """A repo installed today: workflows, ruff.toml, union line, a spec."""
    install(tmp_path, *drift_check.WORKFLOW_COPIES, "ruff.toml")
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
        "needs:sprint-goal",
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
            lambda r: (r / ".github/workflows/sprint-goal-guard.yml").unlink(),
            "file .github/workflows/sprint-goal-guard.yml missing",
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
    path = repo / "ruff.toml"
    path.write_text(path.read_text("utf-8") + "\nextra = 1\n", "utf-8")
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == []


def test_the_home_of_the_templates_keeps_its_own_workflows(repo):
    (repo / drift_check.HOME_OF_TEMPLATES).mkdir(parents=True)
    (repo / ".github/workflows/close-out.yml").write_text("own\n", "utf-8")
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == []


def test_fix_writes_the_template_and_keeps_the_local_part(repo):
    path = repo / "ruff.toml"
    local = "# --- local ---\n[lint.per-file-ignores]\n"
    path.write_text("old shared part\n" + local, "utf-8")
    (repo / ".github/workflows/close-out.yml").unlink()
    (repo / ".github/workflows/sprint-goal-guard.yml").unlink()
    (repo / ".gitattributes").write_text("* text=auto", "utf-8")

    written = drift_check.fix_files(repo)

    assert sorted(written) == [
        ".gitattributes",
        ".github/workflows/close-out.yml",
        ".github/workflows/sprint-goal-guard.yml",
        "ruff.toml",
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


OLD_COPY = ".github/file_guide_check.py"
OLD_STEP = "    steps:\n      - run: python .github/file_guide_check.py\n"


def old_copy(repo, local: str) -> None:
    """The copy a repo installed before S-4.21 keeps, with its local part."""
    text = "def main(covered_by_pattern):\n    return 0\n\n\n" + local
    (repo / OLD_COPY).write_text(text, "utf-8")
    (repo / drift_check.TESTS_WORKFLOW).write_text(
        "steps: spec-check size-check\n" + OLD_STEP, "utf-8"
    )
    (repo / "CLAUDE.md").write_text("python .github/file_guide_check.py\n", "utf-8")


def test_an_old_copy_is_one_line(repo):
    old_copy(repo, "# --- local ---\nCOVERED_BY_PATTERN: list[str] = []\n")
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == [
        f"file {OLD_COPY} old copy (S-4.21)"
    ]


def test_fix_moves_an_old_copy_with_its_exceptions(repo):
    old_copy(
        repo,
        "# --- local ---\nCOVERED_BY_PATTERN = [\n"
        '    "tests/test_*.py",  # tests\n    "docs/*.png",\n]\n'
        'if __name__ == "__main__":\n    main(COVERED_BY_PATTERN)\n',
    )

    lines = drift_check.move_old_guide_copy(repo)

    assert lines == [
        f"wrote {drift_check.GUIDE_PATTERNS}",
        f"removed {OLD_COPY}",
        f"wrote {drift_check.TESTS_WORKFLOW}",
        "wrote CLAUDE.md",
    ]
    patterns = (repo / drift_check.GUIDE_PATTERNS).read_text("utf-8").splitlines()
    assert [p for p in patterns if not p.startswith("#")] == [
        "tests/test_*.py",
        "docs/*.png",
    ]
    assert not (repo / OLD_COPY).exists()
    workflow = (repo / drift_check.TESTS_WORKFLOW).read_text("utf-8")
    assert f"      - uses: {drift_check.GUIDE_ACTION}\n" in workflow
    assert "file_guide_check.py" not in workflow
    claude_md = (repo / "CLAUDE.md").read_text("utf-8")
    assert claude_md == drift_check.GUIDE_COMMAND + "\n"
    assert drift_check.gaps(repo, set(drift_check.LABELS)) == []


def test_fix_without_exceptions_writes_no_patterns_file(repo):
    old_copy(repo, "# --- local ---\nCOVERED_BY_PATTERN: list[str] = []\n")
    lines = drift_check.move_old_guide_copy(repo)
    assert lines[0] == f"removed {OLD_COPY}"
    assert not (repo / drift_check.GUIDE_PATTERNS).exists()
    assert not (repo / OLD_COPY).exists()


@pytest.mark.parametrize(
    "local",
    [
        "COVERED_BY_PATTERN = []\n",  # no marker
        "# --- local ---\nCOVERED_BY_PATTERN = make_list()\n",
        "# --- local ---\nCOVERED_BY_PATTERN = [1]\n",
        "# --- local ---\nCOVERED_BY_PATTERN = [\n",
        "# --- local ---\nCOVERED_BY_PATTERN = [{[1]: 2}]\n",  # TypeError
    ],
)
def test_an_unreadable_copy_is_reported_and_kept(repo, local):
    old_copy(repo, local)
    assert drift_check.move_old_guide_copy(repo) == [
        f"report {OLD_COPY}: exceptions not read"
    ]
    assert (repo / OLD_COPY).exists()
    assert OLD_STEP in (repo / drift_check.TESTS_WORKFLOW).read_text("utf-8")


def test_no_old_copy_is_nothing_to_move(repo):
    assert drift_check.move_old_guide_copy(repo) == []


def test_a_step_of_another_shape_keeps_the_copy(repo):
    old_copy(repo, "# --- local ---\nCOVERED_BY_PATTERN = ['tests/*']\n")
    workflow = repo / drift_check.TESTS_WORKFLOW
    workflow.write_text("      - run: python3 .github/file_guide_check.py\n", "utf-8")
    assert drift_check.move_old_guide_copy(repo) == [
        f"report {drift_check.TESTS_WORKFLOW}: file guide step not moved, copy kept"
    ]
    assert (repo / OLD_COPY).exists()
    assert not (repo / drift_check.GUIDE_PATTERNS).exists()


def test_the_command_moves_in_every_doc_that_lists_it(repo):
    old_copy(repo, "# --- local ---\nCOVERED_BY_PATTERN = []\n")
    (repo / ".claude").mkdir()
    for doc in (".claude/CLAUDE.md", "README.md"):
        (repo / doc).write_text("python .github/file_guide_check.py\n", "utf-8")
    lines = drift_check.move_old_guide_copy(repo)
    assert lines[-3:] == [
        "wrote CLAUDE.md",
        "wrote .claude/CLAUDE.md",
        "wrote README.md",
    ]
    for doc in drift_check.GUIDE_COMMAND_DOCS:
        assert (repo / doc).read_text("utf-8") == drift_check.GUIDE_COMMAND + "\n"


def test_a_patterns_file_already_there_is_kept_and_added_to(repo):
    old_copy(repo, "# --- local ---\nCOVERED_BY_PATTERN = ['a/*', 'b/*']\n")
    (repo / drift_check.GUIDE_PATTERNS).write_text("# mine\na/*", "utf-8")
    drift_check.move_old_guide_copy(repo)
    text = (repo / drift_check.GUIDE_PATTERNS).read_text("utf-8")
    assert text == "# mine\na/*\nb/*\n"


def test_fix_prints_the_move(repo, monkeypatch, capsys):
    old_copy(repo, "# --- local ---\nCOVERED_BY_PATTERN = []\n")
    monkeypatch.setattr(drift_check, "current_repo", lambda: "acme/widgets")
    monkeypatch.setattr(
        drift_check, "label_names", lambda repo: set(drift_check.LABELS)
    )
    monkeypatch.setattr(drift_check, "repo_root", lambda: repo)
    assert drift_check.main(["--fix"]) == 0
    out = capsys.readouterr().out
    assert f"removed {OLD_COPY}" in out
    assert "old copy" not in out


def write_section(repo, body, name="CLAUDE.md"):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"# repo\n\n## הרמה לסקירה\n{body}\n\n## אחר\n- פקודה: `x.ps1`\n", "utf-8"
    )


def review_lines(repo):
    return [
        g for g in drift_check.gaps(repo, set(drift_check.LABELS)) if "review app" in g
    ]


@pytest.mark.parametrize(
    "command",
    [
        "scripts/review-app.ps1",
        "powershell -ExecutionPolicy Bypass -File scripts/x.ps1",
        "scripts\\start.cmd",
        "CMD /c start.bat",
    ],
)
def test_a_windows_only_review_app_command_is_one_report_line(repo, command):
    write_section(repo, f"- פקודה: `{command}` (רצה מהשורש)")
    assert review_lines(repo) == [
        f"report review app command is Windows-only: {command} "
        "(S-4.22: open a task in the repo)"
    ]


@pytest.mark.parametrize(
    "body",
    [
        "- פקודה: `scripts/review-app.sh`",
        "- פקודה: `scripts/review-app.sh`\n- פקודה ב-Windows: `scripts/review-app.ps1`",
        "- פקודה: `scripts/review-app.ps1`\n- פקודה: `npm run dev`",
        "אין אפליקציה.",
        "- פורטים: `5173`",
    ],
)
def test_a_command_that_runs_on_linux_or_no_command_is_no_gap(repo, body):
    write_section(repo, body)
    assert review_lines(repo) == []


def test_no_file_and_no_section_are_no_gap(repo):
    assert review_lines(repo) == []
    (repo / "CLAUDE.md").write_text("# repo\n- פקודה: `a.ps1`\n", "utf-8")
    assert review_lines(repo) == []


def test_the_section_in_dot_claude_is_read(repo):
    write_section(repo, "- פקודה: `a.ps1`", ".claude/CLAUDE.md")
    assert len(review_lines(repo)) == 1


def test_fix_leaves_the_review_app_line_and_main_prints_it(repo, monkeypatch, capsys):
    write_section(repo, "- פקודה: `a.ps1`")
    before = (repo / "CLAUDE.md").read_text("utf-8")
    monkeypatch.setattr(drift_check, "current_repo", lambda: "acme/widgets")
    monkeypatch.setattr(drift_check, "label_names", lambda r: set(drift_check.LABELS))
    monkeypatch.setattr(drift_check, "repo_root", lambda: repo)
    assert drift_check.main(["--fix"]) == 0
    assert (repo / "CLAUDE.md").read_text("utf-8") == before
    assert "Windows-only: a.ps1" in capsys.readouterr().out


@pytest.mark.parametrize(
    "marked, lines",
    [
        (
            False,
            [
                "report no spec in docs/specs/ (dev-setup step 8)",
                "report no spec-check step in .github/workflows/tests.yml "
                "(dev-setup step 8)",
                "report no size-check step in .github/workflows/tests.yml "
                "(dev-setup step 8)",
            ],
        ),
        (
            True,
            [
                "report no size-check step in .github/workflows/tests.yml "
                "(dev-setup step 8)"
            ],
        ),
    ],
)
def test_an_exempt_repo_is_not_asked_for_a_spec(tmp_path, marked, lines):
    if marked:
        (tmp_path / "CLAUDE.md").write_text("Spec exempt: yes\n", encoding="utf-8")
    assert drift_check.order_gaps(tmp_path) == lines
