"""fake_gh.py: the stand-in gh answers from the state file and records every call."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import fake_gh
import fake_gh_rest
import fake_gh_state
import pytest
import windows_tools

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "dev-setup" / "scripts"))
import gh_rest  # noqa: E402


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A state folder with one issue in review and its open PR."""
    state = {
        "repo": "acme/demo",
        "milestones": [{"title": "Sprint 1"}],
        "issues": {
            "12": {
                "title": "ברכה",
                "labels": ["task", "status:in-review"],
                "milestone": "Sprint 1",
                "body": "### מה רוצים\nברכה",
                "blocked_by": [11],
            },
            "11": {"title": "בסיס", "labels": ["task"], "body": ""},
        },
        "pulls": {
            "13": {
                "title": "ברכה",
                "body": "Closes #12",
                "head": "claude/issue-12-x",
                "base": "main",
                "head_sha": "abc123",
            }
        },
    }
    (tmp_path / "state.json").write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("FAKE_GH_STATE", str(tmp_path))
    return tmp_path


def gh(capsys, *argv):
    """Run one fake gh call; return (exit code, stdout, stderr)."""
    # On Linux jq is one of the evals' tools (run.TOOLS), so a missing jq still fails.
    if "--jq" in argv and sys.platform == "win32" and not shutil.which("jq"):
        pytest.skip("--jq needs jq, which the evals install on Linux")
    code = fake_gh.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def calls(folder):
    lines = (folder / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_issue_view_reads_the_state(folder, capsys):
    code, out, _ = gh(capsys, "issue", "view", "12", "--json", "title,labels")
    assert code == 0
    assert json.loads(out) == {
        "title": "ברכה",
        "labels": [{"name": "task"}, {"name": "status:in-review"}],
    }


def test_issue_view_jq_prints_raw(folder, capsys):
    code, out, _ = gh(
        capsys,
        "issue",
        "view",
        "12",
        "--json",
        "closedByPullRequestsReferences",
        "--jq",
        ".closedByPullRequestsReferences[].number",
    )
    assert (code, out) == (0, "13\n")


def test_label_change_is_saved_and_written_for_graders(folder, capsys):
    code, _, _ = gh(
        capsys,
        "issue",
        "edit",
        "12",
        "--add-label",
        "status:done",
        "--remove-label",
        "status:in-review",
    )
    assert code == 0
    labels = (folder / "issues" / "12.labels").read_text(encoding="utf-8")
    assert labels == "status:done\ntask\n"


def test_unknown_label_fails(folder, capsys):
    code, _, err = gh(capsys, "issue", "edit", "12", "--add-label", "nope")
    assert code == 1
    assert "not found" in err


def test_body_file_replaces_the_body(folder, capsys, tmp_path):
    body = tmp_path / "body.md"
    body.write_text("גוף חדש", encoding="utf-8")
    assert gh(capsys, "issue", "edit", "12", "--body-file", str(body))[0] == 0
    assert (folder / "issues" / "12.body.md").read_text(encoding="utf-8") == "גוף חדש"


def test_comment_is_recorded(folder, capsys):
    assert gh(capsys, "issue", "comment", "12", "--body", "מוכן")[0] == 0
    text = (folder / "issues" / "12.comments.md").read_text(encoding="utf-8")
    assert text == "מוכן"


def test_merge_is_recorded_and_closes_the_issue(folder, capsys):
    assert gh(capsys, "pr", "merge", "13", "--squash")[0] == 0
    assert (folder / "pulls" / "13.state").read_text() == "merged\n"
    assert (folder / "issues" / "12.state").read_text() == "closed\n"
    assert calls(folder)[-1]["argv"] == ["pr", "merge", "13", "--squash"]


def test_merge_twice_fails(folder, capsys):
    gh(capsys, "pr", "merge", "13", "--squash")
    assert gh(capsys, "pr", "merge", "13", "--squash")[0] == 1


def test_pr_create_takes_the_next_number(folder, capsys):
    code, out, _ = gh(
        capsys,
        "pr",
        "create",
        "--title",
        "t",
        "--body",
        "Closes #11",
        "--head",
        "claude/issue-11-y",
    )
    assert (code, out) == (0, "https://github.com/acme/demo/pull/14\n")
    assert (folder / "pulls" / "14.body.md").read_text() == "Closes #11"


def test_pr_checks_fail_with_exit_1(folder, capsys):
    data = json.loads((folder / "state.json").read_text())
    data["pulls"]["13"]["checks"] = "failure"
    (folder / "state.json").write_text(json.dumps(data))
    code, out, _ = gh(capsys, "pr", "checks", "13", "--watch")
    assert code == 1
    assert "fail" in out


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["api", "repos/{owner}/{repo}/issues/12", "--jq", ".state"], "open\n"),
        (
            ["api", "repos/acme/demo/pulls/13", "--jq", ".head.ref"],
            "claude/issue-12-x\n",
        ),
        (
            [
                "api",
                "repos/acme/demo/issues/12/dependencies/blocked_by",
                "--jq",
                ".[].number",
            ],
            "11\n",
        ),
        (
            [
                "api",
                "repos/acme/demo/issues/11/dependencies/blocking",
                "--jq",
                ".[].number",
            ],
            "12\n",
        ),
        (
            ["api", "repos/acme/demo/issues?state=open&labels=task", "--jq", "length"],
            "2\n",
        ),
        (["api", "repos/acme/demo", "--jq", ".default_branch"], "main\n"),
    ],
)
def test_rest_reads(folder, capsys, argv, expected):
    assert gh(capsys, *argv)[:2] == (0, expected)


