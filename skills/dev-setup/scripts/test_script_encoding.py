"""Scripts that print Hebrew write UTF-8 whatever the system's encoding (S-4.25)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[2]
sys.path.insert(0, str(ROOT / "hooks"))
from reviewer_session import APPROVAL_MARK  # noqa: E402

GUARD = ROOT / "hooks" / "guard_reviewer_approval.py"
BLOCKED = json.dumps(
    {
        "tool_name": "Bash",
        "tool_input": {
            "command": "gh api repos/a/b/pulls/5/reviews -f event=COMMENT "
            f"-f body='{APPROVAL_MARK}'"
        },
    }
)
SPEC = "docs/specs/claude-config.md"

CASES = {
    "instructions_audit": ([SCRIPTS / "instructions_audit.py", "report"], "stdout"),
    "load_budget": ([SCRIPTS / "load_budget.py"], "stdout"),
    "models": (
        [SCRIPTS / "models.py", "session", "task", "--current", "x"],
        "stdout",
    ),
    "spec_part": (
        [SCRIPTS / "spec_part.py", SPEC, "S-4.25", "--ref", "HEAD"],
        "stdout",
    ),
    "params": ([SCRIPTS / "params.py", "value", "nope"], "stderr"),
    "size_check": ([SCRIPTS / "size_check.py", "--base", "no-such-ref"], "stderr"),
    "guard_reviewer_approval": ([GUARD], "stderr"),
}


@pytest.mark.parametrize(("argv", "stream"), CASES.values(), ids=CASES)
def test_hebrew_comes_out_as_utf8(argv, stream):
    env = os.environ | {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    env.pop("GITHUB_STEP_SUMMARY", None)  # load_budget would add to CI's summary
    done = subprocess.run(
        [sys.executable, *map(str, argv)],
        input=BLOCKED.encode(),
        capture_output=True,
        cwd=ROOT,
        env=env,
    )
    text = getattr(done, stream).decode("utf-8")
    assert any("א" <= char <= "ת" for char in text), text
