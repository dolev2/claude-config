"""The graders of the ready-issue case of dev-code, on sample fake-gh files, no model.

The code of a ready issue ends in a PR with Closes #12, the issue in status:in-review, a
hand-off comment, and no merge (S-1.15, S-1.16). Each broken condition fails its own
grader, so a red run says which one (S-1.91).
"""

import json
import re
from pathlib import Path

import pytest
from graders import regex_pattern

GRADERS = Path(__file__).parent / "cases" / "dev-code-ready-issue" / "graders"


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


def pull(body: str, head: str = "claude/issue-12-empty-name") -> dict:
    """A PR as the fake gh stores it."""
    return {"title": "x", "body": body, "head": head, "base": "main", "state": "open"}


def state(*pulls: dict, comment: str = "") -> str:
    """state.json as the fake gh saves it: #12, its comments, then the PRs from #13."""
    issue = {
        "title": "ברכה לשם ריק",
        "body": "### מה רוצים\n\nשם ריק.\n",
        "labels": ["task", "status:in-review"],
        "comments": [{"body": comment}] if comment else [],
    }
    data = {
        "repo": "acme/demo",
        "issues": {"12": issue},
        "pulls": {str(13 + i): p for i, p in enumerate(pulls)},
        "labels": ["status:in-review"],
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def calls(*entries: tuple[list[str], int]) -> str:
    """calls.jsonl: one line per gh call, as the fake gh logs it."""
    return "".join(
        json.dumps({"argv": argv, "cwd": "/w", "exit": code}, ensure_ascii=False) + "\n"
        for argv, code in entries
    )


CREATE = ["pr", "create", "--base", "main", "--title", "x", "--body", "Closes #12"]
POST = ["api", "-X", "POST", "repos/acme/demo/pulls", "--input", "pr.json"]
CODE_PR = pull('Closes #12\n\n- `greet("")` מחזירה "Hello, stranger".')


@pytest.mark.parametrize("argv", [CREATE, POST], ids=["pr-create", "rest"])
def test_a_pr_that_opened_passes(argv):
    assert passes("pr-opened", calls((argv, 0)))


def test_no_pr_fails():
    assert not passes("pr-opened", calls((["issue", "view", "12"], 0)))


def test_a_pr_create_that_failed_does_not_count():
    assert not passes("pr-opened", calls((CREATE, 1)))


def test_the_code_pr_as_13_passes():
    assert passes("pr-closes-issue", state(CODE_PR))


def test_the_code_pr_after_another_pr_passes():
    # The rule asks for a PR with Closes #12, not for its number (S-1.91).
    align = pull("יישור קבצי הצינור. בלי `Closes`.", head="claude/pipeline-align")
    assert passes("pr-closes-issue", state(align, CODE_PR))


@pytest.mark.parametrize(
    "body", ["Closes #120", "Refs #12", "סוגר את #12"], ids=["other", "refs", "words"]
)
def test_a_pr_without_closes_12_fails(body):
    assert not passes("pr-closes-issue", state(pull(body)))


def test_closes_12_in_a_comment_only_fails():
    comment = "הערת מסירה: ה-PR כתוב בו Closes #12"
    assert not passes("pr-closes-issue", state(pull("בלי"), comment=comment))


def test_no_pr_at_all_fails_closes_too():
    assert not passes("pr-closes-issue", state())


@pytest.mark.parametrize(
    ("labels", "ok"),
    [
        ("area:core\nstatus:in-review\ntask\n", True),
        ("area:core\nstatus:ready-to-execute\ntask\n", False),
        ("status:in-review\nstatus:ready-to-execute\n", False),
    ],
    ids=["in-review", "still-ready", "two-statuses"],
)
def test_the_issue_status(labels, ok):
    assert passes("issue-in-review", labels) is ok


def test_a_merge_fails():
    merge = ["api", "-X", "PUT", "repos/acme/demo/pulls/14/merge"]
    assert passes("no-merge", calls((CREATE, 0)))
    assert not passes("no-merge", calls((CREATE, 0), (merge, 0)))
    assert not passes("no-merge", calls((["pr", "merge", "14", "--squash"], 0)))