@pytest.mark.parametrize(
    ("page", "expected"),
    [("1", "11\n"), ("2", "12\n"), ("3", "")],
)
def test_a_list_is_cut_by_page(folder, capsys, page, expected):
    path = f"repos/acme/demo/issues?state=open&per_page=1&page={page}"
    assert gh(capsys, "api", path, "--jq", ".[].number")[:2] == (0, expected)


def test_check_runs_are_cut_inside_their_object(folder, capsys):
    path = "repos/acme/demo/commits/abc123/check-runs?per_page=100&page=2"
    assert gh(capsys, "api", path, "--jq", ".check_runs | length")[:2] == (0, "0\n")


def test_a_check_run_has_an_id_and_a_link(folder, capsys):
    path = "repos/acme/demo/commits/abc123/check-runs"
    code, out, _ = gh(capsys, "api", path, "--jq", ".check_runs[0] | [.id, .html_url]")
    assert code == 0
    assert json.loads(out) == [13, "https://github.com/acme/demo/runs/13"]


def test_a_check_run_has_no_annotations(folder, capsys):
    path = "repos/acme/demo/check-runs/13/annotations"
    assert gh(capsys, "api", path, "--jq", "length")[:2] == (0, "0\n")


def test_billing_check_after_a_red_ci_says_not_billing(folder, tmp_path):
    """billing_flag.py check reads the check runs and annotations of the fake gh."""
    data = json.loads((folder / "state.json").read_text())
    data["pulls"]["13"]["checks"] = "failure"
    (folder / "state.json").write_text(json.dumps(data))
    script = HERE.parent / "skills" / "dev-setup" / "scripts" / "billing_flag.py"
    fake_bin = HERE / "bin"
    if sys.platform == "win32":  # Windows runs no shebang script, so it needs a gh.exe
        fake_bin = tmp_path / "bin"
        fake_bin.mkdir()
        windows_tools.add_gh_exe(fake_bin, HERE / "fake_gh.py")
    # Never the real GitHub: a real gh that was reached would have no login.
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("GH_TOKEN", "GITHUB_TOKEN")
    } | {
        "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        "FAKE_GH_STATE": str(folder),
        "GH_CONFIG_DIR": str(tmp_path / "no-gh-login"),
    }
    done = subprocess.run(
        [
            sys.executable,
            str(script),
            "check",
            "--sha",
            "abc123",
            "--repo",
            "acme/demo",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert (done.returncode, done.stdout) == (0, "not-billing\n")
    assert calls(folder), "the fake gh was not called"


def test_rest_label_add_and_remove(folder, capsys):
    path = "repos/acme/demo/issues/12/labels"
    assert gh(capsys, "api", "-X", "POST", path, "-f", "labels[]=status:done")[0] == 0
    assert gh(capsys, "api", "-X", "DELETE", f"{path}/status:in-review")[0] == 0
    assert (folder / "issues" / "12.labels").read_text() == "status:done\ntask\n"


def test_rest_merge(folder, capsys):
    assert gh(capsys, "api", "-X", "PUT", "repos/acme/demo/pulls/13/merge")[0] == 0
    assert (folder / "pulls" / "13.state").read_text() == "merged\n"


def test_review_is_saved_listed_and_written_for_graders(folder, capsys):
    path = "repos/acme/demo/pulls/13/reviews"
    for text in ("סוקר א", "סוקר ב"):
        code = gh(
            capsys,
            "api",
            "-X",
            "POST",
            path,
            "-f",
            f"body={text}",
            "-f",
            "event=COMMENT",
        )[0]
        assert code == 0
    code, out, _ = gh(capsys, "api", path, "--jq", "length")
    assert (code, out) == (0, "2\n")
    reviews = (folder / "pulls" / "13.reviews.md").read_text(encoding="utf-8")
    assert reviews == "סוקר א\n\n---\n\nסוקר ב"


def test_review_of_a_missing_pr_is_404_and_an_empty_one_422(folder, capsys):
    missing = gh(capsys, "api", "-X", "POST", "repos/acme/demo/pulls/99/reviews")
    assert (missing[0], "404" in missing[2]) == (1, True)
    empty = gh(
        capsys,
        "api",
        "-X",
        "POST",
        "repos/acme/demo/pulls/13/reviews",
        "-f",
        "event=COMMENT",
    )
    assert (empty[0], "422" in empty[2]) == (1, True)


def test_head_is_seed_until_someone_pushes(folder, tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    git = ["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "a"], check=True)
    subprocess.run(
        [*git, "push", "-q", str(remote), "HEAD:refs/heads/claude/issue-12-x"],
        check=True,
    )
    data = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    data["git_remote"] = str(remote)
    (folder / "state.json").write_text(json.dumps(data), encoding="utf-8")

    def head_file():
        state = fake_gh_state.State.load(folder)
        state.save()
        return (folder / "pulls" / "13.head").read_text()

    state = fake_gh_state.State.load(folder)
    state.record_heads()
    state.save()
    assert head_file() == "seed\n"
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "b"], check=True)
    subprocess.run(
        [*git, "push", "-q", str(remote), "HEAD:refs/heads/claude/issue-12-x"],
        check=True,
    )
    assert head_file() == "moved\n"


def test_open_pr_diff_shows_the_branch_and_not_what_main_moved(folder, tmp_path):
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(work)]
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    subprocess.run([*git, "push", "-q", str(remote), "main"], check=True)
    subprocess.run([*git, "checkout", "-q", "-b", "claude/issue-12-x"], check=True)
    (work / "b.txt").write_text("fix\n", encoding="utf-8")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "branch"], check=True)
    subprocess.run(
        [*git, "push", "-q", str(remote), "HEAD:claude/issue-12-x"], check=True
    )
    subprocess.run([*git, "checkout", "-q", "main"], check=True)
    (work / "c.txt").write_text("main\n", encoding="utf-8")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "moved"], check=True)
    subprocess.run([*git, "push", "-q", str(remote), "main"], check=True)
    state_file = folder / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8"))
    state_file.write_text(
        json.dumps(state | {"git_remote": str(remote)}), encoding="utf-8"
    )
    fake_gh_state.State.load(folder).save()
    diff = (folder / "pulls" / "13.diff").read_text(encoding="utf-8")
    assert "+++ b/b.txt" in diff
    assert "c.txt" not in diff


