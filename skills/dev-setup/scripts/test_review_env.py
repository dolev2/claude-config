"""Tests for review_env.py: the secret files of a review worktree (S-4.18)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import review_env

SCRIPT = Path(__file__).with_name("review_env.py")
ROOT_SECRET = "ROOT_KEY=root-value\n"
BACKEND_SECRET = "BACKEND_KEY=backend-value\n"


def run_git(cwd: Path, *args: str) -> None:
    """Runs git in cwd and fails the test when it fails."""
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, Path]:
    """A main folder with ignored `.env` and `backend/.env`, and a fresh worktree."""
    # A space in every path: git gets paths as arguments, never through a shell.
    main = tmp_path / "my repo" / "main"
    (main / "backend").mkdir(parents=True)
    run_git(main, "init", "-q", "-b", "main")
    run_git(main, "config", "user.email", "test@example.com")
    run_git(main, "config", "user.name", "test")
    (main / ".gitignore").write_text(".env\n.env.*\n!.env.example\nnode_modules/\n")
    (main / ".env.example").write_text("ROOT_KEY=\n")
    (main / "backend" / "app.py").write_text("print('app')\n")
    run_git(main, "add", ".")
    run_git(main, "commit", "-q", "-m", "init")
    (main / ".env").write_text(ROOT_SECRET)
    (main / "backend" / ".env").write_text(BACKEND_SECRET)
    (main / "node_modules" / "pkg").mkdir(parents=True)
    (main / "node_modules" / "pkg" / ".env").write_text("VENDOR=1\n")
    worktree = tmp_path / "my repo" / "work tree"
    run_git(main, "worktree", "add", "-q", "-b", "claude/issue-1-x", str(worktree))
    return main, worktree


def test_copy_brings_root_and_subfolder_secrets(repo: tuple[Path, Path]) -> None:
    _, worktree = repo
    report = review_env.copy_secrets(worktree)
    assert report == {"copied": [".env", "backend/.env"], "skipped": []}
    assert (worktree / ".env").read_text() == ROOT_SECRET
    assert (worktree / "backend" / ".env").read_text() == BACKEND_SECRET


def test_copy_skips_files_inside_ignored_folders(repo: tuple[Path, Path]) -> None:
    _, worktree = repo
    review_env.copy_secrets(worktree)
    assert not (worktree / "node_modules").exists()


def test_copy_never_overwrites_a_worktree_file(repo: tuple[Path, Path]) -> None:
    _, worktree = repo
    (worktree / ".env").write_text("OWN=1\n")
    report = review_env.copy_secrets(worktree)
    assert report["copied"] == ["backend/.env"]
    assert (worktree / ".env").read_text() == "OWN=1\n"


def test_copy_skips_a_file_the_worktree_does_not_ignore(
    repo: tuple[Path, Path],
) -> None:
    main, worktree = repo
    # The branch stopped ignoring backend/.env, so a commit there could take it.
    (worktree / ".gitignore").write_text("/.env\n")
    report = review_env.copy_secrets(worktree)
    assert report["copied"] == [".env"]
    assert [item["path"] for item in report["skipped"]] == ["backend/.env"]
    assert report["skipped"][0]["reason"]
    assert not (worktree / "backend" / ".env").exists()


def test_copy_without_secrets_in_main_copies_nothing(repo: tuple[Path, Path]) -> None:
    main, worktree = repo
    (main / ".env").unlink()
    (main / "backend" / ".env").unlink()
    assert review_env.copy_secrets(worktree) == {"copied": [], "skipped": []}


def test_copy_in_the_main_folder_does_nothing(repo: tuple[Path, Path]) -> None:
    main, _ = repo
    assert review_env.copy_secrets(main) == {"copied": [], "skipped": []}
    assert (main / ".env").read_text() == ROOT_SECRET


def test_remove_deletes_copies_and_keeps_other_files(repo: tuple[Path, Path]) -> None:
    main, worktree = repo
    (worktree / ".env.local").write_text("OWN=1\n")
    copied = review_env.copy_secrets(worktree)["copied"]
    removed = review_env.remove_secrets(worktree, copied + ["missing/.env"])
    assert removed == [".env", "backend/.env"]
    assert not (worktree / ".env").exists()
    assert not (worktree / "backend" / ".env").exists()
    assert (worktree / ".env.local").read_text() == "OWN=1\n"
    assert (main / ".env").read_text() == ROOT_SECRET


@pytest.mark.parametrize("path", ["../main/.env", "backend/app.py", ".gitignore"])
def test_remove_refuses_paths_outside_the_family_or_worktree(
    repo: tuple[Path, Path], path: str
) -> None:
    main, worktree = repo
    with pytest.raises(review_env.InputError):
        review_env.remove_secrets(worktree, [path])
    assert (main / ".env").exists()
    assert (worktree / ".gitignore").exists()


def test_remove_on_a_deleted_worktree_does_nothing(tmp_path: Path) -> None:
    # A stale registry can outlive its worktree; stopping it must still succeed.
    result = run_script("remove", str(tmp_path / "gone"), ".env")
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"removed": []}


def run_script(*args: str) -> subprocess.CompletedProcess:
    """Runs review_env.py as a process."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True
    )


def test_script_prints_paths_and_never_contents(repo: tuple[Path, Path]) -> None:
    _, worktree = repo
    result = run_script("copy", str(worktree))
    assert result.returncode == 0
    assert json.loads(result.stdout)["copied"] == [".env", "backend/.env"]
    assert "root-value" not in result.stdout + result.stderr
    assert "backend-value" not in result.stdout + result.stderr
    removed = run_script("remove", str(worktree), ".env", "backend/.env")
    assert removed.returncode == 0
    assert json.loads(removed.stdout) == {"removed": [".env", "backend/.env"]}


@pytest.mark.parametrize(
    "args", [["copy"], ["list", "."], ["copy", "NOT_A_GIT_DIR"]], ids=str
)
def test_script_bad_input_exits_2(tmp_path: Path, args: list[str]) -> None:
    args = [str(tmp_path) if arg == "NOT_A_GIT_DIR" else arg for arg in args]
    assert run_script(*args).returncode == 2
