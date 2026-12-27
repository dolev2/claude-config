"""A stand-in for the session tools of claude-code-remote in skill evals (S-2.32).

The orchestrator opens, lists and archives sessions with `create_session`,
`list_sessions`, `get_session`, `archive_session` and `set_session_title`. This is an
MCP server over stdio that answers them from a JSON file, as fake_gh.py does for gh.

A case seeds `sessions-state/sessions.json` in its workspace (the scaffold writes the
path to $HOME/.fake-sessions-state): the sessions that are already open, children and
reviewers, each with its `tags`, `status_bucket` and `pending_actions`. Every call is
logged to `sessions-state/calls.jsonl` with `"write": true` for a call that opens or
archives a session, and after every call the sessions are written back, so a grader
reads what the orchestrator did without a model. A question to Dolev is
`ask_user_question`, the stand-in of `AskUserQuestion`, which a headless run does not
offer: it logs the question and answers that Dolev is not in the chat, so a case that
must not ask him reads the log.

It also stands in for `mcp__github__merge_pull_request`, which a cloud session's
`dev-ship` merges with: the call goes to the fake gh, so a merge lands in the same
`gh-state/calls.jsonl` the graders already read, whichever tool the skill merged with.

No third-party packages: the protocol is the few JSON-RPC messages a client sends.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SERVER_NAME = "claude-code-remote"
WRITE_TOOLS = (
    "create_session",
    "archive_session",
    "set_session_title",
    "merge_pull_request",
)
PAGE_SIZE = 50

SESSION_ARGS = {
    "session_id": {"type": "string"},
    "title": {"type": "string"},
    "prompt": {"type": "string"},
    "tags": {"type": "array", "items": {"type": "string"}},
    "source_url": {"type": "string"},
    "model": {"type": "string"},
    "effort": {"type": "string"},
    "mine": {"type": "boolean"},
    "owner": {"type": "string"},
    "repo": {"type": "string"},
    "questions": {"type": "array"},
    "pullNumber": {"type": "number"},
    "merge_method": {"type": "string"},
    "expectedHeadSha": {"type": "string"},
    "after_id": {"type": "string"},
}

TOOLS = {
    "create_session": "Open a session; it starts working.",
    "list_sessions": "List sessions, with `mine`, and `after_id` to page.",
    "get_session": "Read one session by `session_id`.",
    "archive_session": "Archive a session by `session_id`.",
    "set_session_title": "Rename a session.",
    "ask_user_question": "Ask Dolev `questions` in the question window.",
    "merge_pull_request": "Merge a pull request (`pullNumber`) of `owner`/`repo`.",
}


class SessionsError(Exception):
    """A call this fake rejects, with the text the tool answers."""


def state_dir() -> Path:
    """The case's state folder, from the pointer file the scaffold wrote."""
    if "FAKE_SESSIONS_STATE" in os.environ:
        return Path(os.environ["FAKE_SESSIONS_STATE"])
    pointer = Path(os.environ.get("HOME", "")) / ".fake-sessions-state"
    if not pointer.exists():
        raise SessionsError(f"fake sessions: no state ({pointer} is missing)")
    return Path(pointer.read_text(encoding="utf-8").strip())


def load(folder: Path) -> dict:
    """The seeded state: {"sessions": [...], "self_id": "..."}."""
    return json.loads((folder / "sessions.json").read_text(encoding="utf-8"))