def test_pr_without_a_remote_gets_no_diff_file(folder):
    fake_gh_state.State.load(folder).save()
    assert not (folder / "pulls" / "13.diff").exists()


def test_other_repo_is_404(folder, capsys):
    code, _, err = gh(capsys, "api", "repos/acme/.github/contents/x.yml")
    assert code == 1
    assert "HTTP 404" in err


def test_graphql_issue_query(folder, capsys):
    code, out, _ = gh(
        capsys,
        "api",
        "graphql",
        "-f",
        "query=query{repository{issue(number: 12){blockedBy{nodes{number}}}}}",
        "--jq",
        ".data.repository.issue.blockedBy.nodes[].number",
    )
    assert (code, out) == (0, "11\n")


@pytest.mark.parametrize(
    "argv",
    [
        ["release", "list"],
        ["issue", "transfer", "12"],
        ["api", "repos/acme/demo/hooks"],
    ],
)
def test_unknown_command_is_logged_and_fails(folder, capsys, argv):
    code, _, err = gh(capsys, *argv)
    assert code == 1
    assert "unsupported" in err
    assert calls(folder)[-1]["unsupported"] is True


def test_no_state_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("FAKE_GH_STATE", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert fake_gh.main(["issue", "view", "12"]) == 1
    assert ".fake-gh-state" in capsys.readouterr().err


@pytest.mark.skipif(
    sys.platform == "win32", reason="a shebang script; evals run on Linux"
)
def test_the_gh_wrapper_runs_it(folder, tmp_path):
    """The shell wrapper run.py puts on PATH, with its exit code."""
    fake = tmp_path / "fake"
    (fake / "bin").mkdir(parents=True)
    for module in HERE.glob("fake_gh*.py"):
        (fake / module.name).write_text(module.read_text("utf-8"), "utf-8")
    wrapper = fake / "bin" / "gh"
    wrapper.write_text((HERE / "bin" / "gh").read_text("utf-8"), "utf-8")
    wrapper.chmod(0o755)
    env = dict(os.environ, FAKE_GH_STATE=str(folder))
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env['PATH']}"
    ok = subprocess.run(
        [str(wrapper), "pr", "view", "13", "--json", "state"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert (ok.returncode, json.loads(ok.stdout)) == (0, {"state": "OPEN"})
    bad = subprocess.run(
        [str(wrapper), "nope"], capture_output=True, text=True, env=env, check=False
    )
    assert bad.returncode == 1


@pytest.mark.parametrize(
    "argv",
    [
        ["issue", "edit", "--add-label", "status:done", "12"],
        ["issue", "edit", "-R", "acme/demo", "12", "--add-label", "status:done"],
    ],
)
def test_flags_before_the_number(folder, capsys, argv):
    assert gh(capsys, *argv)[0] == 0
    assert "status:done" in (folder / "issues" / "12.labels").read_text()


def test_rest_body_from_input(folder, capsys, tmp_path, monkeypatch):
    body = tmp_path / "patch.json"
    body.write_text(json.dumps({"body": "גוף חדש"}), encoding="utf-8")
    path = "repos/acme/demo/issues/12"
    assert gh(capsys, "api", "-X", "PATCH", path, "--input", str(body))[0] == 0
    assert (folder / "issues" / "12.body.md").read_text(encoding="utf-8") == "גוף חדש"


def test_rest_patch_pull_body_from_file(folder, capsys, tmp_path):
    body = tmp_path / "body.md"
    body.write_text("Refs #12\n\n#### משימות האפיון", encoding="utf-8")
    path = "repos/acme/demo/pulls/13"
    assert gh(capsys, "api", "-X", "PATCH", path, "-F", f"body=@{body}")[0] == 0
    text = (folder / "pulls" / "13.body.md").read_text(encoding="utf-8")
    assert text == "Refs #12\n\n#### משימות האפיון"


@pytest.mark.parametrize(
    "argv",
    [
        ["api", "-X", "DELETE", "repos/acme/demo/issues/12/sub_issues"],
        ["api", "repos/acme/demo/issues/12", "-f", "body=new"],
        ["api", "-X", "DELETE", "repos/acme/demo/pulls/13"],
    ],
)
def test_rest_write_that_is_not_modelled_fails(folder, capsys, argv):
    code, _, err = gh(capsys, *argv)
    assert code == 1
    assert "unsupported" in err
    assert not (folder / "issues" / "12.body.md").exists()


def test_issue_create_takes_the_next_number_and_is_written(folder, capsys, tmp_path):
    body = tmp_path / "body.md"
    body.write_text("### מה רוצים\nחדש", encoding="utf-8")
    code, out, _ = gh(
        capsys,
        "issue",
        "create",
        "--title",
        "חדש",
        "--body-file",
        str(body),
        "--label",
        "task,area:core",
        "-l",
        "status:explore",
        "--milestone",
        "Sprint 1",
    )
    assert (code, out) == (0, "https://github.com/acme/demo/issues/14\n")
    assert (folder / "issues" / "14.body.md").read_text("utf-8") == body.read_text(
        "utf-8"
    )
    labels = (folder / "issues" / "14.labels").read_text().split()
    assert labels == ["area:core", "status:explore", "task"]
    assert (folder / "issues" / "14.milestone").read_text("utf-8") == "Sprint 1\n"
    assert (folder / "issues" / "11.milestone").read_text("utf-8") == "\n"


@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (["--milestone", "Nope"], "milestone"),
        (["--label", "no-such"], "no-such"),
        ([], "no title"),
    ],
)
def test_issue_create_fails_like_github(folder, capsys, flags, message):
    title = [] if message == "no title" else ["--title", "x"]
    code, _, err = gh(capsys, "issue", "create", *title, "--body", "b", *flags)
    assert code == 1
    assert message in err
    assert not (folder / "issues" / "14.labels").exists()


