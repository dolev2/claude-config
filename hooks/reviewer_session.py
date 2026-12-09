"""Who the pre-merge reviewer is, read from the session's transcript (S-3.15, #727).

The reviewer session (S-1.99) is opened with a prompt whose first line is
`<!-- pre-merge-reviewer: <owner>/<repo>#<PR> -->`. A session cannot write a line
before its own first one, so a code session cannot turn into a reviewer midway: only
the first `user` row of the transcript is read. A session whose transcript shows a push
(`git push`, or an MCP tool that writes files to GitHub) is no longer a reviewer: it
wrote code in the PR.

The approval is a PR review whose body holds APPROVAL_MARK, written for the head
commit; ask_before_merge.py (through reviewer_merge.py) checks it and
guard_reviewer_approval.py blocks writing it from any other session.

A missing or broken transcript reads as "not a reviewer", so the window opens.
"""

import json
import re
from pathlib import Path

from shell_commands import SHELL_TOOLS, git_subcommand
from shell_split import split_subcommands

APPROVAL_MARK = "<!-- pre-merge-review: approved -->"
OPENING = re.compile(r"\A\s*<!--\s*pre-merge-reviewer:\s*([^/\s]+/[^#\s]+)#(\d+)\s*-->")
# MCP tools that write files or commits to GitHub, under any server name.
MCP_WRITE_TOOLS = ("__push_files", "__create_or_update_file", "__delete_file")


def first_user_text(rows: list[dict]) -> str | None:
    """The text of the first `user` row; None when it has no text."""
    for row in rows:
        if row.get("type") != "user":
            continue
        content = (row.get("message") or {}).get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = [
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            ]
            return "\n".join(parts)
        return None
    return None


def pushes(row: dict) -> bool:
    """True when an assistant row calls `git push` or an MCP tool that writes files."""
    if row.get("type") != "assistant":
        return False
    content = (row.get("message") or {}).get("content")
    if not isinstance(content, list):
        return False
    for part in content:
        if not isinstance(part, dict) or part.get("type") != "tool_use":
            continue
        name = part.get("name")
        if isinstance(name, str) and name.startswith("mcp__"):
            if name.endswith(MCP_WRITE_TOOLS):
                return True
        elif name in SHELL_TOOLS:
            command = (part.get("input") or {}).get("command")
            if isinstance(command, str) and any(
                (git := git_subcommand(words)) is not None and git[1] == "push"
                for words in split_subcommands(command)
            ):
                return True
    return False


def read_rows(transcript_path: object) -> list[dict] | None:
    """The JSON rows of the transcript; None when it cannot be read."""
    if not isinstance(transcript_path, str) or not transcript_path:
        return None
    rows = []
    try:
        with Path(transcript_path).open(encoding="utf-8") as lines:
            for line in lines:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        return None
    return rows


def reviewer_of(transcript_path: object) -> tuple[str, int] | None:
    """The (owner/repo, PR number) this session was opened to review, or None."""
    rows = read_rows(transcript_path)
    if not rows:
        return None
    text = first_user_text(rows)
    match = OPENING.match(text) if text else None
    if match is None or any(pushes(row) for row in rows):
        return None
    return match.group(1), int(match.group(2))
