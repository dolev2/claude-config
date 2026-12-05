"""toc_rebase.py: a rebase whose only conflicts are in a spec TOC finishes (S-4.23)."""

import subprocess
import sys
from pathlib import Path

import pytest
import spec_toc
import toc_rebase

SCRIPT = Path(__file__).with_name("toc_rebase.py")
REPO = "o/r"
SPEC = "docs/specs/r.md"

TOC_CONFLICT = """# Spec

<!-- toc -->
<<<<<<< HEAD
- [A](#a) · גמור
=======
- [A](#a) · פתוח
>>>>>>> 1234567 (branch)
<!-- /toc -->

## A
"""


def test_a_block_wholly_inside_the_toc_holds():
    assert toc_rebase.only_in_toc(TOC_CONFLICT)


def test_a_block_in_the_body_does_not_hold():
    body = TOC_CONFLICT + "<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> 1 (x)\n"
    assert not toc_rebase.only_in_toc(body)


def test_a_block_that_crosses_a_marker_does_not_hold():
    crossing = TOC_CONFLICT.replace(
        ">>>>>>> 1234567 (branch)\n<!-- /toc -->",
        "<!-- /toc -->\n>>>>>>> 1234567 (branch)",
    )
    assert not toc_rebase.only_in_toc(crossing)


@pytest.mark.parametrize(
    "text",
    [
        "# no markers\n<<<<<<< HEAD\na\n=======\nb\n>>>>>>> 1 (x)\n",
        "<!-- toc -->\n<!-- /toc -->\n",  # no conflict at all
        "<!-- toc -->\n<<<<<<< HEAD\na\n=======\nb\n<!-- /toc -->\n",  # never closes
    ],
)
def test_no_markers_no_block_or_a_broken_block_does_not_hold(text):
    assert not toc_rebase.only_in_toc(text)


def test_take_ours_keeps_the_first_side_and_drops_the_base():
    diff3 = TOC_CONFLICT.replace("=======", "||||||| base\n- [A](#a)\n=======")
    for text in (TOC_CONFLICT, diff3):
        kept = toc_rebase.take_ours(text)
        assert "- [A](#a) · גמור\n" in kept
        assert "פתוח" not in kept and "<<<<<<<" not in kept and "|||" not in kept


@pytest.mark.parametrize(
    ("path", "is_spec"),
    [
        ("docs/specs/r.md", True),
        ("docs/specs/README.md", False),
        ("docs/specs/old/r.md", False),
        ("docs/r.md", False),
        ("docs/specs/r.txt", False),
    ],
)
def test_only_a_spec_file_counts(path, is_spec):
    assert toc_rebase.is_spec_path(path) is is_spec


# --- runs against a real rebase in a temporary repo ---


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, encoding="utf-8"
    )
    return done.stdout


def part(number: int, issue: int, done: bool) -> str:
    status = f"Done (#{issue})" if done else f"פתוח (#{issue})"
    return f"### S-1.{number} · Part {number}\n**מצב:** {status}\n\nBody {number}.\n\n"


def spec(done: set[int] = frozenset(), extra: str = "", tail: str = "") -> str:
    """A spec of four parts, `done` of them Done, with its TOC written."""
    text = "# Spec\n\nOpening.\n\n## Chapter one\n\n"
    text += "".join(part(n, 10 + n, n in done) for n in range(1, 5))
    text += extra + "## Chapter two\n\n### S-2.1 · Last\n**מצב:** פתוח (#30)\n\n"
    return spec_toc.write(text + tail, REPO)


def commit(repo: Path, files: dict[str, str], message: str) -> None:
    for path, text in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path):
    """A repo whose `main` and `branch` start from one spec and `other.txt`."""
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    commit(tmp_path, {SPEC: spec(), "other.txt": "one\n"}, "base")
    git(tmp_path, "branch", "branch")
    return tmp_path