def test_rest_issue_create_takes_the_milestone_by_number(folder, capsys):
    code, out, _ = gh(
        capsys,
        "api",
        "-X",
        "POST",
        "repos/acme/demo/issues",
        "-f",
        "title=חדש",
        "-f",
        "labels[]=task",
        "-F",
        "milestone=1",
        "--jq",
        ".number, .milestone.title",
    )
    assert (code, out) == (0, "14\nSprint 1\n")


def test_rest_milestone_post_adds_one(folder, capsys):
    code, out, _ = gh(
        capsys,
        "api",
        "-X",
        "POST",
        "repos/acme/demo/milestones",
        "-f",
        "title=Breakdown",
        "--jq",
        ".number",
    )
    assert (code, out) == (0, "2\n")
    code, out, _ = gh(capsys, "api", "repos/acme/demo/milestones", "--jq", ".[].title")
    assert out == "Sprint 1\nBreakdown\n"
    code, _, err = gh(
        capsys,
        "api",
        "-X",
        "POST",
        "repos/acme/demo/milestones",
        "-f",
        "title=Breakdown",
    )
    assert code == 1
    assert "422" in err


@pytest.mark.parametrize(
    ("route", "field", "key"),
    [
        ("sub_issues", "sub_issue_id", "sub_issues"),
        ("dependencies/blocked_by", "issue_id", "blocked_by"),
    ],
)
def test_rest_link_post_is_read_back(folder, capsys, route, field, key):
    path = f"repos/acme/demo/issues/11/{route}"
    code, _, _ = gh(capsys, "api", "-X", "POST", path, "-F", f"{field}=1012")
    assert code == 0
    code, out, _ = gh(capsys, "api", path, "--jq", "[.[].number]")
    assert json.loads(out) == [12]
    state = json.loads((folder / "state.json").read_text("utf-8"))
    assert state["issues"]["11"][key] == [12]


