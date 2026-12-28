"""windows_tools.py: the gh.exe the tests run on Windows, checked on any system."""

import json
import subprocess
import sys
import zipfile

import pytest
import windows_tools

LAUNCHER = b"MZ fake launcher"


@pytest.fixture
def fake_launcher(monkeypatch):
    monkeypatch.setattr(windows_tools, "launcher", lambda: LAUNCHER)


def test_the_exe_is_the_launcher_a_shebang_and_a_zip(fake_launcher, tmp_path):
    exe = windows_tools.add_gh_exe(
        tmp_path, windows_tools.EVALS / "fake_gh.py", r"C:\Program Files\python.exe"
    )
    head = LAUNCHER + b'#!"C:\\Program Files\\python.exe"\nPK'
    assert exe.read_bytes().startswith(head)
    with zipfile.ZipFile(exe) as zipped:
        assert zipped.namelist() == ["__main__.py"]


def test_the_exe_answers_from_the_state_and_keeps_the_exit_code(
    fake_launcher, tmp_path
):
    issue = {"title": "ברכה", "labels": [], "body": ""}
    state = {"repo": "acme/demo", "issues": {"12": issue}, "pulls": {}}
    (tmp_path / "state.json").write_text(json.dumps(state), encoding="utf-8")
    exe = windows_tools.add_gh_exe(tmp_path, windows_tools.EVALS / "fake_gh.py")
    env = {"FAKE_GH_STATE": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}

    env = windows_tools.windows_env(tmp_path) | env | {"PYTHONIOENCODING": "cp1252"}

    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(exe), *args], capture_output=True, env=env
        )

    answered = run("issue", "view", "12", "--json", "title")
    refused = run("no-such-command")

    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout.decode("utf-8")) == {"title": "ברכה"}
    assert refused.returncode == 1, refused.stderr
    calls = (tmp_path / "calls.jsonl").read_text(encoding="utf-8")
    assert "no-such-command" in calls


def test_a_pip_with_no_launcher_skips_and_names_it(monkeypatch):
    monkeypatch.setattr(windows_tools.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(pytest.skip.Exception, match="distlib/t64"):
        windows_tools.launcher()


def test_the_python3_for_scaffold_runs_this_python(fake_launcher, tmp_path):
    (tmp_path / "bin").mkdir()
    windows_tools.add_tools(tmp_path / "bin")
    shim = (tmp_path / "bin" / "python3").read_bytes()
    assert shim.startswith(b"#!/bin/sh\nexec ")
    assert b"\r" not in shim
    assert (tmp_path / "bin" / "gh.exe").is_file()
