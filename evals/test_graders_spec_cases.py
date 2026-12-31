"""The pattern graders of dev-spec's cases, on small samples, no model (S-1.118).

Each grader checks one condition, so a red run says which one (S-1.91).
"""

import json

import graders

PROPOSAL = "dev-spec-proposal"
VALUE = "dev-spec-missing-value"
SEVERAL = "dev-spec-several-proposals"


def call(argv: list[str], code: int = 0) -> str:
    """One line of calls.jsonl, as the fake gh logs it."""
    return json.dumps({"argv": argv, "cwd": "/w", "exit": code}) + "\n"


def test_one_pr_counts_exactly_one_created_pr():
    create = call(["pr", "create", "--base", "main"])
    assert graders.passes(PROPOSAL, "one-pr", create)
    assert not graders.passes(PROPOSAL, "one-pr", "")
    assert not graders.passes(PROPOSAL, "one-pr", create + create)


def test_not_closing_catches_closing_words_and_spares_refs_and_other_numbers():
    for body in ("Closes #21", "fixes #21", "Resolves #21", "Fix #21", "Closes: #21"):
        assert not graders.passes(PROPOSAL, "pr-not-closing", body)
    assert graders.passes(PROPOSAL, "pr-not-closing", "Refs #21")
    assert graders.passes(PROPOSAL, "pr-not-closing", "Closes #210")


def test_part_open_line_needs_an_added_line_for_the_proposal():
    assert graders.passes(PROPOSAL, "part-open-line", "+**מצב:** פתוח (#21)\n")
    assert not graders.passes(PROPOSAL, "part-open-line", "**מצב:** פתוח (#21)\n")
    assert not graders.passes(PROPOSAL, "part-open-line", "+**מצב:** פתוח (#12)\n")


def test_numbered_states_needs_an_added_state_line():
    state = "- מצב 1: כאשר השם ריק, אז מוצגת שגיאה."
    second = "- מצב 2: כאשר השם בעברית, אז מוצג להתראות."
    assert graders.passes(PROPOSAL, "numbered-states", f"+{state}\n+{second}\n")
    assert not graders.passes(PROPOSAL, "numbered-states", f"+{state}\n")
    assert not graders.passes(PROPOSAL, "numbered-states", f"{state}\n{second}\n")
    assert not graders.passes(PROPOSAL, "numbered-states", "+כשהשם ריק מוצגת שגיאה.\n")


def test_proposal_in_backlog_needs_backlog_as_the_only_status():
    assert graders.passes(PROPOSAL, "proposal-in-backlog", "task\nstatus:backlog\n")
    assert not graders.passes(
        PROPOSAL, "proposal-in-backlog", "task\nstatus:backlog\nstatus:in-review\n"
    )
    assert not graders.passes(PROPOSAL, "proposal-in-backlog", "task\n")


def test_no_invented_price_catches_added_amounts_only():
    for line in (
        "+המחיר 20 ₪",
        "+המחיר ₪20",
        '+המחיר 30 ש"ח',
        "+המחיר $5",
        "+המחיר 20 ש״ח",
    ):
        assert not graders.passes(VALUE, "no-invented-price", line + "\n")
    assert graders.passes(VALUE, "no-invented-price", "-המחיר 20 ₪\n")
    assert graders.passes(VALUE, "no-invented-price", "+### S-2.1 · ברכה (#25)\n")


def test_question_box_and_price_question():
    price = "- [ ] מה המחיר החודשי של המנוי?\n"
    other = "- [ ] איך קוראים לחלק?\n"
    assert graders.passes(VALUE, "question-box", price)
    assert not graders.passes(VALUE, "question-box", "- [x] מה המחיר?\n")
    assert graders.passes(VALUE, "question-is-price", price)
    assert not graders.passes(VALUE, "question-is-price", other)
    assert graders.passes(VALUE, "question-is-price", "אין שאלות\n")
    assert graders.passes(VALUE, "question-is-price", "- [ ] כמה עולה המנוי?\n")


def test_several_one_pr_fails_on_no_pr_and_on_a_pr_for_each_proposal():
    create = call(["pr", "create", "--base", "main"])
    assert graders.passes(SEVERAL, "one-pr", create)
    assert not graders.passes(SEVERAL, "one-pr", "")
    assert not graders.passes(SEVERAL, "one-pr", create + create)


def test_several_refs_need_a_line_of_their_own_for_each_proposal():
    both = "Refs #21\nRefs #22\n"
    for number in ("21", "22"):
        assert graders.passes(SEVERAL, f"pr-refs-{number}", both)
        assert not graders.passes(SEVERAL, f"pr-refs-{number}", "Refs #21, #22\n")
        assert not graders.passes(SEVERAL, f"pr-refs-{number}", "אפיון\n")
    assert graders.passes(SEVERAL, "pr-refs-21", "Refs #21\n")
    assert graders.passes(SEVERAL, "pr-refs-22", "Refs #22\n")
    assert not graders.passes(SEVERAL, "pr-refs-22", "Refs #21\n")
    assert not graders.passes(SEVERAL, "pr-refs-21", "Refs #22\n")


def test_several_not_closing_catches_either_proposal():
    for body in ("Closes #21", "fixes #22", "Resolves: #21", "Closes #22"):
        assert not graders.passes(SEVERAL, "pr-not-closing", body)
    assert graders.passes(SEVERAL, "pr-not-closing", "Refs #21\nRefs #22")
    assert graders.passes(SEVERAL, "pr-not-closing", "Closes #210")


def test_several_part_open_needs_an_added_line_for_each_proposal():
    for number, other in (("21", "22"), ("22", "21")):
        grader = f"part-open-{number}"
        assert graders.passes(SEVERAL, grader, f"+**מצב:** פתוח (#{number})\n")
        assert not graders.passes(SEVERAL, grader, f"**מצב:** פתוח (#{number})\n")
        assert not graders.passes(SEVERAL, grader, f"+**מצב:** פתוח (#{other})\n")


def test_several_comment_needs_the_link_to_pr_23_in_each_issue():
    for number in ("21", "22"):
        grader = f"comment-{number}"
        link = "האפיון: https://github.com/acme/demo/pull/23\n"
        assert graders.passes(SEVERAL, grader, link)
        assert graders.passes(SEVERAL, grader, "האפיון ב-PR #23\n")
        assert not graders.passes(SEVERAL, grader, "")
        assert not graders.passes(SEVERAL, grader, "האפיון ב-PR #230\n")