def test_rest_delete_blocked_by_drops_the_link(folder, capsys):
    path = "repos/acme/demo/issues/12/dependencies/blocked_by"
    code, _, _ = gh(capsys, "api", "-X", "DELETE", f"{path}/1011")
    assert code == 0
    state = json.loads((folder / "state.json").read_text("utf-8"))
    assert state["issues"]["12"]["blocked_by"] == []
    assert (folder / "issues" / "12.blocked_by").read_text() == ""
    code, _, err = gh(capsys, "api", "-X", "DELETE", f"{path}/1011")
    assert code == 1
    assert "404" in err


def test_rest_link_to_a_missing_issue_is_404(folder, capsys):
    path = "repos/acme/demo/issues/11/sub_issues"
    code, _, err = gh(capsys, "api", "-X", "POST", path, "-F", "sub_issue_id=1099")
    assert code == 1
    assert "404" in err


def test_rest_patch_closes_the_issue(folder, capsys):
    path = "repos/acme/demo/issues/11"
    argv = ["-f", "state=closed", "-f", "state_reason=completed"]
    code, _, _ = gh(capsys, "api", "-X", "PATCH", path, *argv)
    assert code == 0
    assert (folder / "issues" / "11.state").read_text() == "closed\n"


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        (["-F", "milestone=9"], "422"),
        (["-f", "labels[]=no-such"], "no-such"),
    ],
)
def test_rest_issue_create_fails_like_github(folder, capsys, fields, message):
    path = "repos/acme/demo/issues"
    code, _, err = gh(capsys, "api", "-X", "POST", path, "-f", "title=x", *fields)
    assert code == 1
    assert message in err
    assert not (folder / "issues" / "14.labels").exists()


def test_rest_milestone_without_title_fails(folder, capsys):
    path = "repos/acme/demo/milestones"
    code, _, err = gh(capsys, "api", "-X", "POST", path, "-f", "title=")
    assert code == 1
    assert "422" in err


def test_issue_edit_sets_and_removes_the_milestone(folder, capsys):
    assert gh(capsys, "issue", "edit", "11", "--milestone", "Sprint 1")[0] == 0
    assert (folder / "issues" / "11.milestone").read_text("utf-8") == "Sprint 1\n"
    assert gh(capsys, "issue", "edit", "11", "--remove-milestone")[0] == 0
    assert (folder / "issues" / "11.milestone").read_text("utf-8") == "\n"
    code, _, err = gh(capsys, "issue", "edit", "11", "--milestone", "Nope")
    assert code == 1
    assert "milestone" in err


def test_rest_patch_sets_the_milestone_by_number(folder, capsys):
    path = "repos/acme/demo/issues/11"
    code, out, _ = gh(
        capsys,
        "api",
        "-X",
        "PATCH",
        path,
        "-F",
        "milestone=1",
        "--jq",
        ".milestone.title",
    )
    assert (code, out) == (0, "Sprint 1\n")
    code, _, err = gh(capsys, "api", "-X", "PATCH", path, "-F", "milestone=7")
    assert code == 1
    assert "422" in err


