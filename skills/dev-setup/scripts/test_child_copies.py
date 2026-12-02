"""child_copies.py: the local children's working copies, and removing the done ones."""

import json
import shutil
import subprocess
import sys

import child_copies
import pytest
from child_copies import child_of, main, parse_worktrees


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repo named `proj` with a local `origin`, run from its main folder."""
    origin = tmp_path / "origin.git"
    git("init", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    main_folder = tmp_path / "proj"
    git("clone", str(origin), str(main_folder), cwd=tmp_path)
    git("config", "user.email", "t@t", cwd=main_folder)
    git("config", "user.name", "t", cwd=main_folder)
    git("commit", "--allow-empty", "-m", "start", cwd=main_folder)
    git("push", "origin", "main", cwd=main_folder)
    monkeypatch.chdir(main_folder)
    return main_folder


@pytest.fixture
def states(monkeypatch):
    """Issue states by number, served through a mock of gh_rest's api."""
    by_number = {}

    def fake_api(path):
        state = by_number[int(path.rsplit("/", 1)[1])]
        reason = {"closed": "completed", "not_planned": "not_planned"}.get(state)
        return {"state": "closed" if reason else state, "state_reason": reason}

    monkeypatch.setattr(child_copies, "api", fake_api)
    return by_number


def add_copy(repo, folder, branch=None):
    path = repo.parent / "worktrees" / folder
    args = ["-b", branch] if branch else ["--detach"]
    git("worktree", "add", *args, str(path), "origin/main", cwd=repo)
    return path


def listed(capsys, *argv):
    assert main(["--repo", "dolev2/proj", *argv]) == 0
    return {copy["issue"]: copy for copy in json.loads(capsys.readouterr().out)}


def test_parse_worktrees():
    porcelain = (
        "worktree /a\nHEAD 1\nbranch refs/heads/main\n\nworktree /b\nHEAD 2\ndetached\n"
    )
    assert parse_worktrees(porcelain) == [
        {"path": "/a", "branch": "main"},
        {"path": "/b", "branch": None},
    ]


@pytest.mark.parametrize(
    ("path", "branch", "expected"),
    [
        ("/w/proj-issue-7", None, ("issue", 7)),
        ("/w/proj-spec-12", None, ("spec", 12)),
        ("/w/anything", "claude/issue-9-fix-it", ("issue", 9)),
        ("/w/other-issue-7", None, None),
        ("/w/mine", "feature/x", None),
    ],
)
def test_child_of(path, branch, expected):
    assert child_of({"path": path, "branch": branch}, "proj") == expected


def test_lists_children_by_folder_and_branch_and_skips_others(repo, states, capsys):
    states.update({3: "open", 4: "open", 5: "open"})
    add_copy(repo, "proj-issue-3")
    add_copy(repo, "proj-spec-4")
    add_copy(repo, "elsewhere", branch="claude/issue-5-thing")
    add_copy(repo, "dolev-own", branch="feature/x")
    copies = listed(capsys)
    assert set(copies) == {3, 4, 5}
    assert copies[3]["kind"] == "issue" and copies[3]["branch"] is None
    assert copies[4]["kind"] == "spec"
    assert copies[5]["branch"] == "claude/issue-5-thing"
    assert not any(copy["dirty"] for copy in copies.values())
    assert "removed" not in copies[3]


def test_removes_a_closed_clean_copy_and_its_local_branch(repo, states, capsys):
    states[3] = "closed"
    path = add_copy(repo, "proj-issue-3", branch="claude/issue-3-done")
    copy = listed(capsys, "--remove")[3]
    assert copy["removed"] and copy["branch_deleted"]
    assert not path.exists()
    branches = subprocess.run(
        ["git", "branch", "--list", "claude/issue-3-done"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert branches.strip() == ""


def test_a_branch_still_on_the_remote_stays(repo, states, capsys):
    states[3] = "closed"
    add_copy(repo, "proj-issue-3", branch="claude/issue-3-done")
    git("push", "origin", "claude/issue-3-done", cwd=repo)
    copy = listed(capsys, "--remove")[3]
    assert copy["removed"] and not copy["branch_deleted"]


def test_a_not_planned_issue_keeps_its_unpushed_branch(repo, states, capsys):
    states[3] = "not_planned"
    path = add_copy(repo, "proj-issue-3", branch="claude/issue-3-dropped")
    git("commit", "--allow-empty", "-m", "unpushed", cwd=path)
    copy = listed(capsys, "--remove")[3]
    assert copy["removed"] and not copy["branch_deleted"]
    kept = subprocess.run(
        ["git", "branch", "--list", "claude/issue-3-dropped"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert kept.strip()


def test_a_dirty_copy_is_not_removed(repo, states, capsys):
    states[3] = "closed"
    path = add_copy(repo, "proj-issue-3")
    (path / "work.txt").write_text("unsaved", encoding="utf-8")
    copy = listed(capsys, "--remove")[3]
    assert copy["dirty"] and not copy["removed"]
    assert path.exists()


def test_an_open_issue_is_not_removed(repo, states, capsys):
    states[3] = "open"
    path = add_copy(repo, "proj-issue-3")
    copy = listed(capsys, "--remove")[3]
    assert not copy["removed"]
    assert path.exists()


def test_a_copy_deleted_by_hand_drops_out(repo, states, capsys):
    states[3] = "open"
    shutil.rmtree(add_copy(repo, "proj-issue-3"))
    assert listed(capsys) == {}


def test_outside_a_git_repo_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["--repo", "dolev2/proj"]) == 2
    assert "Not inside a git repo" in capsys.readouterr().err


def test_runs_as_a_script(repo, states):
    script = child_copies.__file__
    done = subprocess.run(
        [sys.executable, script, "--repo", "dolev2/proj"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0
    assert json.loads(done.stdout) == []