def rebase(repo: Path, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Rebase `branch` onto `main`, which stops on a conflict, then run the script."""
    git(repo, "checkout", "-q", "branch")
    stopped = subprocess.run(["git", "rebase", "main"], cwd=repo, capture_output=True)
    assert stopped.returncode != 0, "the rebase was meant to stop on a conflict"
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", REPO],
        cwd=cwd or repo,
        capture_output=True,
        encoding="utf-8",
    )


def in_rebase(repo: Path) -> bool:
    git_dir = repo / ".git"
    return (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()


def test_a_toc_only_conflict_in_two_commits_finishes(repo):
    git(repo, "checkout", "-q", "main")
    commit(repo, {SPEC: spec({1, 3})}, "main: S-1.1 and S-1.3 done")
    git(repo, "checkout", "-q", "branch")
    commit(repo, {SPEC: spec({2})}, "branch: S-1.2 done")
    commit(repo, {SPEC: spec({2, 4})}, "branch: S-1.4 done")

    done = rebase(repo)

    assert done.returncode == 0, done.stdout + done.stderr
    assert "2 commits" in done.stdout
    assert not in_rebase(repo)
    assert git(repo, "rev-parse", "branch~2") == git(repo, "rev-parse", "main")
    text = (repo / SPEC).read_text(encoding="utf-8")
    assert text == spec({1, 2, 3, 4})
    assert "<<<<<<<" not in text


def test_a_toc_only_conflict_finishes_when_run_from_a_subfolder(repo):
    git(repo, "checkout", "-q", "main")
    commit(repo, {SPEC: spec({1})}, "main")
    git(repo, "checkout", "-q", "branch")
    commit(repo, {SPEC: spec({2})}, "branch")

    done = rebase(repo, cwd=repo / "docs")

    assert done.returncode == 0, done.stdout + done.stderr
    assert "1 commit had" in done.stdout
    assert (repo / SPEC).read_text(encoding="utf-8") == spec({1, 2})


def test_a_later_body_conflict_aborts_even_after_a_toc_only_one(repo):
    git(repo, "checkout", "-q", "main")
    commit(repo, {SPEC: spec({1}).replace("Body 4.", "Main body.")}, "main")
    git(repo, "checkout", "-q", "branch")
    commit(repo, {SPEC: spec({2})}, "branch: TOC only")
    commit(repo, {SPEC: spec({2}).replace("Body 4.", "Branch body.")}, "branch: body")
    before = git(repo, "rev-parse", "branch")

    done = rebase(repo)

    assert done.returncode == 1
    assert not in_rebase(repo)
    assert git(repo, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("path", ["docs/guide.md", "docs/specs/README.md"])
def test_a_toc_conflict_outside_a_spec_file_aborts(repo, path):
    toc = "<!-- toc -->\n- {}\n<!-- /toc -->\n"
    commit(repo, {path: toc.format("base")}, "base guide")
    git(repo, "branch", "-f", "branch")
    git(repo, "checkout", "-q", "main")
    commit(repo, {path: toc.format("main")}, "main")
    git(repo, "checkout", "-q", "branch")
    commit(repo, {path: toc.format("branch")}, "branch")

    done = rebase(repo)

    assert done.returncode == 1
    assert path in done.stdout
    assert not in_rebase(repo)


def test_a_conflict_in_the_body_aborts_the_whole_rebase(repo):
    git(repo, "checkout", "-q", "main")
    commit(repo, {SPEC: spec({1}).replace("Body 2.", "Main body.")}, "main")
    git(repo, "checkout", "-q", "branch")
    commit(repo, {SPEC: spec({2}).replace("Body 2.", "Branch body.")}, "branch")
    before = git(repo, "rev-parse", "branch")

    done = rebase(repo)

    assert done.returncode == 1
    assert SPEC in done.stdout
    assert not in_rebase(repo)
    assert git(repo, "rev-parse", "HEAD") == before


def test_a_conflict_in_another_file_aborts(repo):
    git(repo, "checkout", "-q", "main")
    commit(repo, {SPEC: spec({1}), "other.txt": "main\n"}, "main")
    git(repo, "checkout", "-q", "branch")
    commit(repo, {SPEC: spec({2}), "other.txt": "branch\n"}, "branch")
    before = git(repo, "rev-parse", "branch")

    done = rebase(repo)

    assert done.returncode == 1
    assert "other.txt" in done.stdout
    assert not in_rebase(repo)
    assert git(repo, "rev-parse", "HEAD") == before


def test_a_failing_spec_check_after_the_rewrite_aborts(repo):
    # Both sides add a part S-1.5, far apart in the body: only the TOC conflicts,
    # and the merged file has a duplicate id.
    added = "### S-1.5 · Added\n**מצב:** פתוח (#40)\n\n"
    git(repo, "checkout", "-q", "main")
    commit(repo, {SPEC: spec({1}, extra=added)}, "main")
    git(repo, "checkout", "-q", "branch")
    commit(repo, {SPEC: spec({2}, tail=added.replace("Added", "Twin"))}, "branch")
    before = git(repo, "rev-parse", "branch")

    done = rebase(repo)

    assert done.returncode == 2, done.stdout + done.stderr
    assert "S-1.5" in done.stdout
    assert not in_rebase(repo)
    assert git(repo, "rev-parse", "HEAD") == before


def test_no_rebase_in_progress_exits_1(repo):
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", REPO],
        cwd=repo,
        capture_output=True,
        encoding="utf-8",
    )
    assert done.returncode == 1
    assert "no rebase" in done.stdout
