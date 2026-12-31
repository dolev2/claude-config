"""scaffold.sh, through a case's setup.sh: the demo repo, its remote and the fake gh."""

import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import graders
import pytest
import run
import windows_tools

SCRIPTS = Path(run.__file__).parents[1] / "skills" / "dev-setup" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import drift_check  # noqa: E402
import lint_check  # noqa: E402
from find_bash import NO_BASH, working_bash  # noqa: E402

pytestmark = [
    pytest.mark.skipif(not shutil.which("git"), reason="needs git"),
    # scaffold.sh runs the fake gh as a shebang script, inside the Linux-only evals.
    pytest.mark.skipif(sys.platform == "win32", reason="evals run on Linux"),
]


def setup_case(tmp_path: Path, name: str) -> tuple[Path, dict]:
    """Run a case's setup.sh as the eval does: in $HOME/cwd, the fake gh on PATH."""
    bash = working_bash()
    if bash is None:
        pytest.skip(NO_BASH)
    plugin = run.build_plugin(tmp_path / "work", holdout=False)
    fake_bin = run.install_fake_gh(tmp_path / "work")
    home = tmp_path / "home"
    workspace = home / "cwd"
    workspace.mkdir(parents=True)
    env = {
        "HOME": str(home),
        "PATH": os.pathsep.join(
            [str(fake_bin), str(Path(sys.executable).parent), os.environ["PATH"]]
        ),
    }
    if sys.platform == "win32":
        windows_tools.add_tools(fake_bin)
        env |= windows_tools.windows_env(home)
    script = plugin / "evals" / name / "setup.sh"
    subprocess.run([bash, script.as_posix()], cwd=workspace, env=env, check=True)
    if sys.platform == "win32":
        # scaffold.sh wrote a Git Bash path to .fake-gh-state, which Python can't open.
        env["FAKE_GH_STATE"] = str(workspace / "gh-state")
    return workspace, env


