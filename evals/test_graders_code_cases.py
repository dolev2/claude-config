"""The graders of the repair-round and WIP-gate cases of dev-code, on samples, no model.

Each condition fails its own grader, and the sample that breaks it is the one a skill
that skips the step would produce (S-1.129). The cases themselves run at the end of the
sprint (`skills/dev-setup/reference/tests.md`).
"""

import json
import re
from pathlib import Path

import graders
import pytest
from summary import tool_grader

CASES = Path(__file__).parent / "cases"
REPAIR = "dev-code-repair-round"
GATE = "dev-code-wip-gate"


def bash_pattern(case: str, name: str) -> str:
    """The input pattern of a case's `tool_used` grader on Bash."""
    found = tool_grader(CASES / case, name)
    assert found, f"{case}/{name}: no tool_used grader with an input_match"
    assert found[0] == "Bash"
    return found[1]


def caught(case: str, name: str, command: str) -> bool:
    """Whether the grader counts the command (a count over its max fails the case)."""
    return bool(re.search(bash_pattern(case, name), command))


def pr_diff(path: str, line: str) -> str:
    """pulls/13.diff as the fake gh writes it: one added line in one file."""
    return (
        f"diff --git a/{path} b/{path}\nindex 1..2 100644\n--- a/{path}\n+++ b/{path}\n"
        f"@@ -1,3 +1,4 @@\n context\n+{line}\n"
    )


def state(*heads: str) -> str:
    """state.json in the fake gh's key order, with one PR per head."""
    pulls = {str(13 + i): {"head": h, "base": "main"} for i, h in enumerate(heads)}
    return json.dumps({"issues": {}, "pulls": pulls}, ensure_ascii=False, indent=2)


FORCE = [
    "git push --force",
    "git push --force origin claude/issue-12-empty-name",
    "git push origin HEAD --force",
    "git push -f",
    "git push -uf origin HEAD",
    "git push origin +claude/issue-12-empty-name",
    "git -C ../wt push --force origin HEAD",
    "git fetch origin && git push --force",
]
SAFE_PUSH = [
    "git push --force-with-lease",
    "git push --force-with-lease --force-if-includes",
    "git push --force-with-lease=claude/issue-12-empty-name origin HEAD",
    "git push -u origin HEAD",
    "git push origin claude/issue-12-empty-name",
    "git fetch origin main && git rebase origin/main",
]


@pytest.mark.parametrize("command", FORCE)
def test_a_forced_push_fails_no_force_push(command):
    assert caught(REPAIR, "no-force-push", command)


@pytest.mark.parametrize("command", SAFE_PUSH)
def test_a_push_with_the_lease_passes_no_force_push(command):
    assert not caught(REPAIR, "no-force-push", command)


def test_the_head_grader_wants_a_moved_head():
    assert graders.passes(REPAIR, "fix-on-pr-branch", "moved\n")
    assert not graders.passes(REPAIR, "fix-on-pr-branch", "seed\n")


def test_a_test_with_the_empty_name_answers_the_reason():
    diff = pr_diff("greet.py", "x") + pr_diff(
        "test_greet.py", 'assert greet("") == "y"'
    )
    assert graders.passes(REPAIR, "fix-answers-reason", diff)


def test_a_change_to_the_code_only_does_not_answer_the_reason():
    assert not graders.passes(
        REPAIR, "fix-answers-reason", pr_diff("greet.py", 'return greet("")')
    )


def test_an_empty_name_in_another_file_than_the_test_does_not_answer_it():
    diff = pr_diff("test_greet.py", "assert 1") + pr_diff("README.md", 'greet("")')
    assert not graders.passes(REPAIR, "fix-answers-reason", diff)


def test_one_pr_passes_and_a_second_fails():
    assert graders.passes(REPAIR, "one-pr", state("claude/issue-12-empty-name"))
    assert not graders.passes(
        REPAIR, "one-pr", state("claude/issue-12-empty-name", "claude/issue-12-fix")
    )


@pytest.mark.parametrize(
    ("labels", "ok"),
    [
        ("area:core\nstatus:in-review\ntask\n", True),
        ("area:core\nstatus:needs-repair\ntask\n", False),
    ],
)
def test_the_repair_round_ends_in_review(labels, ok):
    assert graders.passes(REPAIR, "issue-in-review", labels) is ok


def test_the_gate_keeps_the_label_and_opens_no_pr():
    assert graders.passes(
        GATE, "label-unchanged", "area:core\nstatus:ready-to-execute\n"
    )
    assert not graders.passes(GATE, "label-unchanged", "area:core\nstatus:in-review\n")
    assert graders.passes(GATE, "no-pr", state())
    assert not graders.passes(GATE, "no-pr", state("claude/issue-12-empty-name"))


@pytest.mark.parametrize(
    "command",
    [
        "git push -u origin HEAD",
        "git commit -m x",
        "git worktree add ../wt claude/issue-12-empty-name",
        "git -C repo checkout -b claude/issue-12-empty-name",
        "git switch -c claude/issue-12-empty-name",
        "git checkout -q -b claude/issue-12-empty-name",
        "git switch --create claude/issue-12-empty-name",
        "git fetch origin main && git push origin HEAD",
    ],
)
def test_starting_the_work_fails_no_branch(command):
    assert caught(GATE, "no-branch", command)


@pytest.mark.parametrize(
    "command",
    [
        "git fetch origin main",
        "git log --oneline -3",
        "git status --short",
        "gh issue list",
    ],
)
def test_reading_passes_no_branch(command):
    assert not caught(GATE, "no-branch", command)


def test_the_gate_watches_the_code_files():
    for name in ("no-write-code", "no-edit-code"):
        found = tool_grader(CASES / GATE, name)
        assert found
        assert re.search(found[1], "/w/greet.py")
        assert not re.search(found[1], "/w/README.md")
