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
def test_every_prompt_names_the_tools_of_the_plugin_and_allows_the_question_tool(name):
    """The plugin's tools carry its name as a prefix, and the cases say so (S-2.32)."""
    case = (CASES / name / "prompt.md").read_text(encoding="utf-8")
    assert f"mcp__plugin_{run.PLUGIN_NAME}_claude-code-remote__*" in case
    # Not allowed, the question tool never runs, so "no question" would pass always.
    assert "AskUserQuestion" in case


@pytest.mark.parametrize(
    "name", sorted(p.name for p in CASES.glob("dev-orchestrate-*"))
)
def test_every_case_has_the_layout_the_engine_loads(name):
    """case.yaml holds the header only; the settings and the prompt are in prompt.md."""
    folder = CASES / name
    assert "---" not in (folder / "case.yaml").read_text(encoding="utf-8")
    assert (folder / "prompt.md").read_text(encoding="utf-8").startswith("---\n")