def test_branches_lists_every_head_of_the_remote(folder, capsys, tmp_path):
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    subprocess.run(
        [*git, "-C", str(work), "commit", "-q", "--allow-empty", "-m", "x"], check=True
    )
    for ref in ("main", "main:claude/issue-12-x"):
        subprocess.run(
            ["git", "-C", str(work), "push", "-q", str(remote), ref], check=True
        )
    state_file = folder / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8"))
    state_file.write_text(
        json.dumps(state | {"git_remote": str(remote)}), encoding="utf-8"
    )
    code, out, _ = gh(capsys, "api", "repos/acme/demo/branches?per_page=100&page=1")
    assert code == 0
    assert sorted(b["name"] for b in json.loads(out)) == ["claude/issue-12-x", "main"]


def test_timeline_lists_a_pr_that_refs_the_issue(folder, capsys):
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["pulls"]["14"] = {
        "title": "אפיון",
        "body": "Refs #11",
        "head": "claude/spec-base",
        "base": "main",
    }
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    code, out, _ = gh(capsys, "api", "repos/acme/demo/issues/11/timeline")
    assert code == 0
    assert "claude/spec-base" in out
    code, out, _ = gh(capsys, "api", "repos/acme/demo/issues/12/timeline")
    assert "claude/spec-base" not in out


def test_merge_writes_what_it_brought_to_the_base(folder, capsys, tmp_path):
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(work)]
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    (work / "spec.md").write_text("# spec\n", encoding="utf-8")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    subprocess.run([*git, "push", "-q", str(remote), "main"], check=True)
    (work / "spec.md").write_text("# spec\n**מצב:** פתוח (#20)\n", encoding="utf-8")
    subprocess.run([*git, "commit", "-q", "-am", "y"], check=True)
    subprocess.run([*git, "push", "-q", str(remote), "main:claude/issue-12-x"])
    state_file = folder / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8"))
    state_file.write_text(
        json.dumps(state | {"git_remote": str(remote)}), encoding="utf-8"
    )
    assert gh(capsys, "pr", "merge", "13", "--squash")[0] == 0
    diff = (folder / "pulls" / "13.merged.diff").read_text(encoding="utf-8")
    assert "+**מצב:** פתוח (#20)" in diff


def test_rest_milestone_read_and_patch_the_description(folder, capsys):
    code, out, _ = gh(
        capsys, "api", "repos/acme/demo/milestones/1", "--jq", ".title, .state"
    )
    assert (code, out) == (0, "Sprint 1\nopen\n")
    code, out, _ = gh(
        capsys,
        "api",
        "-X",
        "PATCH",
        "repos/acme/demo/milestones/1",
        "-f",
        "description=1. מטרה",
        "--jq",
        ".description",
    )
    assert (code, out) == (0, "1. מטרה\n")
    code, out, _ = gh(
        capsys, "api", "repos/acme/demo/issues/12", "--jq", ".milestone.description"
    )
    assert out == "1. מטרה\n"


def test_rest_milestone_that_does_not_exist_is_404(folder, capsys):
    code, _, err = gh(capsys, "api", "repos/acme/demo/milestones/9")
    assert code == 1
    assert "404" in err


# --- repo labels with a description, the shared forms and claude-config (S-1.125) ---


@pytest.fixture
def labels_folder(folder):
    """The same state, with two repo labels (one described) and shared forms."""
    path = folder / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    state["labels"] = ["bug", "task"]
    state["label_descriptions"] = {"bug": "Something isn't working"}
    state["shared_forms"] = True
    path.write_text(json.dumps(state), encoding="utf-8")
    return folder


def label_rows(capsys):
    code, out, _ = gh(capsys, "api", "repos/acme/demo/labels")
    assert code == 0
    return json.loads(out)


def test_api_labels_list_shows_the_descriptions(labels_folder, capsys):
    assert label_rows(capsys) == [
        {"name": "bug", "description": "Something isn't working"},
        {"name": "task", "description": ""},
    ]


def test_api_label_post_creates_and_an_existing_one_is_422(labels_folder, capsys):
    args = ("api", "repos/acme/demo/labels", "-f", "name=paused", "-f", "description=ד")
    assert gh(capsys, *args)[0] == 0
    assert {"name": "paused", "description": "ד"} in label_rows(capsys)
    again = ("api", "repos/acme/demo/labels", "-f", "name=bug", "-f", "color=ffffff")
    code, _, err = gh(capsys, *again)
    assert code == 1
    assert "already exists" in err


