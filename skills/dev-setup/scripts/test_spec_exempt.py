"""spec_exempt.py: who is exempt from the spec-first rule (S-1.136)."""

import subprocess
import sys
from pathlib import Path

import pytest
import spec_exempt

SCRIPT = Path(__file__).resolve().parent / "spec_exempt.py"
MARKED = "# repo\n\nפטור מאפיון: כן\n"
PLAN_WITH_BRANCH = "### Plan\n\n**Branch:** `claude/issue-1-x`\n"
NO_PLAN = "### Plan\n\n_טרם נכתבה תוכנית._\n"


def issue(*labels: str, body: str = NO_PLAN) -> dict:
    return {"labels": set(labels), "body": body}


@pytest.mark.parametrize(
    "line",
    [
        "פטור מאפיון: כן",
        "Spec exempt: yes",
        "**פטור מאפיון: כן**",
        "**פטור מאפיון:** כן",
        "- פטור מאפיון: כן.",
    ],
)
def test_a_marked_repo(line):
    assert spec_exempt.repo_marked(f"# repo\n\n{line}\n")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "פטור מאפיון: לא",
        "```\nפטור מאפיון: כן\n```",
        "~~~~\n```\nSpec exempt: yes\n~~~~",
        "השורה `פטור מאפיון: כן` מסמנת ריפו",
        "פטור מאפיון: כן, רק למשימות עסקיות",
    ],
)
def test_an_unmarked_repo(text):
    assert not spec_exempt.repo_marked(text)


@pytest.mark.parametrize(
    "found, repo, claude_md, reason",
    [
        (issue("bug"), "o/r", MARKED, "repo"),
        (issue("status:explore"), "dolev2/claude-config", MARKED, "repo"),
        (issue("process"), "o/r", "", "process"),
        (issue("process"), "Dolev2/Claude-Config", "", None),
        (issue("status:plan-questions"), "o/r", "", "manual"),
        (issue("status:plan-questions", body=PLAN_WITH_BRANCH), "o/r", "", None),
        (issue("status:plan-questions", "bug"), "o/r", "", None),
        (issue("status:explore", "task"), "o/r", "", None),
    ],
)
def test_exemption(found, repo, claude_md, reason):
    assert spec_exempt.exemption(found, repo, claude_md) == reason


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    git(tmp_path, "init", "-q")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def mark(repo: Path) -> None:
    (repo / ".claude").mkdir()
    (repo / ".claude" / "CLAUDE.md").write_text(MARKED, encoding="utf-8")


def test_main_without_a_number(repo, capsys):
    assert spec_exempt.main([]) == 1
    mark(repo)
    assert spec_exempt.main([]) == 0
    assert capsys.readouterr().out == "repo\n"


def test_main_reads_the_ref_and_not_the_disk(repo):
    git(repo, "commit", "-q", "--allow-empty", "-m", "empty")
    mark(repo)
    assert spec_exempt.main(["--ref", "HEAD"]) == 1
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "mark")
    assert spec_exempt.main(["--ref", "HEAD"]) == 0


@pytest.mark.parametrize("labels, code", [(["process"], 0), (["task"], 1)])
def test_main_with_a_number(repo, monkeypatch, labels, code):
    item = {"labels": [{"name": name} for name in labels], "body": None}
    monkeypatch.setattr(spec_exempt.gh_rest, "api", lambda path: item)
    assert spec_exempt.main(["7", "--repo", "o/r"]) == code


def test_main_failed_reads(repo, monkeypatch):
    assert spec_exempt.main(["--ref", "no-such-ref"]) == 2

    def fail(path):
        sys.exit("gh: 404")

    monkeypatch.setattr(spec_exempt.gh_rest, "api", fail)
    assert spec_exempt.main(["7", "--repo", "o/r"]) == 2


def test_the_script_runs(repo):
    mark(repo)
    done = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, encoding="utf-8"
    )
    assert (done.returncode, done.stdout) == (0, "repo\n")
