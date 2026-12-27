"""The fake session tools (fake_sessions.py): state is read, calls are logged."""

import json
import subprocess
import sys
from pathlib import Path

import fake_sessions
import pytest

CHILD = {
    "id": "session_child1",
    "title": "claude-config: claude/issue-12-empty-name",
    "tags": ["claude-config:orchestrated", "repo:acme/demo", "issue:12"],
    "archived": False,
    "status_bucket": "SESSION_STATUS_BUCKET_WORKING",
    "session_status": "SESSION_STATUS_RUNNING",
    "external_metadata": {"pending_actions": []},
}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A state folder with one active child and the orchestrator's own session."""
    state = {
        "self_id": "session_self",
        "sessions": [CHILD, {**CHILD, "id": "session_self"}],
    }
    (tmp_path / "sessions.json").write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("FAKE_SESSIONS_STATE", str(tmp_path))
    return tmp_path


def calls(folder: Path) -> list[dict]:
    lines = (folder / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def answer(result: dict) -> dict:
    return json.loads(result["content"][0]["text"])


def test_a_seeded_session_is_read(folder):
    result = fake_sessions.tool_result("get_session", {"session_id": "session_child1"})
    assert answer(result)["tags"] == CHILD["tags"]
    assert not result["isError"]


def test_get_session_without_an_id_is_the_callers_own(folder):
    result = fake_sessions.tool_result("get_session", {})
    assert answer(result)["id"] == "session_self"


def test_list_sessions_returns_all_and_no_more_pages(folder):
    result = answer(fake_sessions.tool_result("list_sessions", {"mine": True}))
    assert [s["id"] for s in result["sessions"]] == ["session_child1", "session_self"]
    assert result["has_more"] is False


def test_create_session_adds_a_working_session_and_is_a_write(folder):
    args = {"title": "t", "tags": ["issue:13"], "prompt": "תחקור את #13"}
    created = answer(fake_sessions.tool_result("create_session", args))
    assert created["status_bucket"] == "SESSION_STATUS_BUCKET_WORKING"
    state = json.loads((folder / "sessions.json").read_text(encoding="utf-8"))
    assert created["id"] in [s["id"] for s in state["sessions"]]
    assert calls(folder)[-1] == {"tool": "create_session", "args": args, "write": True}


def test_archive_session_marks_it_archived(folder):
    fake_sessions.tool_result("archive_session", {"session_id": "session_child1"})
    state = json.loads((folder / "sessions.json").read_text(encoding="utf-8"))
    assert state["sessions"][0]["archived"] is True
    assert calls(folder)[-1]["write"] is True


def test_a_read_is_not_a_write(folder):
    fake_sessions.tool_result("list_sessions", {})
    assert calls(folder)[-1]["write"] is False


def test_an_unknown_session_is_an_error_and_still_logged(folder):
    result = fake_sessions.tool_result("archive_session", {"session_id": "nope"})
    assert result["isError"]
    assert calls(folder)[-1]["write"] is True
    assert "error" in calls(folder)[-1]


def test_the_server_answers_the_protocol_over_stdio(folder):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "list_sessions", "arguments": {}},
        },
    ]
    run = subprocess.run(
        [sys.executable, str(Path(fake_sessions.__file__))],
        input="\n".join(json.dumps(m) for m in messages),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    replies = [json.loads(line) for line in run.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3]
    names = {tool["name"] for tool in replies[1]["result"]["tools"]}
    assert {"create_session", "list_sessions", "archive_session"} <= names


def test_merge_pull_request_goes_to_the_fake_gh_and_is_a_write(folder, monkeypatch):
    seen = []

    def fake_run(command, **_):
        seen.append(command)
        return subprocess.CompletedProcess(
            command, 0, stdout='{"merged": true}', stderr=""
        )

    monkeypatch.setattr(fake_sessions.subprocess, "run", fake_run)
    args = {"owner": "acme", "repo": "demo", "pullNumber": 13, "expectedHeadSha": "abc"}
    result = fake_sessions.tool_result("merge_pull_request", args)
    assert not result["isError"]
    assert seen == [
        ["gh", "api", "-X", "PUT", "repos/acme/demo/pulls/13/merge"]
        + ["-f", "merge_method=squash", "-f", "sha=abc"]
    ]
    assert calls(folder)[-1]["write"] is True


def test_a_merge_the_gh_refuses_is_an_error_result(folder, monkeypatch):
    def refuse(command, **_):
        return subprocess.CompletedProcess(
            command, 1, stdout="", stderr="not mergeable"
        )

    monkeypatch.setattr(fake_sessions.subprocess, "run", refuse)
    result = fake_sessions.tool_result("merge_pull_request", {"pullNumber": 13})
    assert result["isError"]
    assert result["content"][0]["text"] == "not mergeable"


def test_a_question_to_dolev_is_logged_and_gets_no_answer(folder):
    args = {"questions": [{"question": "למזג את #13?"}]}
    result = fake_sessions.tool_result("ask_user_question", args)
    assert not result["isError"]
    assert answer(result)["answers"] == []
    assert calls(folder)[-1] == {
        "tool": "ask_user_question",
        "args": args,
        "write": False,
    }
