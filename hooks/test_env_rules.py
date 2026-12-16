"""env_rules.py: the session gets the environment file that fits it, and only that."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "env_rules.py"
spec = importlib.util.spec_from_file_location("env_rules", SCRIPT)
env_rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(env_rules)


def make_env(tmp_path: Path) -> Path:
    (tmp_path / "cloud.md").write_text("ענן", encoding="utf-8")
    (tmp_path / "windows.md").write_text("מחשב", encoding="utf-8")
    return tmp_path


def test_cloud_session_prints_the_cloud_file(tmp_path, monkeypatch, capfdbinary):
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    assert env_rules.main(make_env(tmp_path)) == 0
    assert capfdbinary.readouterr().out.decode("utf-8") == "ענן"


def test_desktop_session_prints_the_windows_file(tmp_path, monkeypatch, capfdbinary):
    monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)
    assert env_rules.main(make_env(tmp_path)) == 0
    assert capfdbinary.readouterr().out.decode("utf-8") == "מחשב"


def test_missing_file_is_silent_and_exit_0(tmp_path, monkeypatch, capfdbinary):
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    assert env_rules.main(tmp_path) == 0
    assert capfdbinary.readouterr().out == b""


def test_the_repo_files_exist():
    assert (env_rules.ENV_DIR / "cloud.md").is_file()
    assert (env_rules.ENV_DIR / "windows.md").is_file()
