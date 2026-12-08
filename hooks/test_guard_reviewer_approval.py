"""guard_reviewer_approval.py: only the reviewer of a PR writes its approval."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from reviewer_session import APPROVAL_MARK

SCRIPT = Path(__file__).resolve().parent / "guard_reviewer_approval.py"
OPENING = "<!-- pre-merge-reviewer: dolev2/claude-config#5 -->\nסקור."
WRITE = (
    "gh api repos/dolev2/claude-config/pulls/5/reviews -f event=COMMENT -f body='%s'"
)


def transcript(tmp_path: Path, first: str) -> str:
    path = tmp_path / "t.jsonl"
    row = {"type": "user", "message": {"content": first}}
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return str(path)


def run(event: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def bash(command: str, path: str) -> dict:
    return {
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "transcript_path": path,
    }


def test_other_session_is_blocked(tmp_path):
    result = run(bash(WRITE % APPROVAL_MARK, transcript(tmp_path, "תממש")))
    assert result.returncode == 2
    assert "S-3.15" in result.stderr


def test_reviewer_of_that_pr_passes(tmp_path):
    result = run(bash(WRITE % APPROVAL_MARK, transcript(tmp_path, OPENING)))
    assert result.returncode == 0


def test_reviewer_of_another_pr_is_blocked(tmp_path):
    command = (WRITE % APPROVAL_MARK).replace("pulls/5", "pulls/6")
    assert run(bash(command, transcript(tmp_path, OPENING))).returncode == 2


@pytest.mark.parametrize(
    "command",
    [
        "gh api repos/dolev2/claude-config/pulls/5/reviews",
        "gh api repos/dolev2/claude-config/pulls/5/reviews -X GET",
        "gh api repos/dolev2/claude-config/pulls/5/reviews -f body=looks-good",
        "echo " + APPROVAL_MARK,
    ],
)
def test_no_mark_or_a_read_passes(tmp_path, command):
    assert run(bash(command, transcript(tmp_path, "תממש"))).returncode == 0


def test_mark_in_input_file_is_blocked(tmp_path):
    body = tmp_path / "review.json"
    body.write_text(json.dumps({"body": APPROVAL_MARK}), encoding="utf-8")
    command = f"gh api repos/a/b/pulls/5/reviews --input {body}"
    assert run(bash(command, transcript(tmp_path, "x"))).returncode == 2


def test_mark_in_body_file_field_is_blocked(tmp_path):
    body = tmp_path / "body.md"
    body.write_text(APPROVAL_MARK, encoding="utf-8")
    command = f"gh api repos/a/b/pulls/5/reviews -F body=@{body} -f event=COMMENT"
    assert run(bash(command, transcript(tmp_path, "x"))).returncode == 2


def test_unreadable_file_is_blocked(tmp_path):
    command = f"gh api repos/a/b/pulls/5/reviews --input {tmp_path}/missing.json"
    assert run(bash(command, transcript(tmp_path, "x"))).returncode == 2


def test_heredoc_with_mark_is_blocked(tmp_path):
    command = f"gh api repos/a/b/pulls/5/reviews --input - <<EOF\n{APPROVAL_MARK}\nEOF"
    assert run(bash(command, transcript(tmp_path, "x"))).returncode == 2


def mcp(path: str, number: int = 5, body: str = APPROVAL_MARK) -> dict:
    return {
        "tool_name": "mcp__github__create_pull_request_review",
        "tool_input": {
            "owner": "dolev2", "repo": "claude-config", "pullNumber": number,
            "body": body,
        },
        "transcript_path": path,
    }  # fmt: skip


def test_mcp_review_rules(tmp_path):
    assert run(mcp(transcript(tmp_path, "x"))).returncode == 2
    assert run(mcp(transcript(tmp_path, OPENING))).returncode == 0
    assert run(mcp(transcript(tmp_path, OPENING), number=6)).returncode == 2
    assert run(mcp(transcript(tmp_path, "x"), body="ok")).returncode == 0


def test_non_object_input_passes():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], input="[1]", capture_output=True, text=True
    )
    assert result.returncode == 0


def test_gh_pr_review_and_graphql_with_mark_are_blocked(tmp_path):
    other = transcript(tmp_path, "x")
    review = f"gh pr review 5 --approve -b '{APPROVAL_MARK}'"
    assert run(bash(review, other)).returncode == 2
    mutation = f"gh api graphql -f query='addPullRequestReview {APPROVAL_MARK}'"
    assert run(bash(mutation, other)).returncode == 2
    assert run(bash(review, transcript(tmp_path, OPENING))).returncode == 0
    assert run(bash("gh pr review 5 --approve -b ok", other)).returncode == 0


def test_placeholder_repo_is_the_reviewers_own(tmp_path):
    command = (WRITE % APPROVAL_MARK).replace("dolev2/claude-config", "{owner}/{repo}")
    assert run(bash(command, transcript(tmp_path, OPENING))).returncode == 0