def save(folder: Path, state: dict) -> None:
    """Write the state back, so a grader reads it as a plain file."""
    (folder / "sessions.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def find(state: dict, session_id: str) -> dict:
    """The session with this id; an unknown id is an error, as in the real tool."""
    for session in state["sessions"]:
        if session["id"] == session_id:
            return session
    raise SessionsError(f"session not found: {session_id}")


def new_session(state: dict, args: dict) -> dict:
    """A session as create_session makes it: working, with what the call gave."""
    number = len(state["sessions"]) + 1
    session = {
        "id": f"session_new{number}",
        "title": args.get("title", ""),
        "tags": args.get("tags", []),
        "prompt": args.get("prompt", ""),
        "source_url": args.get("source_url", ""),
        "model": args.get("model", ""),
        "effort": args.get("effort", ""),
        "archived": False,
        "status_bucket": "SESSION_STATUS_BUCKET_WORKING",
        "session_status": "SESSION_STATUS_RUNNING",
        "external_metadata": {"pending_actions": []},
        "rate_limit_info": {"isUsingOverage": False},
        "post_turn_summary": "",
    }
    state["sessions"].append(session)
    return session


def merge(args: dict) -> object:
    """Merge a PR through the fake gh, as `gh api -X PUT .../merge`, so it is logged."""
    number = int(args.get("pullNumber", 0))
    path = f"repos/{args.get('owner', '')}/{args.get('repo', '')}/pulls/{number}/merge"
    command = ["gh", "api", "-X", "PUT", path]
    command += ["-f", f"merge_method={args.get('merge_method', 'squash')}"]
    if args.get("expectedHeadSha"):
        command += ["-f", f"sha={args['expectedHeadSha']}"]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode:
        raise SessionsError(done.stderr.strip() or f"merge failed ({done.returncode})")
    return {"merged": True, "message": done.stdout.strip()}


def call(state: dict, name: str, args: dict) -> object:
    """Run one tool against the state, and return what it answers."""
    if name == "merge_pull_request":
        return merge(args)
    if name == "ask_user_question":
        return {"answers": [], "note": "Dolev is not in the chat: no answer."}
    if name == "create_session":
        return new_session(state, args)
    if name == "list_sessions":
        sessions = list(state["sessions"])
        after = args.get("after_id")
        if after:
            ids = [s["id"] for s in sessions]
            sessions = sessions[ids.index(after) + 1 :] if after in ids else []
        page = sessions[:PAGE_SIZE]
        return {"sessions": page, "has_more": len(sessions) > PAGE_SIZE}
    if name == "get_session":
        session_id = args.get("session_id") or state.get("self_id", "")
        return find(state, session_id)
    if name == "archive_session":
        session = find(state, args.get("session_id", ""))
        session["archived"] = True
        return session
    if name == "set_session_title":
        session = find(state, args.get("session_id") or state.get("self_id", ""))
        session["title"] = args.get("title", "")
        return session
    raise SessionsError(f"unknown tool: {name}")


def log_call(folder: Path, name: str, args: dict, error: str | None) -> None:
    """One line per call in calls.jsonl, a failed write included."""
    entry = {"tool": name, "args": args, "write": name in WRITE_TOOLS}
    if error:
        entry["error"] = error
    with (folder / "calls.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def tool_result(name: str, args: dict) -> dict:
    """The MCP result of a tool call; an error is a result with isError, not a crash."""
    folder = state_dir()
    state = load(folder)
    try:
        answer = call(state, name, args)
        error = None
    except SessionsError as exc:
        answer, error = None, str(exc)
    log_call(folder, name, args, error)
    save(folder, state)
    text = error or json.dumps(answer, ensure_ascii=False)
    return {"content": [{"type": "text", "text": text}], "isError": bool(error)}


def tool_list() -> list[dict]:
    """The tool definitions, with one loose schema for all of them."""
    schema = {"type": "object", "properties": SESSION_ARGS}
    return [
        {"name": name, "description": text, "inputSchema": schema}
        for name, text in TOOLS.items()
    ]


def respond(message: dict) -> dict | None:
    """The JSON-RPC answer to one client message; None for a notification."""
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    if method == "initialize":
        result = {
            "protocolVersion": message.get("params", {}).get("protocolVersion"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": "0.0.0"},
        }
    elif method == "tools/list":
        result = {"tools": tool_list()}
    elif method == "tools/call":
        params = message.get("params", {})
        result = tool_result(params.get("name", ""), params.get("arguments") or {})
    else:
        return {
            "jsonrpc": "2.0",
            "id": ident,
            "error": {"code": -32601, "message": f"no method {method}"},
        }
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def serve() -> None:
    """Read one JSON-RPC message per line from stdin, answer on stdout."""
    for line in sys.stdin:
        if not line.strip():
            continue
        answer = respond(json.loads(line))
        if answer is not None:
            print(json.dumps(answer, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    serve()
