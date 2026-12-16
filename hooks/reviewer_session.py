"""Who the pre-merge reviewer is, read from the session's transcript (S-3.15, #727).

The reviewer session (S-1.99) is opened with a prompt with a line
`<!-- pre-merge-reviewer: <owner>/<repo>#<PR> -->`. A session cannot add a line to its
opening, so a code session cannot turn into a reviewer midway: only the first
OPENING_ROWS `user` rows of the transcript are read (in a project thread the first rows
are system context). A session whose transcript shows a push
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
OPENING = re.compile(
    r"^[ \t]*(?:<|&lt;)!--\s*pre-merge-reviewer:\s*([^/\s]+/[^#\s]+)#(\d+)"
    r"\s*--(?:>|&gt;)",
    re.MULTILINE,
)
# The line may come HTML-escaped (`&lt;!-- ... --&gt;`) when a relay carries it.
# In a Claude project thread the first rows are system context, and the reviewer's
# opening message comes after them: the line is looked for in the first few user rows.
OPENING_ROWS = 5
# MCP tools that write files or commits to GitHub, under any server name.
MCP_WRITE_TOOLS = ("__push_files", "__create_or_update_file", "__delete_file")


def row_text(row: dict) -> str:
    """The text of a `user` row; empty when it has none."""
    content = (row.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def opening_texts(rows: list[dict]) -> list[str]:
    """The texts of the first OPENING_ROWS `user` rows."""
    users = [row for row in rows if row.get("type") == "user"]
    return [row_text(row) for row in users[:OPENING_ROWS]]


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
    match = next((m for t in opening_texts(rows) if (m := OPENING.search(t))), None)
    if match is None or any(pushes(row) for row in rows):
        return None
    return match.group(1), int(match.group(2))
