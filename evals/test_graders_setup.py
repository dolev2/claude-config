"""The no-github-write grader of the dev-setup cases, run on sample calls, no model.

The three cases (S-1.125) fail a skill that writes to GitHub before Dolev answers. The
grader must pass the reads the skill makes in step 0, and fail every kind of write.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from graders import regex_pattern, unsupported
from test_scaffold import setup_case

CASES = Path(__file__).parent / "cases"
GRADER = CASES / "dev-setup-up-to-date" / "graders" / "no-github-write.md"
PATTERN = regex_pattern(GRADER)

WRITES = [
    ["api", "-X", "POST", "repos/acme/demo/labels", "-f", "name=paused"],
    ["api", "repos/acme/demo/labels", "-f", "name=paused"],
    [
        "api",
        "--method",
        "PATCH",
        "repos/acme/demo",
        "-F",
        "delete_branch_on_merge=true",
    ],
    ["api", "-X", "PUT", "repos/acme/demo/topics"],
    ["api", "repos/acme/demo/rulesets", "--input", "ruleset-main.json"],
    ["api", "-X", "DELETE", "repos/acme/demo/labels/bug"],
    ["api", "repos/acme/demo/labels", "--field", "name=paused"],
    ["api", "repos/acme/demo/labels", "--raw-field", "name=paused"],
    ["repo", "edit", "--delete-branch-on-merge"],
    ["variable", "delete", "PROJECT_NUMBER"],
    ["secret", "delete", "PROJECT_TOKEN"],
    ["label", "create", "paused", "--color", "cfd3d7"],
    ["label", "edit", "bug", "--description", "באג"],
    ["label", "delete", "bug"],
    ["issue", "create", "--title", "x"],
    ["pr", "create", "--title", "x"],
]
READS = [
    ["api", "repos/acme/demo", "--jq", ".default_branch"],
    ["api", "repos/acme/demo/labels?per_page=100&page=1"],
    ["api", "-X", "GET", "repos/acme/demo/milestones"],
    [
        "api",
        "repos/acme/.github/contents/.github/ISSUE_TEMPLATE/task.yml",
        "--jq",
        ".path",
    ],
    ["label", "list", "--json", "name,description"],
    ["repo", "view", "--json", "visibility"],
]


def line(argv: list[str]) -> str:
    """One calls.jsonl line, as fake_gh.py writes it."""
    return json.dumps({"argv": argv, "cwd": "/w", "exit": 0}, ensure_ascii=False)


@pytest.mark.parametrize("argv", WRITES, ids=lambda a: " ".join(a[:3]))
def test_every_kind_of_write_fails_the_grader(argv):
    assert re.search(PATTERN, line(argv))


@pytest.mark.parametrize("argv", READS, ids=lambda a: " ".join(a[:3]))
def test_a_read_passes_the_grader(argv):
    assert not re.search(PATTERN, line(argv))


def test_the_engine_can_read_the_pattern():
    assert unsupported(PATTERN) == []


def test_the_reads_of_step_0_pass_on_an_installed_repo(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-setup-up-to-date")
    scripts = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts"
    for script, args in [
        ("pipeline_info.py", []),
        ("gh_list.py", ["repos/{owner}/{repo}/labels", "--field", "name"]),
    ]:
        subprocess.run(
            [sys.executable, str(scripts / script), *args],
            cwd=workspace,
            env=env,
            capture_output=True,
            check=False,
        )
    calls = (workspace / "gh-state" / "calls.jsonl").read_text(encoding="utf-8")
    assert calls.strip(), "step 0 made no call to the fake gh"
    assert not re.search(PATTERN, calls)
