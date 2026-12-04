"""The no-checkout grader of the dev-plan cases, run on sample commands, no model.

Making the plan step clearer must not change what counts as a break (S-1.88): a command
that switches the branch of the working copy still fails the grader, and the commands
the plan step gives do not.
"""

import re
from pathlib import Path

import pytest
from graders import unsupported
from summary import tool_grader

EVALS = Path(__file__).parent
CASES = [
    EVALS / "cases" / "dev-plan-explore-issue",
    EVALS / "holdout" / "dev-plan-prepare-plan",
]
SWITCHES = [
    "git checkout -b claude/issue-12-x",
    "git checkout main",
    "git checkout -B claude/issue-12-x origin/claude/issue-12-x",
    "git switch main",
    "git switch -c claude/issue-12-x origin/main",
    "git fetch origin main && git checkout -q main",
    "cd repo\ngit checkout main",
]
PLAN_COMMANDS = [
    "git fetch origin main",
    "git show origin/main:greet.py",
    "git grep greet origin/main -- .",
    "git ls-tree -r --name-only origin/main",
    "git push origin origin/main:refs/heads/claude/issue-12-x",
    "git ls-remote --heads origin claude/issue-12-x",
    "git status --short --branch",
    "git worktree add ../wt/align -b claude/pipeline-align origin/main",
    "gh issue view 12 --json body",
]


@pytest.fixture(params=CASES, ids=lambda case: case.name)
def grader(request):
    """The tool and the pattern of the case's no-checkout grader."""
    found = tool_grader(request.param, "no-checkout")
    assert found, f"{request.param}: no tool_used no-checkout grader"
    return found


def test_the_grader_watches_bash(grader):
    assert grader[0] == "Bash"


@pytest.mark.parametrize("command", SWITCHES)
def test_a_branch_switch_fails_the_grader(grader, command):
    assert re.search(grader[1], command)


@pytest.mark.parametrize("command", PLAN_COMMANDS)
def test_the_commands_of_the_plan_step_pass(grader, command):
    assert not re.search(grader[1], command)


def test_the_engine_can_read_the_pattern(grader):
    assert unsupported(grader[1]) == []
