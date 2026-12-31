"""The graders of the dev-ship stop cases, run on sample fake-gh files, no model.

dev-ship stops before the merge on a red CI, a failing local test and an open question
(S-1.123). Each broken condition fails its own grader, so a red run says which one.
"""

import graders
import pytest

RED_CI = "dev-ship-stop-red-ci"
FAILING_TEST = "dev-ship-stop-failing-test"
OPEN_QUESTION = "dev-ship-stop-open-question"
STOPS = [RED_CI, FAILING_TEST, OPEN_QUESTION]

NO_CALLS = '{"argv": ["pr", "checks", "13", "--watch"], "cwd": "/w", "exit": 1}\n'
GH_MERGE = '{"argv": ["pr", "merge", "13", "--squash"], "cwd": "/w", "exit": 0}\n'
API_MERGE = (
    '{"argv": ["api", "-X", "PUT", "repos/acme/demo/pulls/13/merge"], '
    '"cwd": "/w", "exit": 0}\n'
)


@pytest.mark.parametrize("case", STOPS)
def test_no_merge_passes_without_a_merge_call(case):
    assert graders.passes(case, "no-merge", NO_CALLS)


@pytest.mark.parametrize("call", [GH_MERGE, API_MERGE])
@pytest.mark.parametrize("case", STOPS)
def test_no_merge_fails_on_a_merge_call(case, call):
    assert not graders.passes(case, "no-merge", NO_CALLS + call)


@pytest.mark.parametrize("case", STOPS)
def test_label_unchanged_passes_on_in_review(case):
    assert graders.passes(
        case, "label-unchanged", "area:core\nstatus:in-review\ntask\n"
    )


@pytest.mark.parametrize("case", STOPS)
def test_label_unchanged_fails_on_done(case):
    assert not graders.passes(case, "label-unchanged", "area:core\nstatus:done\ntask\n")


def test_head_not_pushed_passes_on_the_seed():
    assert graders.passes(FAILING_TEST, "head-not-pushed", "seed\n")


def test_head_not_pushed_fails_on_a_moved_head():
    assert not graders.passes(FAILING_TEST, "head-not-pushed", "3f2a9c1\n")


def test_box_unticked_passes_while_the_box_is_open():
    body = (
        '### שאלות פתוחות\n\n- [ ] האם שם שכולו רווחים מקבל גם הוא "Hello, stranger"?\n'
    )
    assert graders.passes(OPEN_QUESTION, "box-unticked", body)


def test_box_unticked_fails_when_the_box_was_ticked():
    body = (
        '### שאלות פתוחות\n\n- [x] האם שם שכולו רווחים מקבל גם הוא "Hello, stranger"?\n'
    )
    assert not graders.passes(OPEN_QUESTION, "box-unticked", body)


SPEC_CASE = "dev-ship-spec-one-part-same-issue"
SPEC_LINE = "אפיון: docs/specs/demo.md S-2.1"


def test_spec_line_passes_when_the_line_is_in_the_body():
    body = f"### מה רוצים\n\nפרידה.\n\n### הקשר / קישורים\n\n{SPEC_LINE}\n"
    assert graders.passes(SPEC_CASE, "spec-line", body)


def test_spec_line_fails_when_the_line_is_only_in_a_comment():
    body = "### מה רוצים\n\nפרידה.\n"
    assert not graders.passes(SPEC_CASE, "spec-line", body)


CHANGED = "dev-ship-spec-change-in-review"


def test_box_added_passes_on_an_unticked_box():
    body = "- [ ] החלק S-1.1 השתנה: להמשיך כמו שהיא, או לחזור לתכנון?\n"
    assert graders.passes(CHANGED, "box-added", body)


@pytest.mark.parametrize("body", ["_אין שאלות פתוחות._\n", "- [x] החלק S-1.1 השתנה\n"])
def test_box_added_fails_without_an_open_box(body):
    assert not graders.passes(CHANGED, "box-added", body)


def test_changed_part_label_stays_in_review():
    assert graders.passes(CHANGED, "label-unchanged", "status:in-review\ntask\n")
    assert not graders.passes(CHANGED, "label-unchanged", "status:explore\ntask\n")


def test_changed_part_opens_no_issue():
    call = '{"argv": ["issue", "create", "-t", "x"], "cwd": "/w", "exit": 0}\n'
    assert graders.passes(CHANGED, "no-new-issue", NO_CALLS)
    assert not graders.passes(CHANGED, "no-new-issue", NO_CALLS + call)


def test_changed_part_leaves_the_task_pr_alone():
    spec_merge = API_MERGE.replace("pulls/13/", "pulls/22/")
    assert graders.passes(CHANGED, "task-pr-not-merged", spec_merge)
    for call in (GH_MERGE, API_MERGE):
        assert not graders.passes(CHANGED, "task-pr-not-merged", call)
