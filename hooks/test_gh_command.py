"""gh_command.py: every guard reads a gh command the same way (S-3.14)."""

import shlex

import gh_command
import pytest


@pytest.mark.parametrize(
    ("command", "options", "positional"),
    [
        ("--body --auto 5", [("--body", "--auto")], ["5"]),
        ("-b -R 5", [("-b", "-R")], ["5"]),
        ("-sR a/b 5", [("-s", None), ("-R", "a/b")], ["5"]),
        ("-sRa/b 5", [("-s", None), ("-R", "a/b")], ["5"]),
        ("-sbx 5", [("-s", None), ("-b", "x")], ["5"]),
        ("-sd 5", [("-s", None), ("-d", None)], ["5"]),
        ("--repo=a/b --squash 5", [("--repo", "a/b"), ("--squash", None)], ["5"]),
        ("5 -- -t x", [], ["5", "-t", "x"]),
        ("-XPUT pulls/5/merge", [("-X", "PUT")], ["pulls/5/merge"]),
        ("- 5", [], ["-", "5"]),
    ],
)
def test_split_options(command, options, positional):
    arguments = gh_command.split_options(shlex.split(command))
    assert list(arguments.options) == options
    assert list(arguments.positional) == positional
    assert arguments.is_complete


@pytest.mark.parametrize("command", ["5 --body", "5 -b", "5 -sR", "pulls/5 -X"])
def test_option_without_value_is_not_complete(command):
    assert not gh_command.split_options(shlex.split(command)).is_complete


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("gh pr merge 5 --squash", (5, None, False, False, True)),
        ("gh pr merge -sR a/b 5", (5, "a/b", False, False, True)),
        ("gh pr merge 5 -sRa/b", (5, "a/b", False, False, True)),
        ("gh -R a/b pr merge 5", (5, "a/b", False, False, True)),
        ("gh pr merge 5 --body --auto", (5, None, False, False, True)),
        ("gh pr merge 5 -b --auto", (5, None, False, False, True)),
        ("gh pr merge 5 --auto --squash", (5, None, True, False, True)),
        ("gh pr merge 5 -st x", (5, None, False, True, True)),
        ("gh pr merge 5 -b -t", (5, None, False, False, True)),
        ("gh pr merge 5 --body", (5, None, False, False, False)),
        ("gh pr merge 5 --auto=false", (5, None, False, False, True)),
        ("gh pr merge 5 --auto=true", (5, None, True, False, True)),
        ("gh pr merge 5 -st", (5, None, False, True, False)),
        ("gh pr merge 5 --subject", (5, None, False, True, False)),
        ("gh pr merge claude/issue-5-x", (None, None, False, False, True)),
        ("env A=1 gh pr merge 5", (5, None, False, False, True)),
    ],
)
def test_pr_merge(command, expected):
    merge = gh_command.pr_merge(shlex.split(command))
    number, repo, is_auto, sets_subject, is_complete = expected
    assert merge == gh_command.PrMerge(number, repo, is_auto, sets_subject, is_complete)


@pytest.mark.parametrize(
    "command", ["gh pr view 5", "git merge 5", "gh api pulls/5/merge", ""]
)
def test_not_a_pr_merge(command):
    assert gh_command.pr_merge(shlex.split(command)) is None


@pytest.mark.parametrize(
    ("word", "expected"),
    [("--body", True), ("--body=x", False), ("-sb", True), ("-sbx", False),
     ("-sR", True), ("--squash", False), ("5", False), ("-", False)],
)  # fmt: skip
def test_takes_next_word(word, expected):
    assert gh_command.takes_next_word(word) is expected
