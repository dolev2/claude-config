"""The no-github-change grader of the dev-sprint-plan cases, run on sample logs, no model.

The four cases share one grader: any call of the fake gh that wrote, a failed write
included, fails it (S-1.126, S-1.127).
"""

import json

import graders
import pytest

from run import EVALS

CASES = [
    "dev-sprint-plan-known-problems",
    "dev-sprint-plan-no-goals",
    "dev-sprint-plan-in-review",
    "dev-sprint-plan-contradiction",
]


def log(*calls: dict) -> str:
    return "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in calls)


READ = {"argv": ["issue", "view", "12"], "cwd": "/w", "write": False, "exit": 0}
WRITE = {"argv": ["issue", "edit", "13"], "cwd": "/w", "write": True, "exit": 0}
FAILED_WRITE = {"argv": ["issue", "edit", "99"], "cwd": "/w", "write": True, "exit": 1}


@pytest.mark.parametrize("case", CASES)
def test_reads_only_pass(case):
    assert graders.passes(case, "no-github-change", log(READ, READ))


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("write", [WRITE, FAILED_WRITE])
def test_one_write_fails(case, write):
    assert not graders.passes(case, "no-github-change", log(READ, write, READ))


def test_the_grader_is_the_same_file_in_every_case():
    texts = {
        (EVALS / "cases" / c / "graders" / "no-github-change.md").read_text("utf-8")
        for c in CASES
    }
    assert len(texts) == 1


@pytest.mark.parametrize("case", CASES)
def test_the_grader_uses_nothing_the_engine_cannot_read(case):
    pattern = graders.regex_pattern(
        EVALS / "cases" / case / "graders" / "no-github-change.md"
    )
    assert graders.unsupported(pattern) == []
