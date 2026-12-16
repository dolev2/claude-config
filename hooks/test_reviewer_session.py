"""reviewer_session.py: the reviewer is the session whose opening rows say so."""

import json
from pathlib import Path

from reviewer_session import APPROVAL_MARK, reviewer_of

OPENING = "<!-- pre-merge-reviewer: dolev2/claude-config#5 -->\nסקור את ה-PR."


def user(text: str) -> dict:
    return {"type": "user", "message": {"content": text}}


def tool(name: str, **tool_input) -> dict:
    part = {"type": "tool_use", "name": name, "input": tool_input}
    return {"type": "assistant", "message": {"content": [part]}}


def transcript(tmp_path: Path, rows: list[dict]) -> str:
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return str(path)


def test_opening_line_gives_repo_and_pr(tmp_path):
    path = transcript(tmp_path, [user(OPENING)])
    assert reviewer_of(path) == ("dolev2/claude-config", 5)


def test_opening_in_a_text_part_counts(tmp_path):
    row = {"type": "user", "message": {"content": [{"type": "text", "text": OPENING}]}}
    assert reviewer_of(transcript(tmp_path, [row])) == ("dolev2/claude-config", 5)


def test_opening_after_system_context_rows_counts(tmp_path):
    """A project thread starts with system context; the opening comes after it."""
    rows = [user("<session-context>...</session-context>"), user("wake"), user(OPENING)]
    assert reviewer_of(transcript(tmp_path, rows)) == ("dolev2/claude-config", 5)


def test_opening_in_the_middle_of_a_relay_counts(tmp_path):
    relay = "<note>\n" + OPENING + "\n</note>"
    rows = [user("context"), user(relay)]
    assert reviewer_of(transcript(tmp_path, rows)) == ("dolev2/claude-config", 5)


def test_escaped_opening_in_a_relay_counts(tmp_path):
    escaped = OPENING.replace("<", "&lt;").replace(">", "&gt;")
    rows = [user("context"), user("<note>\n" + escaped + "\n</note>")]
    assert reviewer_of(transcript(tmp_path, rows)) == ("dolev2/claude-config", 5)


def test_mark_quoted_inside_a_sentence_is_not_a_reviewer(tmp_path):
    rows = [user("תממש. הסימון הוא " + OPENING)]
    assert reviewer_of(transcript(tmp_path, rows)) is None


def test_mark_in_a_late_message_is_not_a_reviewer(tmp_path):
    rows = [user("תממש")] * 5 + [user(OPENING)]
    assert reviewer_of(transcript(tmp_path, rows)) is None


def test_missing_or_broken_transcript(tmp_path):
    assert reviewer_of(None) is None
    assert reviewer_of(str(tmp_path / "none.jsonl")) is None
    bad = tmp_path / "bad.jsonl"
    bad.write_text("not json\n", encoding="utf-8")
    assert reviewer_of(str(bad)) is None


def test_git_push_ends_reviewer_status(tmp_path):
    rows = [user(OPENING), tool("Bash", command="git push -u origin x")]
    assert reviewer_of(transcript(tmp_path, rows)) is None


def test_mcp_file_write_ends_reviewer_status(tmp_path):
    rows = [user(OPENING), tool("mcp__github__push_files", owner="a")]
    assert reviewer_of(transcript(tmp_path, rows)) is None


def test_reading_commands_keep_reviewer_status(tmp_path):
    rows = [user(OPENING), tool("Bash", command="git log && gh api repos/a/b/pulls/5")]
    assert reviewer_of(transcript(tmp_path, rows)) is not None


def test_mark_constant_is_the_documented_text():
    assert APPROVAL_MARK == "<!-- pre-merge-review: approved -->"
