"""Tests for review_app.py: one review-app record per branch (S-4.24)."""

import json
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import review_app

SCRIPT = Path(__file__).with_name("review_app.py")
ONE = "claude/issue-1-x"
TWO = "claude/issue-2-y"
SECRET = "KEY=secret-value\n"
LISTENER = (
    "import socket, sys, time\n"
    "s = socket.socket(); s.bind(('127.0.0.1', int(sys.argv[1]))); s.listen(5)\n"
    "print(s.getsockname()[1], flush=True)\n"
    "time.sleep(120)\n"
)


class App:
    """A small real process that listens on a port, standing in for a review app."""

    def __init__(self, port: int = 0) -> None:
        self.process = subprocess.Popen(
            [sys.executable, "-c", LISTENER, str(port)],
            stdout=subprocess.PIPE,
            text=True,
        )
        self.port = int(self.process.stdout.readline())
        self.pid = self.process.pid

    def alive(self) -> bool:
        return self.process.poll() is None

    def end(self) -> None:
        self.process.kill()
        self.process.wait()
        self.process.stdout.close()


@pytest.fixture
def start() -> Iterator:
    apps: list[App] = []

    def make(port: int = 0) -> App:
        apps.append(App(port))
        return apps[-1]

    yield make
    for app in apps:
        app.end()


def run_git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


