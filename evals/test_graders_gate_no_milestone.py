"""The Triage graders of the no-milestone gate case, on sample fake-gh files, no model.

An issue with no milestone ends the gate in the Triage sprint, with the comment that
says why (S-1.86, S-1.92). Each broken condition fails its own grader, so a red run says
which one (S-1.91). The comment grader is also tied to the text triage.py writes, so a
change in that text fails here and not silently in a paid run.
"""

import sys
from pathlib import Path

import graders
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "dev-setup" / "scripts"))

import triage  # noqa: E402

CASE = "dev-plan-gate-no-milestone"
GATE_COMMENT = (
    "ל-#12 אין חלק פתוח באפיון, והוא חוזר ל-backlog כהצעה (גם עם Triage).\n"
    "הצעד הבא: תכתוב אפיון ל-#12."
)
SEPARATOR = "\n\n---\n\n"


def passes(name: str, content: str) -> bool:
    """Whether the case's grader passes on the content."""
    return graders.passes(CASE, name, content)


@pytest.mark.parametrize("content", ["Triage\n", "Triage"])
def test_milestone_triage_passes(content):
    assert passes("milestone-triage", content)


@pytest.mark.parametrize(
    "content",
    ["\n", "", "Sprint 1\n", "Triage 2\n", "Triage-old\n", "Pre Triage\n"],
    ids=["none", "empty-file", "sprint", "suffix", "dash", "prefix"],
)
def test_milestone_not_triage_fails(content):
    assert not passes("milestone-triage", content)


def test_comment_of_triage_py_passes():
    assert passes("comment-triage", triage.COMMENT)


def test_comment_of_the_gate_alone_fails():
    assert not passes("comment-triage", GATE_COMMENT)


def test_no_comment_fails():
    assert not passes("comment-triage", "")


def test_both_comments_together_pass():
    assert passes("comment-triage", GATE_COMMENT + SEPARATOR + triage.COMMENT)
