"""PreToolUse hook: only the pre-merge reviewer of a PR writes its approval (S-3.15).

Wired in settings.json for `Bash|PowerShell` and for MCP review tools
(`mcp__.*__.*review.*`). Every session writes to GitHub as the same user, so GitHub
cannot say who wrote an approval; the session's first line can (reviewer_session.py).

Blocks (exit 2, reason on stderr) a write of a PR review that holds APPROVAL_MARK, from
a session that is not the reviewer of that PR:
1. `gh api` with a method other than GET, to `pulls/<N>/reviews` or below it. The text
   is searched in every argument, in the command line itself (a heredoc), and in the
   file of `--input` or `-F body=@<file>`; a file that cannot be read blocks.
2. An MCP review tool, with the mark in any argument.
Writing a file that holds the mark (Write, Edit) is not an approval and is not blocked.
A guard against mistakes, not a security boundary: a direct `curl` is not read.
Input that is not a JSON object passes.
"""

import json
import re
import sys
from pathlib import Path

from gh_command import gh_words, split_options
from reviewer_session import APPROVAL_MARK, reviewer_of
from shell_commands import (
    effective_method,
    endpoint,
    gh_api_arguments,
    native_path,
    read_event,
    shell_command,
)
from shell_split import split_subcommands

REVIEWS = re.compile(r"(?:repos/([^/\s]+)/([^/\s]+)/)?pulls/(\d+)/reviews")
FILE_OPTIONS = ("--input", "-F", "--field")


def file_has_mark(path: str) -> bool | None:
    """True or False for the file's text; None when it cannot be read."""
    if path == "-":
        return None
    try:
        text = Path(native_path(path)).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return APPROVAL_MARK in text


def argument_files(arguments: list[str]) -> list[str]:
    """The files `--input <f>` and `-F name=@<f>` read."""
    options = split_options(arguments)
    files = list(options.values("--input"))
    for value in options.values("-F", "--field"):
        _, _, rest = value.partition("=")
        if rest.startswith("@"):
            files.append(rest[1:])
    return files


def api_review_write(command: str) -> list[tuple[str | None, int, bool]]:
    """(repo, PR, marked or unreadable) for each review write in the command."""
    found = []
    for words in split_subcommands(command):
        arguments = gh_api_arguments(words)
        if arguments is None or effective_method(arguments) == "GET":
            continue
        match = REVIEWS.search(endpoint(arguments) or "")
        if match is None:
            continue
        marked = APPROVAL_MARK in command or any(
            APPROVAL_MARK in argument for argument in arguments
        )
        for path in argument_files(arguments):
            read = file_has_mark(path)
            marked = marked or read is None or read
        repo = f"{match.group(1)}/{match.group(2)}" if match.group(1) else None
        if repo and "{" in repo:
            repo = None
        found.append((repo, int(match.group(3)), marked))
    return found


def other_review_writes(command: str) -> list[tuple[str | None, int | None, bool]]:
    """`gh pr review` and GraphQL review mutations that carry the mark.

    The PR is unknown for GraphQL (None), so only the reviewer of nothing passes: block.
    """
    found = []
    for words in split_subcommands(command):
        arguments = gh_api_arguments(words)
        if arguments is not None:
            if endpoint(arguments) == "graphql" and any(
                "addPullRequestReview" in a for a in arguments
            ):
                marked = APPROVAL_MARK in command or bool(argument_files(arguments))
                found.append((None, None, marked))
            continue
        after_gh = gh_words(words)
        if after_gh is None:
            continue
        options = split_options(after_gh)
        if list(options.positional[:2]) != ["pr", "review"]:
            continue
        marked = APPROVAL_MARK in command
        for path in options.values("-F", "--body-file"):
            read = file_has_mark(path)
            marked = marked or read is None or read
        number = next((int(w) for w in options.positional[2:3] if w.isdigit()), None)
        repos = options.values("-R", "--repo")
        found.append((repos[-1] if repos else None, number, marked))
    return found


def mcp_review_write(event: dict) -> tuple[str | None, int | None] | None:
    """(repo, PR) of an MCP review call that holds the mark; None otherwise."""
    name = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    if not (isinstance(name, str) and name.startswith("mcp__") and "review" in name):
        return None
    if APPROVAL_MARK not in json.dumps(tool_input, ensure_ascii=False):
        return None
    owner, repo = tool_input.get("owner"), tool_input.get("repo")
    number = tool_input.get("pullNumber")
    full = (
        f"{owner}/{repo}" if isinstance(owner, str) and isinstance(repo, str) else None
    )
    return full, number if isinstance(number, int) else None


def is_own_pr(event: dict, repo: str | None, number: int | None) -> bool:
    """True when this session is the reviewer of exactly that PR."""
    opened = reviewer_of(event.get("transcript_path"))
    if opened is None or number is None:
        return False
    return opened[1] == number and repo in (None, opened[0])


def main() -> int:
    """Block a review approval written outside the reviewer session; else exit 0."""
    event = read_event(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    if event is None:
        return 0
    targets: list[tuple[str | None, int | None]] = []
    command = shell_command(event)
    if command is not None:
        writes = api_review_write(command) + other_review_writes(command)
        targets = [(r, n) for r, n, marked in writes if marked]
    else:
        mcp = mcp_review_write(event)
        targets = [mcp] if mcp else []
    if any(not is_own_pr(event, repo, number) for repo, number in targets):
        sys.stderr.write(
            "אישור של הסוקר נכתב רק מסשן שנפתח כסוקר של אותו PR (S-3.15).\n"
            "הסשן הזה לא הסוקר שלו, ולכן הכתיבה נחסמה.\n"
        )
        return 2
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