@pytest.fixture
def trees(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """A repo with two worktrees, each with an ignored `.env`."""
    main = tmp_path / "my repo" / "main"
    main.mkdir(parents=True)
    run_git(main, "init", "-q", "-b", "main")
    run_git(main, "config", "user.email", "test@example.com")
    run_git(main, "config", "user.name", "test")
    (main / ".gitignore").write_text(".env\n")
    run_git(main, "add", ".")
    run_git(main, "commit", "-q", "-m", "init")
    found = {}
    for number, branch in enumerate((ONE, TWO)):
        worktree = tmp_path / "my repo" / f"tree {number}"
        run_git(main, "worktree", "add", "-q", "-b", branch, str(worktree))
        (worktree / ".env").write_text(SECRET)
        found[branch] = worktree
    monkeypatch.chdir(main)
    return found


def register(worktree: Path, app: App) -> dict:
    url = f"http://localhost:{app.port}"
    return review_app.register(worktree, [app.port], [app.pid], url, [".env"])


def live_branches() -> list[str]:
    return sorted(entry["branch"] for entry in review_app.clean()["live"])


def test_two_branches_registered_at_once_are_both_live(trees, start) -> None:
    apps = {branch: start() for branch in trees}
    with ThreadPoolExecutor() as pool:
        list(pool.map(lambda branch: register(trees[branch], apps[branch]), trees))
    assert live_branches() == [ONE, TWO]


def test_stop_touches_only_its_branch(trees, start) -> None:
    one, two = start(), start()
    register(trees[ONE], one)
    register(trees[TWO], two)
    code, report = review_app.stop(ONE)
    assert (code, report["stopped"]) == (0, ONE)
    assert report["removed_env_files"] == [".env"]
    one.process.wait(timeout=10)
    assert not (trees[ONE] / ".env").exists()
    assert two.alive() and (trees[TWO] / ".env").read_text() == SECRET
    assert live_branches() == [TWO]


def test_stop_without_a_record_changes_nothing(trees, start) -> None:
    app = start()
    register(trees[TWO], app)
    code, report = review_app.stop(ONE)
    assert (code, report["stopped"]) == (0, None)
    assert app.alive() and (trees[ONE] / ".env").exists()


def test_clean_removes_only_the_dead_record_and_its_secrets(trees, start) -> None:
    dead, live = start(), start()
    register(trees[ONE], dead)
    register(trees[TWO], live)
    dead.end()
    report = review_app.clean()
    assert report["removed"] == [ONE] and report["errors"] == []
    assert not (trees[ONE] / ".env").exists()
    assert (trees[TWO] / ".env").exists()
    assert [entry["branch"] for entry in report["live"]] == [TWO]


def test_a_busy_port_does_not_keep_a_dead_record(trees, start) -> None:
    first = start()
    register(trees[ONE], first)
    first.end()
    other = start(first.port)
    assert review_app.clean()["removed"] == [ONE]
    assert other.alive()


def test_a_reused_pid_is_stale_and_is_not_killed(trees, start) -> None:
    app = start()
    register(trees[ONE], app)
    path = review_app.record_path(ONE)
    record = json.loads(path.read_text(encoding="utf-8"))
    record["pids"][0]["started"] = "another start"
    path.write_text(json.dumps(record), encoding="utf-8")
    assert review_app.stop(ONE)[0] == 0
    assert app.alive() and not path.exists()


def test_a_deleted_worktree_is_cleaned_without_an_error(trees, start) -> None:
    app = start()
    register(trees[ONE], app)
    app.end()
    run_git(Path.cwd(), "worktree", "remove", "--force", str(trees[ONE]))
    report = review_app.clean()
    assert report["removed"] == [ONE] and report["errors"] == []


def test_register_refuses_the_pid_of_another_live_app(trees, start) -> None:
    app = start()
    register(trees[ONE], app)
    with pytest.raises(review_app.PidTakenError):
        register(trees[TWO], app)
    assert not review_app.record_path(TWO).exists()


def write_old_file(worktree: Path, app: App) -> Path:
    record = {
        "branch": ONE,
        "worktree": str(worktree),
        "ports": [app.port],
        "pids": [app.pid],
        "url": f"http://localhost:{app.port}",
        "env_files": [".env"],
    }
    path = review_app.common_dir() / review_app.LEGACY_FILE
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_the_old_single_file_stays_while_its_app_runs(trees, start) -> None:
    path = write_old_file(trees[ONE], start())
    assert live_branches() == [ONE]
    assert path.exists() and (trees[ONE] / ".env").exists()


def test_the_old_single_file_is_cleaned_when_its_app_is_gone(trees, start) -> None:
    app = start()
    path = write_old_file(trees[ONE], app)
    app.end()
    assert review_app.clean()["removed"] == [ONE]
    assert not path.exists() and not (trees[ONE] / ".env").exists()


def command(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_the_command_line_registers_and_stops(trees, start) -> None:
    app = start()
    added = command(
        "register",
        *("--worktree", str(trees[ONE]), "--url", "http://localhost"),
        *("--ports", str(app.port), "--pids", str(app.pid), "--env-files", ".env"),
    )
    assert added.returncode == 0, added.stderr
    stopped = command("stop", ONE)
    assert stopped.returncode == 0, stopped.stderr
    assert json.loads(stopped.stdout)["stopped"] == ONE
    assert "secret-value" not in added.stdout + stopped.stdout
    app.process.wait(timeout=10)


@pytest.mark.parametrize(
    "extra",
    [
        ["--ports", "0", "--pids", "99"],
        ["--ports", "80", "--pids", "1"],
        ["--ports", "80", "--pids", "99", "--env-files", "../outside/.env"],
    ],
)
def test_bad_input_exits_2_and_writes_nothing(trees, extra) -> None:
    result = command(
        "register", "--worktree", str(trees[ONE]), "--url", "http://x", *extra
    )
    assert result.returncode == 2
    assert not review_app.record_path(ONE).exists()


@pytest.mark.parametrize("inside_main", [True, False])
def test_a_leftover_folder_loses_the_record_and_no_other_secret(
    trees, start, inside_main
) -> None:
    main = Path.cwd()
    (main / ".env").write_text(SECRET)
    app = start()
    register(trees[ONE], app)
    app.end()
    run_git(main, "worktree", "remove", "--force", str(trees[ONE]))
    leftover = main / "leftover" if inside_main else trees[ONE]
    leftover.mkdir()
    path = review_app.record_path(ONE)
    record = json.loads(path.read_text(encoding="utf-8"))
    record["worktree"] = str(leftover)
    path.write_text(json.dumps(record), encoding="utf-8")
    assert review_app.clean()["removed"] == [ONE]
    assert (main / ".env").read_text() == SECRET


@pytest.mark.parametrize("ports", [["5173"], [70000]])
def test_a_malformed_record_does_not_break_the_others(trees, start, ports) -> None:
    old = review_app.common_dir() / review_app.LEGACY_FILE
    old.write_text(json.dumps({"branch": "old", "ports": ports, "pids": [99]}))
    app = start()
    register(trees[TWO], app)
    report = review_app.clean()
    assert [entry["branch"] for entry in report["live"]] == [TWO]
    assert [error["file"] for error in report["errors"]] == [old.name]
    assert review_app.stop(TWO)[0] == 0


def test_stop_ends_the_child_processes_too(trees, start) -> None:
    child = [sys.executable, "-c", "import time; time.sleep(120)"]
    code = (
        "import subprocess, time\n"
        f"p = subprocess.Popen({child!r})\n"
        "print(p.pid, flush=True)\n"
        "time.sleep(120)\n"
    )
    parent = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True
    )
    try:
        child_pid = int(parent.stdout.readline())
        url = "http://localhost:80"
        review_app.register(trees[ONE], [80], [parent.pid], url, [])
        assert review_app.stop(ONE)[0] == 0
        parent.wait(timeout=10)
        # A killed child stays a zombie until reaped, and a zombie has no start time.
        assert review_app.start_time(child_pid) is None
    finally:
        parent.kill()
        parent.wait()
        parent.stdout.close()


def test_a_process_that_survives_keeps_the_record(
    trees, start, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = start()
    register(trees[ONE], app)
    monkeypatch.setattr(review_app, "stop_processes", lambda pids: pids)
    code, report = review_app.stop(ONE)
    assert code == 1 and report["errors"]
    assert review_app.record_path(ONE).exists() and (trees[ONE] / ".env").exists()


def test_stop_ends_the_app_of_the_old_single_file(trees, start) -> None:
    app = start()
    path = write_old_file(trees[ONE], app)
    assert review_app.stop(ONE)[0] == 0
    app.process.wait(timeout=10)
    assert not path.exists() and not (trees[ONE] / ".env").exists()
