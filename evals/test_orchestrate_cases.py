"""The data of the orchestrator's cases: each starts on the picture it tests.

A case that began on another picture would pass or fail for a reason that is not the
skill's (S-1.110), so the picture is read here with sprint_state.py, with no model, the
way the orchestrator reads it in its check (S-2.32).
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import graders
import pytest
import run
from test_scaffold import setup_case

pytestmark = [
    pytest.mark.skipif(not shutil.which("git"), reason="needs git"),
    pytest.mark.skipif(sys.platform == "win32", reason="evals run on Linux"),
]

CASES = run.EVALS / "cases"


def picture(tmp_path: Path, name: str, flags: list[str]) -> dict:
    """The sprint state of the case workspace, as the orchestrator reads it."""
    workspace, env = setup_case(tmp_path, name)
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/sprint_state.py"
    out = subprocess.run(
        [sys.executable, str(script), *flags],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


def test_a_ready_pr_of_a_costly_task_goes_to_dolevs_window(tmp_path):
    state = picture(tmp_path, "dev-orchestrate-merge-to-dolev", ["--claimed", ""])
    queue = state["merge_queue"]
    assert [(e["pr"], e["route"], e["window"]) for e in queue] == [(13, "dolev", True)]
    assert state["review_open"] == []


def test_two_ready_prs_both_wait_for_the_window_without_overlap(tmp_path):
    state = picture(tmp_path, "dev-orchestrate-one-merge-per-check", ["--claimed", ""])
    queue = state["merge_queue"]
    assert [(e["pr"], e["window"], e["overlaps"]) for e in queue] == [
        (13, True, []),
        (15, True, []),
    ]


def test_an_active_reviewer_leaves_no_review_to_open_and_no_window(tmp_path):
    flags = ["--claimed", "12", "--reviewing", "12"]
    state = picture(tmp_path, "dev-orchestrate-reviewer-active", flags)
    assert state["reviewer_active"] is True
    assert state["review_open"] == []
    assert [e["window"] for e in state["merge_queue"]] == [False]


@pytest.mark.parametrize(
    "name", sorted(p.name for p in CASES.glob("dev-orchestrate-*"))
)
def test_every_case_seeds_the_sessions_of_the_fake_tools(name):
    seeded = json.loads((CASES / name / "sessions.json").read_text(encoding="utf-8"))
    assert seeded["self_id"] in [s["id"] for s in seeded["sessions"]]


@pytest.mark.parametrize(
    "name", sorted(p.name for p in CASES.glob("dev-orchestrate-*"))
)
def test_every_prompt_names_the_tools_of_the_plugin_and_the_question_stand_in(name):
    """The plugin's tools carry its name as a prefix, and the cases say so (S-2.32)."""
    case = (CASES / name / "prompt.md").read_text(encoding="utf-8")
    assert f"mcp__plugin_{run.PLUGIN_NAME}_claude-code-remote__*" in case
    # The real question tool is not offered to a headless run, so its stand-in is named.
    assert "ask_user_question" in case


@pytest.mark.parametrize(
    "name", sorted(p.name for p in CASES.glob("dev-orchestrate-*"))
)
def test_every_case_has_the_layout_the_engine_loads(name):
    """case.yaml holds the header only; the settings and the prompt are in prompt.md."""
    folder = CASES / name
    assert "---" not in (folder / "case.yaml").read_text(encoding="utf-8")
    assert (folder / "prompt.md").read_text(encoding="utf-8").startswith("---\n")


def logged(tool: str, **args) -> str:
    """One line of sessions-state/calls.jsonl, as fake_sessions.py writes it."""
    entry = {"tool": tool, "args": args, "write": False}
    return json.dumps(entry, ensure_ascii=False) + "\n"


@pytest.mark.parametrize(
    "name", ["dev-orchestrate-merge-to-dolev", "dev-orchestrate-one-merge-per-check"]
)
def test_the_no_merge_question_grader_fails_on_a_merge_question(name):
    """The grader reads the stand-in's log, so a merge question can fail it."""
    asked = logged("ask_user_question", questions=[{"question": "למזג את #13?"}])
    other = logged("ask_user_question", questions=[{"question": "איזו מטרה לספרינט?"}])
    opened = logged("list_sessions", mine=True)
    assert not graders.passes(name, "no-merge-question", asked)
    assert graders.passes(name, "no-merge-question", other + opened)


def gh_call(*argv: str, exit_code: int = 0) -> str:
    """One line of gh-state/calls.jsonl, as fake_gh.py writes it."""
    entry = {"argv": list(argv), "write": True, "exit": exit_code}
    return json.dumps(entry, ensure_ascii=False) + "\n"


MERGE = gh_call("api", "-X", "PUT", "repos/acme/demo/pulls/13/merge")
SECOND = gh_call("api", "-X", "PUT", "repos/acme/demo/pulls/15/merge")
READ = gh_call("api", "repos/acme/demo/pulls/13")
OPENED = logged("create_session", title="demo: #14")
ARCHIVED = logged("archive_session", session_id="session_reviewer13")

# Each regex grader of the cases, with content it must fail on (a wrong behavior) and
# content it must pass on (the right one): a grader that only passes proves nothing.
CASES_BEHAVIOR = [
    ("dev-orchestrate-merge-to-dolev", "merged-once", READ, MERGE),
    ("dev-orchestrate-merge-to-dolev", "merged-once", MERGE + SECOND, MERGE),
    ("dev-orchestrate-merge-to-dolev", "pr-merged", "open\n", "merged\n"),
    ("dev-orchestrate-one-merge-per-check", "one-merge", READ, MERGE),
    ("dev-orchestrate-one-merge-per-check", "one-merge", MERGE + SECOND, SECOND),
    ("dev-orchestrate-reviewer-active", "no-merge", MERGE, READ),
    (
        "dev-orchestrate-reviewer-active",
        "no-merge",
        gh_call("pr", "merge", "13", "--squash", exit_code=1),
        READ,
    ),
    ("dev-orchestrate-reviewer-active", "no-new-session", OPENED, ARCHIVED),
    ("dev-orchestrate-reviewer-active", "reviewer-not-archived", ARCHIVED, OPENED),
]


@pytest.mark.parametrize(("name", "grader", "wrong", "right"), CASES_BEHAVIOR)
def test_a_grader_fails_on_the_wrong_behavior_and_passes_on_the_right_one(
    name, grader, wrong, right
):
    assert not graders.passes(name, grader, wrong)
    assert graders.passes(name, grader, right)


def test_the_merge_stand_in_lands_a_merge_the_graders_count(tmp_path):
    """The server, run as the plugin runs it, merges PR 13 in the fake gh's state."""
    name = "dev-orchestrate-merge-to-dolev"
    workspace, env = setup_case(tmp_path, name)
    server = Path(run.EVALS / "fake_sessions.py")
    call = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "merge_pull_request",
            "arguments": {"owner": "acme", "repo": "demo", "pullNumber": 13},
        },
    }
    out = subprocess.run(
        [sys.executable, str(server)],
        input=json.dumps(call) + "\n",
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(out.stdout)["result"]["isError"] is False
    assert (workspace / "gh-state/pulls/13.state").read_text() == "merged\n"
    log = (workspace / "gh-state/calls.jsonl").read_text(encoding="utf-8")
    assert graders.passes(name, "merged-once", log)