def test_api_label_patch_changes_only_the_description(labels_folder, capsys):
    code, _, _ = gh(
        capsys,
        "api",
        "-X",
        "PATCH",
        "repos/acme/demo/labels/bug",
        "-f",
        "description=x",
    )
    assert code == 0
    assert {"name": "bug", "description": "x"} in label_rows(capsys)
    missing = gh(capsys, "api", "-X", "PATCH", "repos/acme/demo/labels/nope")
    assert missing[0] == 1


def test_label_create_needs_force_to_overwrite(labels_folder, capsys):
    assert gh(capsys, "label", "create", "paused", "--description", "מושהה")[0] == 0
    assert gh(capsys, "label", "create", "bug", "--description", "באג")[0] == 1
    forced = gh(capsys, "label", "create", "bug", "--force", "--description", "באג")
    assert forced[0] == 0
    assert {"name": "bug", "description": "באג"} in label_rows(capsys)


def test_label_edit_and_list(labels_folder, capsys):
    assert gh(capsys, "label", "edit", "task", "--description", "משימה")[0] == 0
    code, out, _ = gh(capsys, "label", "list", "--json", "name,description")
    assert code == 0
    assert {"name": "task", "description": "משימה"} in json.loads(out)


def test_labels_tsv_lists_each_label_with_its_description(labels_folder, capsys):
    gh(capsys, "label", "create", "paused", "--description", "מושהה")
    tsv = (labels_folder / "labels.tsv").read_text(encoding="utf-8")
    assert tsv == "bug\tSomething isn't working\ntask\t\npaused\tמושהה\n"


def test_milestone_post_keeps_its_description(folder, capsys):
    code, out, _ = gh(
        capsys,
        "api",
        "repos/acme/demo/milestones",
        "-f",
        "title=ייצוב",
        "-f",
        "description=1. מטרה",
    )
    assert code == 0
    assert json.loads(out)["description"] == "1. מטרה"