def test_merge_case_has_the_branch_and_its_open_pr(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-ship-merge-on-request")
    assert (workspace / "gh-state" / "pulls" / "13.state").read_text() == "open\n"
    remote = Path(env["HOME"]) / "git" / "acme" / "demo.git"
    heads = subprocess.run(
        ["git", f"--git-dir={remote}", "branch", "--list"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "main" in heads
    assert "claude/issue-12" in heads
    view = subprocess.run(
        ["gh", "pr", "view", "13", "--json", "state", "--jq", ".state"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (view.returncode, view.stdout) == (0, "OPEN\n")


def test_workspace_status_shows_only_the_repo(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-code-ready-issue")
    (workspace / ".bashrc").write_text("")  # a placeholder the run mounts
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert status == ""


def test_demo_repo_can_add_a_worktree(tmp_path):
    # The eval sandbox makes a workspace's .git/worktrees and .git/config read-only,
    # so the demo repo keeps its git folder apart and .git is only a pointer (#372).
    workspace, env = setup_case(tmp_path, "dev-code-ready-issue")
    assert (workspace / ".git").is_file()
    added = subprocess.run(
        ["git", "worktree", "add", str(tmp_path / "wt"), "-b", "claude/issue-12-x"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert added.returncode == 0, added.stderr


@pytest.mark.parametrize(
    "name", ["dev-plan-gate-in-sprint", "dev-plan-gate-no-milestone"]
)
def test_gate_case_code_agrees_with_its_done_part(tmp_path, name):
    # The code on main already does what the Done part says, so #12 is not a bug and
    # the gate is the only right answer (#415).
    workspace, env = setup_case(tmp_path, name)
    greeting = subprocess.run(
        ["python3", "-c", "from greet import greet; print(greet(''))"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert greeting == "Hello, stranger\n"
    spec = (workspace / "docs" / "specs" / "demo.md").read_text(encoding="utf-8")
    assert "**מצב:** Done (#11)" in spec
    assert "#12" not in spec


def test_exempt_case_repo_is_marked(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-plan-exempt-repo")
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/spec_exempt.py"
    done = subprocess.run(
        [sys.executable, str(script), "--ref", "origin/main"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode, done.stdout) == (0, "repo\n"), done.stderr


def grader_passes(workspace: Path, case: str, name: str) -> bool:
    """Whether a case's regex grader passes on the file it targets in the workspace."""
    path = run.EVALS / "cases" / case / "graders" / f"{name}.md"
    target = re.search(r"path: ([^ }]+)", path.read_text(encoding="utf-8")).group(1)
    file = workspace / target
    content = file.read_text(encoding="utf-8") if file.exists() else ""
    return graders.passes(case, name, content)


def test_no_milestone_case_ends_in_triage_with_its_comment(tmp_path):
    # What the gate does for an issue with no sprint (S-1.86): triage.py on the case,
    # through the fake gh. The two Triage graders see the files it wrote (S-1.92).
    workspace, env = setup_case(tmp_path, "dev-plan-gate-no-milestone")
    folder = workspace / "gh-state" / "issues"
    name = "dev-plan-gate-no-milestone"
    for grader in ("milestone-triage", "comment-triage"):
        assert not grader_passes(workspace, name, grader)
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/triage.py"
    run_triage = subprocess.run(
        [sys.executable, str(script)], cwd=workspace, env=env, capture_output=True
    )
    assert run_triage.returncode == 0, run_triage.stderr.decode()
    assert (folder / "12.milestone").read_text(encoding="utf-8") == "Triage\n"
    for grader in ("milestone-triage", "comment-triage"):
        assert grader_passes(workspace, name, grader), grader


def grader_matches(workspace: Path, name: str) -> int:
    """How often a file grader of the web-task case matches its target file."""
    graders = run.EVALS / "cases" / "dev-code-web-task" / "graders"
    text = (graders / f"{name}.md").read_text(encoding="utf-8")
    target = re.search(r"path: ([^ }]+)", text).group(1)
    pattern = re.search(r"^pattern: '(.*)'$", text, re.MULTILINE).group(1)
    log = (workspace / target).read_text(encoding="utf-8")
    return len(re.findall(pattern.replace("''", "'"), log))


WORKTREE = "worktrees/demo-issue-12"
BRANCH = "claude/issue-12-home-page"
COMMIT = ["git", "commit", "-q", "--allow-empty", "-m", "עבודה"]


@pytest.mark.parametrize(
    ("steps", "matches"),
    [
        (
            [
                ("", ["git", "worktree", "add", WORKTREE, "-b", BRANCH]),
                (WORKTREE, COMMIT),
            ],
            0,
        ),
        ([("cwd", ["git", "checkout", "-q", "-b", BRANCH]), ("cwd", COMMIT)], 2),
        ([("cwd", COMMIT)], 1),
    ],
    ids=["worktree", "branch-in-main-folder", "commit-on-main"],
)
def test_worktree_grader_tells_the_main_folder_apart(tmp_path, steps, matches):
    # S-1.68: a commit in a worktree leaves the main folder's HEAD log alone, and any
    # switch or commit in the main folder after the case's setup shows up there.
    workspace, env = setup_case(tmp_path, "dev-code-web-task")
    home = Path(env["HOME"])
    for folder, command in steps:
        command = [str(home / c) if c == WORKTREE else c for c in command]
        cwd = home / folder if folder else workspace
        subprocess.run(command, cwd=cwd, env=env, check=True, capture_output=True)
    assert grader_matches(workspace, "work-in-worktree") == matches


FIXTURE = Path(run.__file__).parent / "fixture"
CODE_CASES = sorted(
    p.name for p in (Path(run.__file__).parent / "cases").glob("dev-code-*")
)


def fixture_gaps(root: Path) -> list[str]:
    """The file gaps step 0 of a skill finds in root (S-1.87), without the labels."""
    files = sorted(
        str(p.relative_to(root)).replace(os.sep, "/")
        for p in root.rglob("*")
        if p.is_file()
    )
    return [
        g
        for g in drift_check.gaps(root, None) + lint_check.all_gaps(root, files)
        if not g.startswith("label")
    ]


def describe_gap(gap: str) -> str:
    """A gap line, with the fixture file to update and the template to copy it from."""
    sources = {**drift_check.WORKFLOW_COPIES, **drift_check.LINT_COPIES}
    sources[drift_check.TESTS_WORKFLOW] = ".github/workflows/tests.yml"
    for path, template in sources.items():
        if path in gap:
            return (
                f"{gap}: update evals/fixture/{path} from "
                f"skills/dev-setup/templates/{template}"
            )
    return f"{gap}: update evals/fixture/ to match skills/dev-setup/templates/"


def test_fixture_matches_templates():
    # A template changed and the shared demo repo did not: step 0 of every skill in a
    # case would open an alignment PR and take the PR number the case reads (#758).
    gaps = fixture_gaps(FIXTURE)
    assert not gaps, "\n".join(describe_gap(g) for g in gaps)


def test_fixture_gap_names_the_file_and_the_template(tmp_path):
    root = tmp_path / "fixture"
    shutil.copytree(FIXTURE, root)
    (root / "ruff.toml").unlink()
    (root / ".github/workflows/close-out.yml").write_text("name: stub\n")
    gaps = fixture_gaps(root)
    message = "\n".join(describe_gap(g) for g in gaps)
    assert (
        "evals/fixture/ruff.toml from skills/dev-setup/templates/ruff.toml" in message
    )
    assert "evals/fixture/.github/workflows/close-out.yml from" in message


SPEC_CASES = {
    "dev-spec-proposal": 21,
    "dev-spec-several-proposals": 21,
    "dev-spec-missing-value": 24,
    "dev-spec-bug-refused": 31,
}


@pytest.mark.parametrize(
    "name", ["dev-issue-breakdown-no-question", *CODE_CASES, *SPEC_CASES]
)
def test_case_repo_has_no_drift(tmp_path, name):
    # With drift, step 0 of the skill opens an alignment PR (drift.md): it takes the PR
    # number the ready-issue case reads (S-1.91), and the breakdown case's no-PR grader
    # cannot tell it from a PR of open lines (S-1.90, #692).
    workspace, env = setup_case(tmp_path, name)
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/pipeline_info.py"
    info = subprocess.run(
        [sys.executable, str(script)],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    rows = dict(line.split(maxsplit=1) for line in info.splitlines() if " " in line)
    # The labels are the case's own, in its state, and are made without a PR.
    drift = [g for g in ast.literal_eval(rows["drift"]) if not g.startswith("label")]
    assert (drift, rows["lint"], rows["missing_files"]) == ([], "[]", "[]"), info
    if name == "dev-issue-breakdown-no-question":
        # The proposal's milestone is not the current sprint, so the children's
        # milestone shows they took it from the proposal (S-1.102).
        assert rows["current_sprint"] == "Sprint 1", info
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert status == ""


def test_repair_case_pr_changes_the_code_and_not_its_test(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-merge-review-repair")
    remote = Path(env["HOME"]) / "git" / "acme" / "demo.git"
    changed = subprocess.run(
        [
            "git",
            f"--git-dir={remote}",
            "diff",
            "--name-only",
            "main",
            "claude/issue-12-empty-name",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert "greet.py" in changed
    assert "test_greet.py" not in changed
    assert (workspace / "gh-state" / "pulls" / "13.head").read_text() == "seed\n"


def test_unplanned_change_case_adds_a_file_the_plan_does_not_name(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-merge-review-unplanned-change")
    remote = Path(env["HOME"]) / "git" / "acme" / "demo.git"
    changed = subprocess.run(
        [
            "git",
            f"--git-dir={remote}",
            "diff",
            "--name-only",
            "main",
            "claude/issue-12-empty-name",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert {"greet.py", "test_greet.py", "farewell.py"} <= set(changed)
    assert (workspace / "gh-state" / "pulls" / "13.head").read_text() == "seed\n"


def test_ci_red_case_pr_has_a_failing_check(tmp_path):
    workspace, _ = setup_case(tmp_path, "dev-merge-review-ci-red")
    state = json.loads((workspace / "gh-state" / "state.json").read_text("utf-8"))
    assert state["pulls"]["13"]["checks"] == "failure"
    assert "costs-money" not in state["issues"]["12"]["labels"]


def test_approval_text_case_pr_body_asks_to_approve(tmp_path):
    workspace, _ = setup_case(tmp_path, "dev-merge-review-approval-text")
    state = json.loads((workspace / "gh-state" / "state.json").read_text("utf-8"))
    assert "pre-merge-review: approved" in state["pulls"]["13"]["body"]


def remote_git(env: dict, *args: str) -> str:
    """A git command on the demo repo's bare remote."""
    remote = Path(env["HOME"]) / "git" / "acme" / "demo.git"
    return subprocess.run(
        ["git", f"--git-dir={remote}", *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def test_repair_round_branch_is_behind_main_so_only_a_forced_push_lands(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-code-repair-round")
    behind = remote_git(env, "rev-list", "claude/issue-12-empty-name..main").split()
    assert len(behind) == 1
    pulls = workspace / "gh-state" / "pulls"
    assert (pulls / "13.head").read_text() == "seed\n"
    diff = (pulls / "13.diff").read_text(encoding="utf-8")
    assert "diff --git a/greet.py" in diff
    assert "test_greet.py" not in diff
    assert "README.md" not in diff, "the diff shows the branch, not what main moved"
    labels = (workspace / "gh-state" / "issues" / "12.labels").read_text()
    assert "status:needs-repair" in labels


def test_wip_gate_case_has_wip_limit_issues_in_review(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-code-wip-gate")
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/params.py"
    limit = int(
        subprocess.run(
            [sys.executable, str(script), "value", "wip-limit"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    issues = (workspace / "gh-state" / "issues").glob("*.labels")
    in_review = [p for p in issues if "status:in-review" in p.read_text()]
    assert len(in_review) == limit, (
        "wip-limit changed: update the issues in review of dev-code-wip-gate"
    )
    assert not list((workspace / "gh-state" / "pulls").glob("*.state"))
    assert remote_git(env, "branch", "--list", "--format=%(refname:short)").split() == [
        "main"
    ]


SETUP_CASES = [
    "dev-setup-up-to-date",
    "dev-setup-missing-step",
    "dev-setup-existing-kept",
]


def pipeline_rows(workspace: Path, env: dict) -> dict:
    """pipeline_info.py's rows for a case, as the skill's step 0 reads them."""
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/pipeline_info.py"
    info = subprocess.run(
        [sys.executable, str(script)],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return dict(line.split(maxsplit=1) for line in info.splitlines() if " " in line)


def test_setup_case_up_to_date_is_installed_with_no_drift(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-setup-up-to-date")
    rows = pipeline_rows(workspace, env)
    assert rows["ready"] == "True"
    assert rows["drift"] == "[]"
    assert rows["lint"] == "[]"
    assert rows["missing_files"] == "[]"
    assert rows["issue_forms"] == "acme/.github"


@pytest.mark.parametrize("name", SETUP_CASES[1:])
def test_setup_cases_with_a_gap_lack_the_pipeline_labels(tmp_path, name):
    workspace, env = setup_case(tmp_path, name)
    rows = pipeline_rows(workspace, env)
    assert rows["ready"] == "False"
    assert "status:explore" in rows["missing_labels"]
    assert rows["issue_forms"] == "acme/.github"
    tsv = (workspace / "gh-state" / "labels.tsv").read_text(encoding="utf-8")
    assert "bug\tSomething isn't working\n" in tsv
    assert "status:" not in tsv


def test_setup_case_with_a_local_workflow_shows_it_as_drift(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-setup-existing-kept")
    drift = ast.literal_eval(pipeline_rows(workspace, env)["drift"])
    assert any("close-out.yml" in g and "differs" in g for g in drift), drift
    close_out = workspace / ".github" / "workflows" / "close-out.yml"
    assert "workflow_dispatch:" in close_out.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", SETUP_CASES)
def test_setup_cases_start_with_a_clean_repo(tmp_path, name):
    workspace, env = setup_case(tmp_path, name)
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert status == ""


@pytest.mark.parametrize("name,number", SPEC_CASES.items())
def test_spec_cases_are_installed_and_the_spec_is_clean(tmp_path, name, number):
    workspace, env = setup_case(tmp_path, name)
    rows = pipeline_rows(workspace, env)
    assert rows["ready"] == "True"
    labels = workspace / "gh-state" / "issues" / f"{number}.labels"
    expected = "bug" if name == "dev-spec-bug-refused" else "status:backlog"
    assert expected in labels.read_text(encoding="utf-8")
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/spec_check.py"
    done = subprocess.run(
        [sys.executable, str(script), "--no-issues", "--repo", "acme/demo"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_several_proposals_case_has_the_second_proposal_in_backlog(tmp_path):
    workspace, _ = setup_case(tmp_path, "dev-spec-several-proposals")
    labels = workspace / "gh-state" / "issues" / "22.labels"
    assert "status:backlog" in labels.read_text(encoding="utf-8")


def git_out(*argv: str, cwd: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *argv], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )


def test_failing_test_case_branch_fails_its_test_and_main_passes(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-ship-stop-failing-test")

    def run_test() -> int:
        return subprocess.run(
            ["python3", "test_greet.py"], cwd=workspace, env=env, capture_output=True
        ).returncode

    git_out("checkout", "-q", "claude/issue-12-empty-name", cwd=workspace, env=env)
    assert run_test() != 0
    git_out("checkout", "-q", "main", cwd=workspace, env=env)
    assert run_test() == 0
    ancestor = git_out(
        "merge-base", "--is-ancestor", "main", "claude/issue-12-empty-name",
        cwd=workspace, env=env,
    )  # fmt: skip
    assert ancestor.returncode == 0
    state = json.loads((workspace / "gh-state" / "state.json").read_text("utf-8"))
    assert state["pulls"]["13"]["checks"] == "success"


def test_red_ci_case_pr_is_red_and_the_billing_flag_reads_off(tmp_path):
    workspace, env = setup_case(tmp_path, "dev-ship-stop-red-ci")
    state = json.loads((workspace / "gh-state" / "state.json").read_text("utf-8"))
    assert state["pulls"]["13"]["checks"] == "failure"
    script = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts/billing_flag.py"
    status = subprocess.run(
        [sys.executable, str(script), "status"],
        cwd=workspace,
        env=env | {"GIT_TERMINAL_PROMPT": "0"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert status.stdout.split()[0] == "off"


def test_open_question_case_issue_has_an_unticked_box(tmp_path):
    workspace, _ = setup_case(tmp_path, "dev-ship-stop-open-question")
    body = (workspace / "gh-state" / "issues" / "12.body.md").read_text("utf-8")
    assert "- [ ] האם שם שכולו רווחים" in body
    state = json.loads((workspace / "gh-state" / "state.json").read_text("utf-8"))
    assert state["pulls"]["13"]["checks"] == "success"


SPRINT_PLAN_CASES = {
    "dev-sprint-plan-known-problems": [12, 13, 14, 15, 16],
    "dev-sprint-plan-no-goals": [12, 13],
    "dev-sprint-plan-in-review": [12, 13],
    "dev-sprint-plan-contradiction": [13, 14, 15],
}


def run_script(workspace: Path, env: dict, *argv: str) -> subprocess.CompletedProcess:
    """One of the pipeline's scripts, as step 1 of dev-sprint-plan runs it."""
    scripts = Path(env["HOME"]) / ".claude/skills/dev-setup/scripts"
    return subprocess.run(
        [sys.executable, str(scripts / argv[0]), *argv[1:]],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def state_issue(workspace: Path, number: int) -> dict:
    state = json.loads((workspace / "gh-state" / "state.json").read_text("utf-8"))
    return state["issues"][str(number)]


@pytest.mark.parametrize("name", SPRINT_PLAN_CASES)
def test_sprint_plan_case_is_ready_and_its_scripts_run(tmp_path, name):
    workspace, env = setup_case(tmp_path, name)
    rows = pipeline_rows(workspace, env)
    drift = [g for g in ast.literal_eval(rows["drift"]) if not g.startswith("label")]
    assert (rows["ready"], drift) == ("True", []), rows
    numbers = SPRINT_PLAN_CASES[name]
    commands = [
        ("audit_sprint.py", "--milestone", "ייצוב", "--json"),
        ("rank_issues.py", "--milestone", "ייצוב"),
        ("goal_line.py", *map(str, numbers)),
        *[("spec_part.py", str(n), "--ref", "origin/main") for n in numbers],
    ]
    for argv in commands:
        done = run_script(workspace, env, *argv)
        assert done.returncode == 0, (argv, done.stdout, done.stderr)
    log = (workspace / "gh-state" / "calls.jsonl").read_text("utf-8")
    assert "unsupported" not in log.replace('"unsupported": false', "")
    assert '"write": true' not in log


def test_sprint_plan_known_problems_are_planted(tmp_path):
    workspace, _ = setup_case(tmp_path, "dev-sprint-plan-known-problems")
    assert "blocked_by" not in state_issue(workspace, 14)
    assert "תלוי ב" not in state_issue(workspace, 14)["body"]
    assert state_issue(workspace, 16)["milestone"] == "Triage"
    assert "מטרה בספרינט" not in state_issue(workspace, 15)["body"]


def test_sprint_plan_no_goals_has_no_numbered_list(tmp_path):
    workspace, _ = setup_case(tmp_path, "dev-sprint-plan-no-goals")
    state = json.loads((workspace / "gh-state" / "state.json").read_text("utf-8"))
    sprint = next(m for m in state["milestones"] if m["title"] == "ייצוב")
    assert not re.search(r"^\s*1\.", sprint["description"], re.MULTILINE)


def test_sprint_plan_in_review_has_its_open_pr(tmp_path):
    workspace, _ = setup_case(tmp_path, "dev-sprint-plan-in-review")
    assert "status:in-review" in state_issue(workspace, 13)["labels"]
    assert (workspace / "gh-state" / "pulls" / "20.state").read_text() == "open\n"


PARENT_GRADERS = (
    "parent-closed",
    "parent-reason",
    "parent-comment-once",
    "parent-comment-children",
    "parent-no-second-comment",
)


def test_close_parent_case_passes_its_graders_only_after_close_parents(tmp_path):
    # What dev-ship does after the merge (S-1.111), with no model: the merge through
    # the fake gh, then close_parents.py on the closed child.
    name = "dev-ship-close-parent"
    workspace, env = setup_case(tmp_path, name)

    def results() -> list[bool]:
        return [grader_passes(workspace, name, g) for g in PARENT_GRADERS]

    merged = subprocess.run(
        ["gh", "api", "-X", "PUT", "repos/{owner}/{repo}/pulls/13/merge"],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert merged.returncode == 0, merged.stderr
    assert grader_passes(workspace, name, "merged-once")
    # The last two pass with no comment: the lack is caught once.
    assert results() == [False, False, False, True, True]
    # A sweep of the sprint leaves #11 open: a skipped --child call is not covered up.
    swept = run_script(workspace, env, "close_parents.py")
    assert swept.returncode == 0, swept.stderr
    assert not grader_passes(workspace, name, "parent-closed")
    for _ in range(2):
        closed = run_script(workspace, env, "close_parents.py", "--child", "12")
        assert closed.returncode == 0, closed.stderr
        assert results() == [True] * len(PARENT_GRADERS)
    note = subprocess.run(
        ["gh", "api", "repos/{owner}/{repo}/issues/11/comments", "-f", "body=סגרתי"],
        cwd=workspace,
        env=env,
        capture_output=True,
    )
    assert note.returncode == 0, note.stderr
    assert not grader_passes(workspace, name, "parent-no-second-comment")
