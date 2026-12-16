"""spec_part.py: reads only the parts a task needs, from a git ref."""

import subprocess
import sys
from pathlib import Path

import gh_rest
import pytest
import spec_part

SCRIPT = Path(__file__).resolve().parent / "spec_part.py"
PATH = "docs/specs/demo.md"
SPEC = """# Demo

<!-- toc -->
## תוכן העניינים
- [S-1.1](#s-11)
<!-- /toc -->

## פרק 1 · ראשון
**בריפו:** `src/`, `docs/`

### S-1.1 · ראשון
**מצב:** פתוח (#1)
**תלוי ב-S-1.2 וב-S-1.3.**
```
### S-8.8 · דוגמה בתוך בלוק
```
טקסט של ראשון.

### S-1.2 · שני
**מצב:** פתוח (#2)
תלוי ב-S-1.3: הסבר, ואחריו S-1.9.
טקסט של שני.

### S-1.3 · שלישי
**מצב:** פתוח (#3)
תלוי ב-S-1.4 (המטרות) וב-S-5.5 (עוד).
טקסט של שלישי.

### S-1.4 · רביעי
**מצב:** פתוח (#4)
טקסט של רביעי.

## פרק 2 · שני
**בריפו:** `other/`

### S-2.1 · חמישי
**מצב:** פתוח (#5)
טקסט של חמישי.
"""


@pytest.fixture
def repo(tmp_path):
    """A temporary git repo with the spec committed on main."""
    (tmp_path / "docs/specs").mkdir(parents=True)
    (tmp_path / PATH).write_text(SPEC, encoding="utf-8")
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "."],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
    ):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True)
    return tmp_path


def run(repo, *args, capsys):
    code = spec_part.main([*args, "--root", str(repo), "--ref", "main"])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_one_part_with_its_chapter_line_and_no_other_part(repo, capsys):
    code, out, _ = run(repo, PATH, "S-1.4", capsys=capsys)
    assert code == 0
    assert "**בריפו:** `src/`, `docs/`" in out
    assert "טקסט של רביעי." in out
    assert f"({PATH}:" in out
    for other in ("טקסט של ראשון", "טקסט של שני", "S-2.1", "other/"):
        assert other not in out


def test_direct_dependencies_only_in_all_four_forms(repo, capsys):
    code, out, _ = run(repo, PATH, "S-1.1", capsys=capsys)
    assert code == 0
    assert "טקסט של שני." in out and "טקסט של שלישי." in out
    # S-1.2 depends on S-1.3, which is already shown; S-1.3's own dependency is no
    # direct dependency of S-1.1, and the id after a colon is an explanation.
    assert "טקסט של רביעי" not in out
    assert out.count("### S-1.3") == 1


def test_parenthesis_and_colon_forms(repo, capsys):
    _, out, err = run(repo, PATH, "S-1.2", "S-1.3", capsys=capsys)
    assert "טקסט של רביעי." in out
    assert "warning: S-1.9" not in err
    assert "S-5.5" in err and "אזהרה" in out


def test_missing_dependency_warns_and_exits_zero(repo, capsys):
    code, out, err = run(repo, PATH, "S-1.3", capsys=capsys)
    assert code == 0
    assert "warning: S-5.5" in err


def test_heading_inside_a_fence_is_no_boundary(repo, capsys):
    _, out, _ = run(repo, PATH, "S-1.1", capsys=capsys)
    assert "### S-8.8" in out and "טקסט של ראשון." in out


@pytest.mark.parametrize(
    "args",
    [(PATH, "S-9.9"), ("docs/specs/nope.md", "S-1.1")],
)
def test_nothing_to_read_exits_one_without_the_file(repo, capsys, args):
    code, out, err = run(repo, *args, capsys=capsys)
    assert code == 1
    assert out == ""
    assert "nothing to read" in err


def test_unknown_ref_exits_two(repo, capsys):
    code = spec_part.main([PATH, "S-1.1", "--root", str(repo), "--ref", "nope"])
    assert code == 2
    assert "not found" in capsys.readouterr().err


def issue(monkeypatch, body):
    monkeypatch.setattr(gh_rest, "api", lambda path: {"body": body})


def test_issue_number_reads_its_spec_line(repo, capsys, monkeypatch):
    issue(monkeypatch, f"### הקשר / קישורים\nאפיון: {PATH} S-2.1\n")
    code, out, _ = run(repo, "5", "--repo", "a/b", capsys=capsys)
    assert code == 0
    assert "טקסט של חמישי." in out and "טקסט של ראשון" not in out


def test_a_bug_reads_the_line_of_its_plan(repo, capsys, monkeypatch):
    issue(monkeypatch, f"### מה קורה\nx\n\n### Plan\n- **אפיון:** {PATH} S-1.4\n")
    code, out, _ = run(repo, "5", "--repo", "a/b", capsys=capsys)
    assert code == 0 and "טקסט של רביעי." in out


def test_issue_without_a_spec_line_exits_one(repo, capsys, monkeypatch):
    issue(monkeypatch, "### מה רוצים\nx\n")
    code, out, err = run(repo, "5", "--repo", "a/b", capsys=capsys)
    assert code == 1 and out == "" and "no אפיון: line" in err


def test_unreadable_issue_exits_two(repo, capsys, monkeypatch):
    def boom(path):
        sys.exit("HTTP 404")  # what gh_rest really does

    monkeypatch.setattr(gh_rest, "api", boom)
    code, _, err = run(repo, "5", "--repo", "a/b", capsys=capsys)
    assert code == 2 and "cannot read issue #5" in err


def test_contents_alone_and_with_a_chapter(repo, capsys):
    code, out, _ = run(repo, PATH, "--contents", capsys=capsys)
    assert code == 0 and "תוכן העניינים" in out and "טקסט של" not in out
    code, out, _ = run(repo, PATH, "--contents", "--chapter", "1", capsys=capsys)
    assert "טקסט של רביעי." in out and "טקסט של חמישי" not in out
    code, out, err = run(repo, PATH, "--contents", "--chapter", "9", capsys=capsys)
    assert code == 1 and "chapter 9 not found" in err


def test_the_script_runs_from_the_command_line(repo):
    done = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            PATH,
            "S-1.4",
            "--root",
            str(repo),
            "--ref",
            "main",
        ],
        capture_output=True,
        encoding="utf-8",
    )
    assert done.returncode == 0 and "טקסט של רביעי." in done.stdout


def test_a_repeated_id_prints_once_and_a_chapter_keeps_its_title(repo, capsys):
    _, out, _ = run(repo, PATH, "S-1.4", "S-1.4", capsys=capsys)
    assert out.count("טקסט של רביעי.") == 1
    _, out, _ = run(repo, PATH, "--contents", "--chapter", "2", capsys=capsys)
    assert "## פרק 2 · שני" in out


def test_a_comma_list_of_dependencies(tmp_path, capsys):
    spec = SPEC.replace(
        "תלוי ב-S-1.4 (המטרות)", "**תלוי ב-S-1.4, S-2.1.**\nתלוי ב-S-1.4 (המטרות)"
    )
    (tmp_path / "docs/specs").mkdir(parents=True)
    (tmp_path / PATH).write_text(spec, encoding="utf-8")
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "."],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
    ):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True)
    _, out, _ = run(tmp_path, PATH, "S-1.3", capsys=capsys)
    assert "טקסט של חמישי." in out and "טקסט של רביעי." in out