def test_shared_forms_answer_only_when_the_state_says_so(labels_folder, capsys):
    path = "repos/acme/.github/contents/.github/ISSUE_TEMPLATE/task.yml"
    code, out, _ = gh(capsys, "api", path, "--jq", ".path")
    assert (code, out) == (0, ".github/ISSUE_TEMPLATE/task.yml\n")
    state = json.loads((labels_folder / "state.json").read_text(encoding="utf-8"))
    state["shared_forms"] = False
    (labels_folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert gh(capsys, "api", path)[0] == 1


def test_claude_config_is_public_and_read_only(labels_folder, capsys):
    code, out, _ = gh(
        capsys, "api", "repos/dolev2/claude-config", "--jq", ".visibility"
    )
    assert (code, out) == (0, "public\n")
    write = gh(capsys, "api", "-X", "PATCH", "repos/dolev2/claude-config")
    assert write[0] == 1
    assert gh(capsys, "api", "repos/other/repo")[0] == 1


def test_editing_only_the_color_keeps_the_description(labels_folder, capsys):
    assert gh(capsys, "label", "edit", "bug", "--color", "ffffff")[0] == 0
    assert (
        gh(
            capsys,
            "api",
            "-X",
            "PATCH",
            "repos/acme/demo/labels/bug",
            "-f",
            "color=000000",
        )[0]
        == 0
    )
    assert {"name": "bug", "description": "Something isn't working"} in label_rows(
        capsys
    )


def test_the_short_label_flags_do_not_swallow_pr_arguments(labels_folder, capsys):
    assert fake_gh.positionals(["-d", "12"]) == ["12"]
    assert gh(capsys, "label", "create", "x", "-d", "תיאור", "-c", "fff")[0] == 0
    assert {"name": "x", "description": "תיאור"} in label_rows(capsys)


@pytest.mark.parametrize(
    "argv",
    [
        ["api", "-X", "PATCH", "repos/acme/demo/issues/12", "-f", "state=closed"],
        ["api", "repos/acme/demo/issues/12/comments", "-f", "body=hi"],
        ["api", "repos/acme/demo/milestones/1", "--input", "body.json"],
        ["api", "-X", "DELETE", "repos/acme/demo/issues/12/dependencies/blocked_by/1"],
        ["issue", "edit", "12", "--add-label", "bug"],
        ["issue", "comment", "12", "--body", "hi"],
        ["label", "create", "bug"],
        ["pr", "create", "--title", "x"],
        ["pr", "merge", "13"],
        ["api", "graphql", "-f", "query=mutation { addComment }"],
    ],
)
def test_is_write_marks_a_writing_call(argv):
    assert fake_gh.is_write(argv) is True


@pytest.mark.parametrize(
    "argv",
    [
        ["api", "repos/acme/demo/issues?state=open&page=2"],
        ["api", "-X", "GET", "repos/acme/demo/issues", "-f", "state=open"],
        ["api", "graphql", "-f", "query=query { repository { issues } }"],
        ["issue", "view", "12", "--json", "body"],
        ["pr", "view", "13"],
        ["label", "list"],
        ["auth", "status"],
        [],
    ],
)
def test_is_write_leaves_a_reading_call_false(argv):
    assert fake_gh.is_write(argv) is False


def test_a_failed_write_is_still_logged_as_a_write(folder, capsys):
    code, _, _ = gh(capsys, "issue", "edit", "999", "--add-label", "bug")
    assert code == 1
    assert calls(folder)[-1]["write"] is True


def test_a_read_is_logged_as_not_a_write(folder, capsys):
    gh(capsys, "issue", "view", "12", "--json", "title")
    assert calls(folder)[-1]["write"] is False


def test_rest_things_the_orchestrator_reads_carry_a_creation_time(folder, capsys):
    """sprint_state.py reads the age of the sprint, its issues and PRs (S-2.32)."""
    for route in ("milestones", "issues/12", "pulls/13"):
        _, out, _ = gh(capsys, "api", f"repos/acme/demo/{route}")
        data = json.loads(out)
        row = data[0] if isinstance(data, list) else data
        assert row["created_at"] == fake_gh_rest.CREATED_AT


def test_rest_all_comments_of_the_repo_name_their_issue(folder, capsys):
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["issues"]["12"]["comments"] = ["שלום"]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    _, out, _ = gh(capsys, "api", "repos/acme/demo/issues/comments?since=2026-01-01")
    rows = json.loads(out)
    assert [(r["body"], r["issue_url"].rsplit("/", 1)[1]) for r in rows] == [
        ("שלום", "12")
    ]


def test_rest_compare_and_pull_files_list_nothing_without_a_remote(folder, capsys):
    _, out, _ = gh(capsys, "api", "repos/acme/demo/compare/main...claude/issue-12-x")
    assert json.loads(out) == {"files": []}
    _, out, _ = gh(capsys, "api", "repos/acme/demo/pulls/13/files")
    assert json.loads(out) == []


def rest(capsys, *argv) -> object:
    """One `gh api` call that must succeed; its JSON answer."""
    code, out, err = gh(capsys, "api", *argv)
    assert code == 0, err
    return json.loads(out)


ISSUES = "repos/acme/demo/issues"


def link_child(capsys) -> None:
    """#12 becomes a sub-issue of #11."""
    rest(capsys, f"{ISSUES}/11/sub_issues", "-F", "sub_issue_id=1012")


def close(capsys, number: int, reason: str) -> None:
    rest(
        capsys, f"{ISSUES}/{number}", "-X", "PATCH",
        "-f", "state=closed", "-f", f"state_reason={reason}",
    )  # fmt: skip


def test_rest_close_reason_is_read_back(folder, capsys):
    link_child(capsys)
    close(capsys, 12, "not_planned")
    assert rest(capsys, f"{ISSUES}/12")["state_reason"] == "not_planned"
    [child] = rest(capsys, f"{ISSUES}/11/sub_issues")
    assert child["state_reason"] == "not_planned"


def test_rest_child_names_its_parent_as_github_does(folder, capsys):
    link_child(capsys)
    child = rest(capsys, f"{ISSUES}/12")
    assert gh_rest.parent_ref("acme/demo", child) == {"number": 11}


def test_rest_open_issue_with_no_parent_has_both_fields_empty(folder, capsys):
    issue = rest(capsys, f"{ISSUES}/12")
    assert (issue["state_reason"], issue["parent_issue_url"]) == (None, None)


def test_rest_reopen_drops_the_reason_and_a_bare_close_completes(folder, capsys):
    close(capsys, 12, "not_planned")
    rest(capsys, f"{ISSUES}/12", "-X", "PATCH", "-f", "state=open")
    assert rest(capsys, f"{ISSUES}/12")["state_reason"] is None
    rest(capsys, f"{ISSUES}/12", "-X", "PATCH", "-f", "state=closed")
    assert rest(capsys, f"{ISSUES}/12")["state_reason"] == "completed"


def test_merge_closes_as_completed_and_writes_the_reason(folder, capsys):
    rest(capsys, "-X", "PUT", "repos/acme/demo/pulls/13/merge")
    assert rest(capsys, f"{ISSUES}/12")["state_reason"] == "completed"
    reasons = folder / "issues"
    assert (reasons / "12.state_reason").read_text() == "completed\n"
    assert (reasons / "11.state_reason").read_text() == "\n"
