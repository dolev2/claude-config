"""The graders of the breakdown case, run on sample fake-gh files, no model.

After the spec of proposal #13 merges with two parts, the breakdown opens #14 and #15
with no approval question: each a sub-issue of #13, with its spec line and #13's
milestone, one Blocked by link from the spec, #13 still open, and no PR (S-1.90,
S-1.102). Each broken condition fails its own grader, so a red run says which one.
"""

import json
import re
from pathlib import Path

import pytest
from graders import regex_pattern

GRADERS = (
    Path(__file__).parent / "cases" / "dev-issue-breakdown-no-question" / "graders"
)
MILESTONE = "פרידות"


def grader(name: str) -> tuple[re.Pattern, str]:
    """The grader's regex, and its match rule ("" when it only has to match)."""
    path = GRADERS / f"{name}.md"
    text = path.read_text(encoding="utf-8")
    rule = re.search(r'^match: "([^"]+)"', text, re.MULTILINE)
    return re.compile(regex_pattern(path)), rule.group(1) if rule else ""


def passes(name: str, content: str) -> bool:
    """Whether the grader passes on the content, as the engine counts it."""
    pattern, rule = grader(name)
    if rule.startswith("count:"):
        return len(pattern.findall(content)) == int(rule.split(":")[1])
    return bool(pattern.search(content))


def child(part: str, milestone: str | None = MILESTONE, blocked_by=()) -> dict:
    """A child issue as the fake gh stores it, with the spec line of its part."""
    line = f"אפיון: docs/specs/demo.md {part}\n" if part else ""
    body = f"### מה רוצים\n\nהחלק {part}.\n\n### הקשר / קישורים\n\n{line}"
    return {
        "title": part,
        "body": body,
        "labels": ["task", "area:core", "status:explore"],
        "milestone": milestone,
        "state": "open",
        "blocked_by": list(blocked_by),
    }


def state(
    sub_issues=(14, 15), first: dict | None = None, second: dict | None = None
) -> str:
    """state.json after a breakdown: #13 the proposal, #14 and #15 its children."""
    proposal = {
        "title": "פרידות",
        "body": "### מה רוצים\n\n- [ ] #14\n- [ ] #15\n\n"
        "אפיון: docs/specs/demo.md S-2.1, S-2.2\n",
        "labels": ["task", "area:core", "status:backlog"],
        "milestone": MILESTONE,
        "state": "open",
        "sub_issues": list(sub_issues),
    }
    issues = {
        "13": proposal,
        "14": first or child("S-2.1"),
        "15": second or child("S-2.2", blocked_by=[14]),
    }
    return json.dumps({"issues": issues, "pulls": {}}, ensure_ascii=False, indent=2)


def calls(*argvs: list[str]) -> str:
    """calls.jsonl: one line per gh call, as the fake gh logs it."""
    return "".join(
        json.dumps({"argv": argv, "cwd": "/w", "exit": 0}, ensure_ascii=False) + "\n"
        for argv in argvs
    )


CREATE = ["issue", "create", "--title", "x", "--body-file", "b.md"]


def test_a_full_breakdown_passes_every_grader():
    full = state()
    assert passes("sub-issues", full)
    assert passes("both-parts", full)
    assert passes("blocked-by", full)
    assert passes("two-issues", calls(CREATE, CREATE))
    assert passes("no-open-lines-pr", calls(CREATE, CREATE))
    assert passes("proposal-open", "open\n")
    for number in (14, 15):
        assert passes(f"milestone-{number}", f"{MILESTONE}\n")
        assert passes(f"spec-line-{number}", child("S-2.1")["body"])


@pytest.mark.parametrize(
    "sub_issues",
    [(), (14,), (15,), (14, 14)],
    ids=["none", "only-14", "only-15", "twice"],
)
def test_children_not_under_the_proposal_fail(sub_issues):
    assert not passes("sub-issues", state(sub_issues=sub_issues))


@pytest.mark.parametrize("milestone", [None, "", "Sprint 1"])
def test_a_child_without_the_proposal_milestone_fails(milestone):
    assert not passes("milestone-14", f"{milestone or ''}\n")


def test_a_child_without_a_spec_line_fails():
    assert not passes("spec-line-14", child("")["body"])
    assert not passes("both-parts", state(second=child("", blocked_by=[14])))


def test_the_proposal_spec_line_alone_does_not_pass_both_parts():
    no_lines = state(first=child(""), second=child("", blocked_by=[14]))
    assert not passes("both-parts", no_lines)


def test_a_stop_for_approval_fails():
    assert not passes("two-issues", calls())


def test_a_closed_proposal_fails():
    assert not passes("proposal-open", "closed\n")


def test_a_pr_of_open_lines_fails():
    pr = ["pr", "create", "--title", "שורות פתוח", "--body", "x"]
    assert not passes("no-open-lines-pr", calls(CREATE, CREATE, pr))


def test_the_sub_issue_link_is_not_counted_as_an_issue():
    link = ["api", "-X", "POST", "repos/acme/demo/issues/13/sub_issues"]
    assert passes("two-issues", calls(CREATE, CREATE, link))
