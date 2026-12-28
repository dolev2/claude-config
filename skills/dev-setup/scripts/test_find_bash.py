"""find_bash.py: the bash the tests run, never a WSL one (S-4.25)."""

import subprocess
from pathlib import Path

import find_bash
import pytest

WSL_NO_DISTRO = (1, b"")
WSL_DISTRO = (0, b"Linux\n")
GIT = (0, b"MINGW64_NT-10.0-22631\n")


def bash_in(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "bash.exe").write_bytes(b"")
    return str(folder / "bash.exe")


@pytest.fixture
def windows(monkeypatch, tmp_path):
    """A Windows with a WSL bash on PATH and Git's bash off it, as in PowerShell."""
    wsl = bash_in(tmp_path / "System32")
    git_bash = bash_in(tmp_path / "Git" / "bin")
    git = str(tmp_path / "Git" / "cmd" / "git.exe")
    monkeypatch.setattr(find_bash.sys, "platform", "win32")
    monkeypatch.setenv("PATH", str(tmp_path / "System32"))
    monkeypatch.setattr(find_bash.shutil, "which", lambda name: git)
    answers = {wsl: WSL_NO_DISTRO, git_bash: GIT}

    def run(argv, **kwargs):
        code, out = answers[argv[0]]
        return subprocess.CompletedProcess(argv, code, out, b"")

    monkeypatch.setattr(find_bash.subprocess, "run", run)
    return answers, wsl, git_bash


@pytest.mark.parametrize("wsl_answer", [WSL_NO_DISTRO, WSL_DISTRO])
def test_git_bash_wins_over_a_wsl_bash_before_it(windows, wsl_answer):
    answers, wsl, git_bash = windows
    answers[wsl] = wsl_answer
    assert find_bash.working_bash() == git_bash


def test_none_when_no_bash_answers_as_a_windows_one(windows):
    answers, _, git_bash = windows
    answers[git_bash] = WSL_NO_DISTRO
    assert find_bash.working_bash() is None


def test_a_bash_that_cannot_start_does_not_count(monkeypatch):
    def broken(argv, **kwargs):
        raise OSError("no")

    monkeypatch.setattr(find_bash.subprocess, "run", broken)
    assert not find_bash.is_windows_bash("bash.exe")


def test_outside_windows_it_is_the_bash_on_path(monkeypatch):
    monkeypatch.setattr(find_bash.sys, "platform", "linux")
    monkeypatch.setattr(find_bash.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert find_bash.working_bash() == "/usr/bin/bash"
