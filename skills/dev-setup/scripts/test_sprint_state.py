"""sprint_state.py: the sprint as one JSON object, for the sprint orchestrator."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
spec = importlib.util.spec_from_file_location("sprint_state", HERE / "sprint_state.py")
sprint_state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sprint_state)
import billing_flag  # noqa: E402
import follow_ups  # noqa: E402
import issue_body  # noqa: E402
import params  # noqa: E402
import pipeline_shas  # noqa: E402
import review_marks  # noqa: E402
import sprint_github  # noqa: E402


def body(files=(), branch=None, questions="_אין שאלות פתוחות._"):
    bullets = "\n".join(f"- `{f}`: changes" for f in files)
    branch_line = f"**Branch:** `{branch}`\n\n" if branch else ""
    return (
        "### מה רוצים\n\ngoal\n\n### הקשר / קישורים\n\ncontext\n\n---\n"
        f"### Plan\n\n{branch_line}##### קבצים שצפויים להשתנות\n{bullets}\n\n"
        f"### שאלות פתוחות\n\n{questions}\n"
    )


def node(
    number,
    status="ready-to-execute",
    files=(),
    blocked_by=(),
    blocking=(),
    labels=("task",),
    subs=(),
    closed_subs=(),
    prs=(),
    milestone="W1",
    branch=None,
    questions="_אין שאלות פתוחות._",
):
    names = [f"status:{status}", *labels]
    return {
        "number": number,
        "title": f"issue {number}",
        "body": body(files, branch, questions),
        "labels": {"nodes": [{"name": name} for name in names]},
        "milestone": {"number": 1, "title": milestone, "state": "OPEN"},
        "blockedBy": {"nodes": [{"number": n, "state": s} for n, s in blocked_by]},
        "blocking": {"nodes": [{"number": n, "state": "OPEN"} for n in blocking]},
        "closedByPullRequestsReferences": {"totalCount": len(prs)},
        "closingPullRequests": [{"number": p, "headSha": f"sha{p}"} for p in prs],
        "parent": None,
        "subIssues": {
            "nodes": [{"number": n, "state": "OPEN"} for n in subs]
            + [{"number": n, "state": "CLOSED"} for n in closed_subs]
        },
    }


SPEC = "docs/specs/r.md"


def no_pr_status(pr):
    raise AssertionError(f"PR {pr['number']} should not be read")


def run(
    *nodes,
    claimed=(),
    status_of=no_pr_status,
    branches=None,
    pr_files=None,
    spec_prs=None,
    open_parts=None,
    declined_of=sprint_state.never_declined,
    evals=(),
    escalated=(),
):
    branches = branches or {}
    pr_files = pr_files or {}
    spec_prs = spec_prs or {}
    return sprint_state.state(
        list(nodes),
        "W1",
        list(claimed),
        status_of,
        lambda branch: set(branches.get(branch, ())),
        lambda number: set(pr_files.get(number, ())),
        lambda number: spec_prs.get(number, []),
        SPEC,
        open_parts=open_parts,
        declined_of=declined_of,
        evals=set(evals),
        escalated=set(escalated),
    )


REVIEW_KEYS = {
    "route",
    "route_line",
    "review",
    "reviewer_skipped",
    "window",
    "window_line",
}


def without_review_keys(rows):
    """The merge_queue rows as they were before S-2.29 added the reviewer's keys."""
    return [{k: v for k, v in row.items() if k not in REVIEW_KEYS} for row in rows]


def clean(pr):
    return {"mergeable_state": "clean", "ci": "success"}


def numbers(rows):
    return [row["number"] for row in rows]


@pytest.mark.parametrize(
    ("status", "prompt"),
    [
        ("explore", "תחקור את #1"),
        ("ready-to-execute", "תקודד את #1"),
        ("needs-repair", "תקודד את #1"),
    ],
)
def test_claude_turn_is_dispatched_with_its_prompt(status, prompt):
    [row] = run(node(1, status))["dispatch"]
    assert row["prompt"] == prompt
    assert row["status"] == status


@pytest.mark.parametrize("status", ["explore", "ready-to-execute"])
def test_every_child_opens_on_the_code_row(status):
    """S-1.104 (#763): a child that plans and codes opens on the code row too."""
    [row] = run(node(1, status))["dispatch"]
    assert (row["model"], row["effort"]) == ("sonnet", "medium")


def test_a_repair_round_opens_on_the_strong_row():
    """S-1.105 case 3: Dolev's repair round always escalates."""
    [row] = run(node(1, "needs-repair"))["dispatch"]
    assert (row["model"], row["effort"]) == ("opus", "high")


@pytest.mark.parametrize(
    ("labels", "escalated"),
    [(("task", "strong-model"), ()), (("task",), (1,))],
)
def test_label_or_marker_opens_the_child_on_the_strong_row(labels, escalated):
    [row] = run(node(1, "ready-to-execute", labels=labels), escalated=escalated)[
        "dispatch"
    ]
    assert (row["model"], row["effort"]) == ("opus", "high")


def test_escalation_of_one_issue_leaves_the_others_on_code():
    result = run(
        node(1, "ready-to-execute", files=["a.py"]),
        node(2, "ready-to-execute", files=["b.py"]),
        escalated=(1,),
    )
    by_number = {r["number"]: r["model"] for r in result["dispatch"]}
    assert by_number == {1: "opus", 2: "sonnet"}


def test_escalated_issues_read_the_marker_from_comments():
    comments = [
        {"issue_url": "x/issues/5", "body": "<!-- escalation: code בדיקות -->"},
        {"issue_url": "x/issues/6", "body": "סתם"},
    ]
    assert sprint_state.escalated_issues(comments) == {5}


def test_repairs_go_first_then_approved_plans_then_plans_to_write():
    result = run(
        node(1, "explore"), node(2, "ready-to-execute"), node(3, "needs-repair")
    )
    assert numbers(result["dispatch"]) == [3, 2, 1]


@pytest.mark.parametrize(
    "bug_status", ["ready-to-execute", "explore"], ids=["same-tier", "later-tier"]
)
def test_a_bug_goes_out_before_a_new_task_that_others_wait_on(bug_status):
    """#202: the bug-first rule reaches the orchestrator through the ranking."""
    result = run(
        node(1, "ready-to-execute", blocking=[2, 3]),
        node(2, "explore", blocked_by=[(1, "OPEN")]),
        node(3, "explore", blocked_by=[(1, "OPEN")]),
        node(4, bug_status, labels=("bug",)),
    )
    assert numbers(result["dispatch"]) == [4, 1]


def test_dolev_turn_keeps_the_tier_first_even_for_a_bug():
    """#202 picks for Claude only: his questions come before PRs to review."""
    result = run(node(1, "plan-questions"), node(2, "in-review", labels=("bug",)))
    assert numbers(result["waiting_dolev"]) == [1, 2]


@pytest.mark.parametrize(
    "issue",
    [
        node(1, blocked_by=[(9, "OPEN")]),
        node(1, labels=("task", "costs-money")),
        node(1, subs=[5]),
        node(1, "backlog", labels=("bug",)),
        node(1, "done"),
        node(1, "plan-questions"),
    ],
    ids=["blocked", "costs-money", "umbrella", "backlog-bug", "done", "dolev-turn"],
)
def test_what_is_never_dispatched(issue):
    assert run(issue)["dispatch"] == []


def test_an_umbrella_whose_subs_are_all_closed_is_dispatched():
    result = run(node(1, closed_subs=[5, 6]))
    assert numbers(result["dispatch"]) == [1]
    assert result["umbrellas"] == []


def test_an_umbrella_with_an_open_sub_is_listed_apart():
    result = run(node(1, subs=[6], closed_subs=[5]), node(2, "done", subs=[7]))
    assert result["dispatch"] == []
    assert result["umbrellas"] == [{"number": 1, "open_subs": ["#6"]}]


def test_an_umbrella_held_for_another_reason_is_not_listed_as_one():
    result = run(
        node(1, subs=[6], blocked_by=[(9, "OPEN")]), node(2, subs=[7]), claimed=[2]
    )
    assert result["umbrellas"] == []
    assert numbers(result["blocked"]) == [1]


def test_an_open_sub_in_another_repo_is_named_with_its_repo():
    umbrella = node(1)
    umbrella["subIssues"]["nodes"] = [
        {"number": 3, "state": "OPEN", "repository": "acme/other"}
    ]
    assert run(umbrella)["umbrellas"] == [{"number": 1, "open_subs": ["acme/other#3"]}]


def test_a_closed_blocker_does_not_block():
    assert numbers(run(node(1, blocked_by=[(9, "CLOSED")]))["dispatch"]) == [1]


def test_blocked_and_on_hold_are_listed_apart():
    result = run(
        node(1, blocked_by=[(9, "OPEN")]), node(2, labels=("task", "costs-money"))
    )
    assert result["blocked"] == [
        {"number": 1, "blocked_by": [9], "outside_blockers": [], "paused_blockers": []}
    ]
    assert result["on_hold"] == [2]


def test_a_claimed_issue_is_not_dispatched_again():
    assert run(node(1), node(2), claimed=[1])["dispatch"][0]["number"] == 2


def test_a_file_shared_with_a_claimed_issue_holds_the_issue():
    result = run(node(1, files=["a.py"]), node(2, files=["a.py", "b.py"]), claimed=[1])
    assert result["dispatch"] == []
    assert result["held_by_overlap"] == [{"number": 2, "with": [1], "files": ["a.py"]}]


def test_a_file_shared_with_an_issue_in_review_holds_the_issue():
    result = run(
        node(1, "in-review", files=["a.py"], prs=[40]),
        node(2, files=["a.py"]),
        status_of=lambda pr: {"mergeable_state": "clean", "ci": "success"},
    )
    assert numbers(result["held_by_overlap"]) == [2]


def test_two_ready_issues_sharing_a_file_never_go_out_together():
    result = run(node(1, files=["a.py"]), node(2, files=["a.py"]))
    assert numbers(result["dispatch"]) == [1]
    assert result["held_by_overlap"] == [{"number": 2, "with": [1], "files": ["a.py"]}]


def test_an_issue_after_a_held_one_is_still_dispatched():
    result = run(
        node(1, files=["a.py"]), node(2, files=["a.py"]), node(3, files=["c.py"])
    )
    assert numbers(result["dispatch"]) == [1, 3]
    assert numbers(result["held_by_overlap"]) == [2]


def test_readme_and_claude_md_are_not_an_overlap():
    shared = ["README.md", ".claude/CLAUDE.md"]
    result = run(node(1, files=shared), node(2, files=shared))
    assert numbers(result["dispatch"]) == [1, 2]


def test_waiting_dolev_lists_his_turn():
    result = run(node(1, "plan-questions"), node(2, "in-review"))
    assert result["waiting_dolev"] == [
        {"number": 1, "title": "issue 1", "status": "plan-questions"},
        {"number": 2, "title": "issue 2", "status": "in-review"},
    ]


def test_the_old_approval_label_gets_a_coding_child_not_dolev():
    # S-1.64 (#466): a plan is no gate, so the old label reads as ready to execute.
    result = run(node(1, "waiting-approval"))
    [row] = result["dispatch"]
    assert row["prompt"] == "תקודד את #1"
    assert result["waiting_dolev"] == []


def test_merge_queue_carries_the_pr_head_and_its_checks():
    seen = []

    def status_of(pr):
        seen.append(pr)
        return {"mergeable_state": "behind", "ci": "pending"}

    result = run(
        node(1, "in-review", prs=[40]), node(2, "in-review"), status_of=status_of
    )
    assert without_review_keys(result["merge_queue"]) == [
        {
            "number": 1,
            "pr": 40,
            "head_sha": "sha40",
            "mergeable_state": "behind",
            "ci": "pending",
            "overlaps": [],
            "declined": False,
        }
    ]
    assert seen == [{"number": 40, "headSha": "sha40"}]


def test_a_merge_dolev_declined_at_this_head_is_marked():
    asked = []

    def declined_of(number, head_sha):
        asked.append((number, head_sha))
        return number == 1

    result = run(
        node(1, "in-review", prs=[40]),
        node(2, "in-review", prs=[41]),
        status_of=clean,
        declined_of=declined_of,
    )
    assert [(q["number"], q["declined"]) for q in result["merge_queue"]] == [
        (1, True),
        (2, False),
    ]
    assert asked == [(1, "sha40"), (2, "sha41")]


def test_a_manual_task_waits_for_dolev_and_is_never_dispatched():
    # #75 (a Netlify check only Dolev can run) reached dispatch as ready-to-execute;
    # such a task now waits in plan-questions with its questions as checkboxes.
    manual = node(75, "plan-questions", questions="- [ ] מה מצאת ב-Netlify?")
    result = run(manual, node(2))
    assert numbers(result["dispatch"]) == [2]
    assert numbers(result["waiting_dolev"]) == [75]


def test_a_file_a_child_changed_off_plan_holds_the_issue_that_plans_it():
    # #196 after #164: the child changed audit_sprint.py without planning it.
    result = run(
        node(164, branch="claude/issue-164-x", files=["a.py"]),
        node(196, files=["audit_sprint.py"]),
        claimed=[164],
        branches={"claude/issue-164-x": ["a.py", "audit_sprint.py"]},
    )
    assert result["dispatch"] == []
    assert result["held_by_overlap"] == [
        {"number": 196, "with": [164], "files": ["audit_sprint.py"]}
    ]


def test_a_branch_not_pushed_yet_counts_only_the_planned_files():
    result = run(
        node(1, branch="claude/issue-1-x", files=["a.py"]),
        node(2, files=["b.py"]),
        claimed=[1],
    )
    assert numbers(result["dispatch"]) == [2]


def test_the_merge_queue_names_active_children_that_share_a_file():
    result = run(
        node(1, "in-review", prs=[40], files=["a.py"]),
        node(2, "explore", branch="claude/issue-2-x"),
        node(3, "ready-to-execute", files=["c.py"]),
        claimed=[2, 3],
        status_of=clean,
        branches={"claude/issue-2-x": ["audit_sprint.py", "README.md"]},
        pr_files={40: ["a.py", "audit_sprint.py", "README.md"]},
    )
    [queued] = result["merge_queue"]
    assert queued["overlaps"] == [{"number": 2, "files": ["audit_sprint.py"]}]


def test_a_pr_that_shares_nothing_has_no_overlaps():
    result = run(
        node(1, "in-review", prs=[40]),
        node(2, "in-review", prs=[41], files=["b.py"]),
        status_of=clean,
        pr_files={40: ["a.py"], 41: ["b.py"]},
    )
    assert [q["overlaps"] for q in result["merge_queue"]] == [[], []]


def test_another_pr_in_review_is_an_overlap_too():
    result = run(
        node(1, "in-review", prs=[40]),
        node(2, "in-review", prs=[41], files=["a.py"]),
        status_of=clean,
        pr_files={40: ["a.py"]},
    )
    assert result["merge_queue"][0]["overlaps"] == [{"number": 2, "files": ["a.py"]}]


@pytest.mark.parametrize(
    ("plan", "branch"),
    [
        ("**Branch:** `claude/issue-7-x`\n\n#### בקצרה", "claude/issue-7-x"),
        ("#### בקצרה\n- **הבעיה:** x", None),
        ("", None),
    ],
)
def test_plan_branch(plan, branch):
    assert issue_body.plan_branch(plan) == branch


def test_findings_are_data():
    result = run(node(1, "explore", files=["a.py"]), node(2, "explore", files=["a.py"]))
    [finding] = result["findings"]
    assert finding["code"] == "OVERLAP"
    assert finding["numbers"] == [1, 2]


def test_other_sprints_are_left_out():
    assert run(node(1, milestone="W2"))["dispatch"] == []


def test_an_empty_sprint_is_empty_everywhere():
    result = run()
    for key in ("dispatch", "held_by_overlap", "blocked", "waiting_dolev"):
        assert result[key] == []
    assert result["merge_queue"] == [] and result["findings"] == []


@pytest.mark.parametrize(
    ("runs", "summary"),
    [
        ([], "none"),
        ([{"status": "in_progress", "conclusion": None}], "pending"),
        (
            [
                {"status": "completed", "conclusion": "success"},
                {"status": "completed", "conclusion": "failure"},
            ],
            "failure",
        ),
        (
            [
                {"status": "completed", "conclusion": "success"},
                {"status": "completed", "conclusion": "skipped"},
            ],
            "success",
        ),
    ],
)
def test_ci_summary(runs, summary):
    assert sprint_github.ci_summary(runs) == summary


FOLLOW_UPS = {"follow_ups": [{"issue": 1, "key": "0123456789"}], "follow_up_gaps": []}


def fake_github(monkeypatch, nodes, comments=()):
    monkeypatch.setattr(sprint_state, "current_repo", lambda: "acme/widgets")
    monkeypatch.setattr(sprint_state, "open_issue_nodes", lambda repo, with_body: nodes)
    monkeypatch.setattr(sprint_state, "api", lambda path: {"default_branch": "main"})
    monkeypatch.setattr(sprint_state, "repo_specs", lambda base: {})
    monkeypatch.setattr(sprint_state, "spec_prs", lambda repo, number: [])
    monkeypatch.setattr(sprint_state, "pr_status", lambda repo, pr: clean(pr))
    monkeypatch.setattr(sprint_state, "pr_files", lambda repo, number: set())
    monkeypatch.setattr(review_marks, "reviews_of", lambda repo, pr: [])
    monkeypatch.setattr(
        follow_ups, "fetch", lambda repo, sprint: ([], list(comments), [])
    )
    monkeypatch.setattr(follow_ups, "collect", lambda issues, found, pulls: FOLLOW_UPS)


def test_a_failing_git_leaves_null_shas_and_the_rest_of_the_state(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    fake_github(monkeypatch, [node(1), node(2)])
    sprint_state.main(["--claimed", "1"])
    out = capsys.readouterr()
    result = json.loads(out.out)
    assert numbers(result["dispatch"]) == [2]
    assert result["pipeline_sha"] is None and result["session_sha"] is None
    assert "pipeline-change check did not run" in out.err
    assert result["billing_flag"] is None


def test_the_billing_flag_while_it_is_on(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    flag = {"since": "2026-11-15T10:00:00", "source": "manual", "run": None}
    monkeypatch.setattr(billing_flag, "current", lambda cache: flag | {"notice": "n"})
    fake_github(monkeypatch, [node(1)])
    sprint_state.main([])
    assert json.loads(capsys.readouterr().out)["billing_flag"] == flag | {"notice": "n"}


def test_main_adds_the_follow_ups_and_keeps_the_other_keys(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    fake_github(monkeypatch, [node(1)])
    sprint_state.main([])
    result = json.loads(capsys.readouterr().out)
    assert {k: result[k] for k in FOLLOW_UPS} == FOLLOW_UPS
    assert set(result) - set(FOLLOW_UPS) == {
        "sprint",
        "limits",
        "free_children",
        "dispatch",
        "held_by_goal",
        "held_by_overlap",
        "held_by_evals",
        "proposals",
        "proposal_cycles",
        "blocked",
        "waiting_dolev",
        "merge_queue",
        "review_open",
        "reviewer_active",
        "umbrellas",
        "on_hold",
        "paused",
        "findings",
        "pipeline_sha",
        "session_sha",
        "billing_flag",
    }


def test_main_reads_a_declined_merge_from_the_comments_it_already_has(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    declined = {
        "issue_url": "https://api.github.com/repos/acme/widgets/issues/1",
        "body": "<!-- orchestrator -->\n<!-- merge-declined: abc1234 -->",
    }
    nodes = [node(1, "in-review", prs=[40]), node(2, "in-review", prs=[41])]
    nodes[0]["closingPullRequests"][0]["headSha"] = "abc1234" + "0" * 33
    fake_github(monkeypatch, nodes, [declined])
    sprint_state.main([])
    queue = json.loads(capsys.readouterr().out)["merge_queue"]
    assert [(q["number"], q["declined"]) for q in queue] == [(1, True), (2, False)]


def test_a_hebrew_sprint_name_reads_only_its_issues(tmp_path, monkeypatch, capsys):
    # S-6.5: a sprint name in Hebrew, with spaces and punctuation.
    sprint = "ייצוב: שלב 2 (א')"
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    fake_github(monkeypatch, [node(1, milestone=sprint), node(2, milestone="ייצוב")])
    sprint_state.main(["--milestone", sprint])
    result = json.loads(capsys.readouterr().out)
    assert result["sprint"] == sprint
    assert numbers(result["dispatch"]) == [1]


def test_main_is_refused_on_triage(monkeypatch):
    fake_github(monkeypatch, [])
    with pytest.raises(SystemExit, match="never a sprint"):
        sprint_state.main(["--milestone", "Triage"])


def test_main_without_an_open_milestone_exits(monkeypatch):
    fake_github(monkeypatch, [])
    with pytest.raises(SystemExit, match="No open milestone"):
        sprint_state.main([])


def test_claimed_that_is_not_numbers_is_a_usage_error(monkeypatch):
    fake_github(monkeypatch, [node(1)])
    with pytest.raises(SystemExit) as exit_info:
        sprint_state.main(["--claimed", "abc"])
    assert exit_info.value.code == 2


SPEC_PATH = "docs/specs/pipeline.md"
SPEC_FILES = {SPEC_PATH: "# Pipeline\n\n## S-1.1 · Read\nText.\n"}
OPEN_PART = {
    "path": SPEC_PATH,
    "line": 3,
    "message": "S-1.1 is open, and no open issue points at it",
}


def spec_node(number, line=None, labels=("task",), milestone="W1"):
    """An open issue whose context section holds `line`, or no spec line at all."""
    found = node(number, labels=labels, milestone=milestone)
    if line:
        found["body"] = found["body"].replace("context", f"context\n\nאפיון: {line}")
    return found


def test_spec_gaps_of_all_open_issues():
    nodes = [
        spec_node(1, f"{SPEC_PATH} S-1.1"),
        spec_node(2),
        spec_node(3, f"{SPEC_PATH} S-1.7", milestone="later"),
        spec_node(4, labels=("status:backlog",)),
    ]
    assert sprint_state.spec_gaps(nodes, SPEC_FILES) == [
        {"path": None, "line": None, "message": message}
        for message in [
            "#2 has no spec line (אפיון: docs/specs/<repo>.md S-<n>.<m>)",
            f"#3 points at {SPEC_PATH} S-1.7: no such part",
        ]
    ]


def test_spec_gaps_open_part_without_an_issue():
    assert sprint_state.spec_gaps([], SPEC_FILES) == [OPEN_PART]


@pytest.mark.parametrize("flag", [["--spec"], []])
def test_main_spec_gaps_only_with_the_flag(flag, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    fake_github(monkeypatch, [spec_node(1)])
    monkeypatch.setattr(sprint_state, "repo_specs", lambda base: SPEC_FILES)
    sprint_state.main(flag)
    result = json.loads(capsys.readouterr().out)
    if flag:
        no_line = "#1 has no spec line (אפיון: docs/specs/<repo>.md S-<n>.<m>)"
        assert result["spec_gaps"] == [
            {"path": None, "line": None, "message": no_line},
            OPEN_PART,
        ]
    else:
        assert "spec_gaps" not in result


def test_specs_not_read_is_one_gap_and_the_check_goes_on(monkeypatch):
    def broken(base):
        raise ValueError("unknown revision origin/main")

    monkeypatch.setattr(sprint_state, "repo_specs", broken)
    assert sprint_state.specs_or_warning("main") == (
        {},
        "spec files not read: unknown revision origin/main",
    )


@pytest.mark.parametrize("flag", [["--spec"], []])
def test_main_reports_specs_not_read_only_with_the_flag(
    flag, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    fake_github(monkeypatch, [node(3, "backlog")])

    def broken(base):
        raise OSError("no git")

    monkeypatch.setattr(sprint_state, "repo_specs", broken)
    sprint_state.main(flag)
    result = json.loads(capsys.readouterr().out)
    assert result["proposals"][0]["stage"] == "waiting"
    gap = {"path": None, "line": None, "message": "spec files not read: no git"}
    assert result.get("spec_gaps") == ([gap] if flag else None)


# S-1.3 (#295): paused issues, and the new order of dispatch.


def test_a_paused_issue_is_not_dispatched_and_is_listed_apart():
    result = run(
        node(1, labels=("task", "paused")),
        node(2, labels=("task", "costs-money")),
        node(3),
    )
    assert numbers(result["dispatch"]) == [3]
    assert result["paused"] == [1]
    assert result["on_hold"] == [2]


def test_what_waits_on_a_paused_issue_names_it():
    result = run(
        node(1, labels=("task", "paused"), blocking=[2]),
        node(2, blocked_by=[(1, "OPEN")]),
    )
    assert result["blocked"] == [
        {"number": 2, "blocked_by": [1], "outside_blockers": [], "paused_blockers": [1]}
    ]


def test_dispatch_follows_the_new_order():
    """A sub-issue of a started umbrella first, then fewest waiting."""
    result = run(
        node(1, blocking=[4, 5]),
        node(2),
        node(3),
        node(4, blocked_by=[(1, "OPEN")]),
        node(5, blocked_by=[(1, "OPEN")]),
        node(10, status="explore", subs=[3], closed_subs=[9]),
    )
    assert numbers(result["dispatch"]) == [3, 2, 1]


def test_a_priority_task_goes_out_first_among_the_ready():
    """S-1.62 (#451): the orchestrator gets the new order through the ranking."""
    result = run(
        node(1, "ready-to-execute"),
        node(2, "ready-to-execute", labels=("process",)),
        node(3, "ready-to-execute", labels=("task", "priority:high")),
    )
    assert numbers(result["dispatch"]) == [3, 2, 1]


def test_an_issue_both_paused_and_costing_money_is_only_paused():
    result = run(node(1, labels=("task", "paused", "costs-money")))
    assert result["paused"] == [1]
    assert result["on_hold"] == []


def spec_pr(number, state="open", questions="_אין._"):
    return {
        "number": number,
        "state": state,
        "branch": f"claude/spec-{number}",
        "body": f"Refs #1\n\n### שאלות פתוחות\n{questions}\n",
        "headSha": f"sha{number}",
    }


def test_a_proposal_gets_a_spec_child_before_a_repair_and_a_bug():
    result = run(
        node(1, "needs-repair"),
        node(2, "ready-to-execute", labels=("bug",)),
        node(3, "backlog"),
    )
    assert numbers(result["dispatch"]) == [3, 1, 2]
    spec = result["dispatch"][0]
    assert spec["status"] == "spec"
    assert spec["prompt"] == "תכתוב אפיון ל-#3"
    assert result["proposals"] == [
        {
            "number": 3,
            "title": "issue 3",
            "stage": "waiting",
            "pr": None,
            "parts": [],
            "waits_on": [],
        }
    ]


def test_two_proposals_go_to_one_spec_child():
    """S-1.95 (#706): every proposal waiting is written in one spec PR."""
    result = run(node(3, "backlog"), node(4, "backlog"))
    assert numbers(result["dispatch"]) == [3]
    spec = result["dispatch"][0]
    assert spec["numbers"] == [3, 4]
    assert spec["prompt"] == "תכתוב אפיון ל-#3, #4"
    assert result["held_by_overlap"] == []


def test_a_blocking_proposal_gets_the_spec_child_first():
    """S-2.27 (#707): a blocker before what waits on it, and the wait is named."""
    result = run(
        node(3, "backlog", blocked_by=[(4, "OPEN"), (9, "OPEN")]),
        node(4, "backlog", blocking=[3]),
        node(9, "ready-to-execute", blocking=[3]),
    )
    assert numbers(result["dispatch"])[0] == 4
    assert result["dispatch"][0]["numbers"] == [4, 3]
    assert [(p["number"], p["waits_on"]) for p in result["proposals"]] == [
        (4, []),
        (3, [4]),
    ]
    assert result["proposal_cycles"] == []


def test_proposals_that_block_each_other_are_named_as_a_cycle():
    result = run(
        node(3, "backlog", blocked_by=[(4, "OPEN")], blocking=[4]),
        node(4, "backlog", blocked_by=[(3, "OPEN")], blocking=[3]),
    )
    assert [p["number"] for p in result["proposals"]] == [3, 4]
    assert result["proposal_cycles"] == [[3, 4]]


def test_a_proposal_a_child_writes_holds_the_next_one():
    result = run(node(3, "backlog"), node(4, "backlog"), claimed=[3])
    assert result["dispatch"] == []
    assert result["held_by_overlap"] == [{"number": 4, "with": [3], "files": [SPEC]}]
    assert [p["stage"] for p in result["proposals"]] == ["writing", "waiting"]


def test_a_spec_pr_ready_for_review_is_in_the_merge_queue():
    result = run(
        node(3, "backlog"),
        node(4, "backlog"),
        status_of=clean,
        spec_prs={3: [spec_pr(40)], 4: [spec_pr(41, questions="- [ ] which?")]},
    )
    assert [p["stage"] for p in result["proposals"]] == ["review", "questions"]
    assert result["dispatch"] == []
    assert without_review_keys(result["merge_queue"]) == [
        {
            "number": 3,
            "numbers": [3],
            "pr": 40,
            "head_sha": "sha40",
            "kind": "spec",
            "mergeable_state": "clean",
            "ci": "success",
            "overlaps": [{"number": 4, "files": [SPEC]}],
            "declined": False,
        }
    ]


def test_proposals_that_share_a_spec_pr_are_one_merge_queue_row():
    """S-1.95 (#706): one PR, one merge question, with every proposal it writes."""
    result = run(
        node(3, "backlog"),
        node(4, "backlog"),
        status_of=clean,
        spec_prs={3: [spec_pr(40)], 4: [spec_pr(40)]},
    )
    assert [p["stage"] for p in result["proposals"]] == ["review", "review"]
    assert result["dispatch"] == []
    [row] = result["merge_queue"]
    assert (row["number"], row["numbers"], row["pr"]) == (3, [3, 4], 40)
    assert row["overlaps"] == []


def test_a_merged_spec_waits_for_its_breakdown():
    result = run(node(3, "backlog"), spec_prs={3: [spec_pr(40, "merged")]})
    assert result["proposals"][0]["stage"] == "breakdown"
    assert result["dispatch"] == [] and result["merge_queue"] == []


def test_a_task_that_touches_only_the_spec_file_is_not_held():
    result = run(
        node(1, "ready-to-execute", files=[SPEC, "a.py"]),
        node(2, "ready-to-execute", files=[SPEC, "b.py"]),
        node(3, "backlog"),
    )
    assert numbers(result["dispatch"]) == [3, 1, 2]
    assert result["held_by_overlap"] == []


def test_a_sprint_with_no_proposal_has_the_same_dispatch_as_before():
    nodes = [node(1, "needs-repair"), node(2, "explore", files=["a.py"])]
    before = sprint_state.state(nodes, "W1", [], no_pr_status)
    assert before["proposals"] == []
    assert run(*nodes) == before


# S-1.102 (#749): a backlog issue that an open spec part already points at has its
# spec on the default branch: it goes on, to planning or a parent, and gets no spec
# child (dolev2/job-search#6, after a merged spec PR that only mentioned it).


@pytest.mark.parametrize(
    "prs", [[], [spec_pr(24, "merged")]], ids=["no-spec-pr", "merged-spec-pr"]
)
def test_a_backlog_issue_an_open_part_points_at_is_at_its_breakdown(prs):
    result = run(node(6, "backlog"), spec_prs={6: prs}, open_parts={6: ["S-2.3"]})
    assert result["proposals"] == [
        {
            "number": 6,
            "title": "issue 6",
            "stage": "breakdown",
            "pr": prs[0]["number"] if prs else None,
            "parts": ["S-2.3"],
            "waits_on": [],
        }
    ]
    assert result["dispatch"] == [] and result["held_by_overlap"] == []
    assert result["merge_queue"] == []


def test_a_breakdown_holds_no_other_proposal_back():
    result = run(node(3, "backlog"), node(6, "backlog"), open_parts={6: ["S-2.3"]})
    assert numbers(result["dispatch"]) == [3]
    assert result["held_by_overlap"] == []


def test_open_parts_maps_each_issue_to_the_open_parts_that_name_it():
    text = (
        "# R\n\n## S-1.1 · a\n**מצב:** פתוח (#6, #7)\n\n"
        "## S-1.2 · b\n**מצב:** Done (#8)\n\n## S-1.3 · c\n**מצב:** פתוח (#6)\n"
    )
    expected = {6: ["S-1.1", "S-1.3"], 7: ["S-1.1"]}
    assert sprint_state.open_parts({SPEC: text}) == expected


@pytest.mark.parametrize("flag", [["--spec"], []])
def test_main_reads_the_open_parts_with_or_without_the_flag(
    flag, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    fake_github(monkeypatch, [node(6, "backlog")])
    text = "# R\n\n## S-2.3 · a\n**מצב:** פתוח (#6)\n"
    monkeypatch.setattr(sprint_state, "repo_specs", lambda base: {SPEC: text})
    sprint_state.main(flag)
    result = json.loads(capsys.readouterr().out)
    assert result["proposals"][0]["stage"] == "breakdown"
    assert result["dispatch"] == []


# --may-code: the child that planned an issue checks the state before its code (S-2.17).


def may(*nodes, number=1, branches=None):
    branches = branches or {}
    return sprint_state.may_code(
        list(nodes), "W1", number, lambda branch: set(branches.get(branch, ()))
    )


def test_an_overlap_with_a_pr_in_review_holds_the_code():
    result = may(node(1, files=["a.py"]), node(2, "in-review", files=["a.py", "b.py"]))
    assert result["may_code"] is False
    assert result["overlaps"] == [{"number": 2, "files": ["a.py"]}]


def test_an_overlap_with_a_branch_that_already_changed_files_holds_the_code():
    result = may(
        node(1, files=["a.py"]),
        node(2, files=["b.py"], branch="claude/issue-2-x"),
        branches={"claude/issue-2-x": ["a.py"]},
    )
    assert result["overlaps"] == [{"number": 2, "files": ["a.py"]}]
    assert result["may_code"] is False


def test_a_ready_issue_with_no_commits_does_not_hold_the_code():
    result = may(
        node(1, files=["a.py"]), node(2, files=["a.py"], branch="claude/issue-2-x")
    )
    assert result == {
        "may_code": True,
        "wip": {"in_review": [], "open": True},
        "overlaps": [],
    }


def test_no_overlap_may_code():
    result = may(node(1, files=["a.py"]), node(2, "in-review", files=["b.py"]))
    assert result["may_code"] is True


def test_three_in_review_close_the_gate_even_without_an_overlap():
    reviews = [
        node(n, "in-review", files=["z.py"], milestone="other") for n in (2, 3, 4)
    ]
    result = may(node(1, files=["a.py"]), *reviews)
    assert result == {
        "may_code": False,
        "wip": {"in_review": [2, 3, 4], "open": False},
        "overlaps": [],
    }


def test_two_in_review_leave_the_gate_open():
    reviews = [node(n, "in-review", files=["z.py"]) for n in (2, 3)]
    result = may(node(1, files=["a.py"]), *reviews)
    assert result["wip"] == {"in_review": [2, 3], "open": True}
    assert result["may_code"] is True


def test_a_plan_without_files_may_code():
    result = may(node(1), node(2, "in-review", files=["a.py"]))
    assert result["may_code"] is True


def test_an_issue_that_is_not_open_is_an_error():
    with pytest.raises(ValueError, match="#9"):
        may(node(1), number=9)


class FakeClock:
    """A clock that moves only when the code sleeps."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def answers(*results):
    replies = iter(results)
    return lambda: next(replies)


HELD = {"may_code": False, "wip": {"in_review": [], "open": True}, "overlaps": [{}]}
FREE = {"may_code": True, "wip": {"in_review": [], "open": True}, "overlaps": []}
CLOSED = {"may_code": False, "wip": {"in_review": [2, 3, 4], "open": False}}


def test_an_overlap_that_ends_in_the_second_round_may_code():
    clock = FakeClock()
    result = sprint_state.wait_to_code(answers(HELD, FREE), 30, clock.sleep, clock)
    assert result is FREE
    assert clock.now == 5 * 60


def test_an_overlap_that_does_not_end_is_held_when_the_time_is_up():
    clock = FakeClock()
    result = sprint_state.wait_to_code(lambda: HELD, 30, clock.sleep, clock)
    assert result is HELD
    assert clock.now == 30 * 60


def test_a_closed_gate_does_not_wait():
    clock = FakeClock()
    result = sprint_state.wait_to_code(answers(CLOSED), 30, clock.sleep, clock)
    assert result is CLOSED
    assert clock.now == 0


def test_main_may_code_prints_the_answer_and_its_exit_code(monkeypatch, capsys):
    fake_github(
        monkeypatch, [node(1, files=["a.py"]), node(2, "in-review", files=["a.py"])]
    )
    monkeypatch.setattr(sprint_state, "branch_files", lambda repo, base, branch: set())
    with pytest.raises(SystemExit) as exit_:
        sprint_state.main(["--may-code", "1"])
    assert exit_.value.code == 1
    result = json.loads(capsys.readouterr().out)
    assert result["overlaps"] == [{"number": 2, "files": ["a.py"]}]


def test_main_may_code_exits_0_when_it_may(monkeypatch, capsys):
    fake_github(monkeypatch, [node(1, files=["a.py"])])
    with pytest.raises(SystemExit) as exit_:
        sprint_state.main(["--may-code", "1"])
    assert exit_.value.code == 0
    assert json.loads(capsys.readouterr().out)["may_code"] is True


@pytest.mark.parametrize(
    "argv", [["--may-code", "abc"], ["--wait", "30"], ["--may-code", "9"]]
)
def test_main_may_code_bad_input_exits_2(monkeypatch, argv):
    fake_github(monkeypatch, [node(1)])
    with pytest.raises(SystemExit) as exit_:
        sprint_state.main(argv)
    assert exit_.value.code == 2


GOAL_SPRINT = {"title": "W1", "state": "open", "description": "1. לוח מהיר."}
GOAL_LABEL = "needs:sprint-goal"


def goal_node(number, line=None, marked=True):
    """A ready issue whose context holds `line` (None: no goal line)."""
    found = node(number, labels=("task", GOAL_LABEL) if marked else ("task",))
    context = "context" if line is None else f"context\n{line}"
    found["body"] = found["body"].replace("context", context, 1)
    return found


def run_goal(*nodes, milestone=GOAL_SPRINT):
    return sprint_state.state(
        list(nodes), "W1", [], no_pr_status, sprint_milestone=milestone
    )


def test_a_marked_issue_with_a_broken_line_is_held_by_its_goal():
    result = run_goal(goal_node(1), goal_node(2, "מטרה בספרינט: W1 · 1. לוח מהיר."))
    assert numbers(result["dispatch"]) == [2]
    assert result["held_by_goal"] == [
        {"number": 1, "reason": "missing", "label": "חסרה"}
    ]


def test_a_marked_issue_with_a_valid_line_goes_out():
    result = run_goal(goal_node(1, "מטרה בספרינט: W1 · 1. לוח מהיר."))
    assert numbers(result["dispatch"]) == [1]
    assert result["held_by_goal"] == []


def test_a_broken_line_without_the_label_holds_nothing():
    result = run_goal(goal_node(1, marked=False))
    assert numbers(result["dispatch"]) == [1]
    assert result["held_by_goal"] == []


def test_a_marked_proposal_is_not_held():
    proposal = goal_node(1)
    proposal["labels"]["nodes"] = [{"name": "status:backlog"}, {"name": GOAL_LABEL}]
    assert run_goal(proposal)["held_by_goal"] == []


def test_without_the_milestone_no_issue_is_held():
    result = run_goal(goal_node(1), milestone=None)
    assert numbers(result["dispatch"]) == [1]
    assert result["held_by_goal"] == []


# The ceilings come from reference/params.md (S-1.112).


def test_the_limits_are_the_values_of_the_params_table():
    result = run(node(1))
    assert result["limits"] == {
        "children": params.value("children"),
        "wip": params.value("wip-limit"),
    }


def test_free_children_is_the_ceiling_minus_the_claimed(monkeypatch):
    monkeypatch.setattr(sprint_state, "CHILD_LIMIT", 2)
    result = run(node(1), node(2), claimed=[2])
    assert result["limits"]["children"] == 2
    assert result["free_children"] == 1


def test_free_children_never_goes_below_zero(monkeypatch):
    monkeypatch.setattr(sprint_state, "CHILD_LIMIT", 1)
    result = run(node(1), node(2), node(3), claimed=[2, 3])
    assert result["free_children"] == 0


def test_the_wip_gate_closes_at_the_limit_of_the_table(monkeypatch):
    monkeypatch.setattr(sprint_state, "WIP_LIMIT", 1)
    result = may(node(1), node(2, "in-review"))
    assert result["may_code"] is False
    assert result["wip"]["open"] is False


def test_wait_without_a_number_waits_the_minutes_of_the_table(monkeypatch):
    seen = {}

    def stop(*args):
        seen.update(wait=args[4])
        raise SystemExit(0)

    monkeypatch.setattr(sprint_state, "print_may_code", stop)
    monkeypatch.setattr(sprint_state, "refuse_triage", lambda milestone: None)
    monkeypatch.setattr(sprint_state, "current_repo", lambda: "o/r")
    monkeypatch.setattr(sprint_state, "open_issue_nodes", lambda *a, **k: [node(1)])
    monkeypatch.setattr(sprint_state, "api", lambda *a, **k: {"default_branch": "main"})
    with pytest.raises(SystemExit):
        sprint_state.main(["--milestone", "W1", "--may-code", "1", "--wait"])
    assert seen["wait"] == params.value("overlap-wait")
    with pytest.raises(SystemExit):
        sprint_state.main(["--milestone", "W1", "--may-code", "1", "--wait", "7"])
    assert seen["wait"] == 7


def test_a_spec_child_with_several_proposals_is_one_child(monkeypatch):
    monkeypatch.setattr(sprint_state, "CHILD_LIMIT", 3)
    found = [{"number": n, "stage": "writing", "pr": 50} for n in (10, 11, 12)] + [
        {"number": 5, "stage": "waiting", "pr": None}
    ]
    assert sprint_state.free_children([10, 11, 12, 7], found) == 1


def test_main_marks_each_entry_with_its_route_and_opens_one_reviewer(
    tmp_path, monkeypatch, capsys
):
    # S-2.29: with no comment on #2, its PR goes to the reviewer; #1 costs money.
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    nodes = [node(1, "in-review", prs=[40]), node(2, "in-review", prs=[41])]
    fake_github(monkeypatch, nodes)
    issues = [
        {"number": 1, "labels": [{"name": "costs-money"}]},
        {"number": 2, "labels": []},
    ]
    handoff = lambda n: {  # noqa: E731
        "issue_url": f"https://api.github.com/repos/acme/widgets/issues/{n}",
        "body": "#### משימות המשך\n\nאין משימות המשך",
    }
    monkeypatch.setattr(
        follow_ups, "fetch", lambda repo, sprint: (issues, [handoff(1), handoff(2)], [])
    )
    sprint_state.main([])
    result = json.loads(capsys.readouterr().out)
    queue = {q["number"]: q for q in result["merge_queue"]}
    assert (queue[1]["route"], queue[1]["window"]) == ("dolev", True)
    assert (queue[2]["route"], queue[2]["window"]) == ("reviewer", False)
    assert result["review_open"] == [{"number": 2, "pr": 41}]
    assert result["reviewer_active"] is False


def test_main_reviewing_closes_review_open_and_reads_the_marks(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    handoff = {
        "issue_url": "https://api.github.com/repos/acme/widgets/issues/2",
        "body": "#### משימות המשך\n\nאין משימות המשך",
    }
    fake_github(monkeypatch, [node(2, "in-review", prs=[41])], [handoff])
    review = {
        "commit_id": "sha41",
        "body": f"סוקר לפני מיזוג\nלא ברור\n{review_marks.MARKS['dolev']}",
        "html_url": "https://x/r",
    }
    monkeypatch.setattr(review_marks, "reviews_of", lambda repo, pr: [review])
    sprint_state.main(["--reviewing", "5"])
    result = json.loads(capsys.readouterr().out)
    assert result["review_open"] == [] and result["reviewer_active"] is True
    assert result["merge_queue"][0]["window"] is True
    assert "לא ברור" in result["merge_queue"][0]["window_line"]


def test_main_a_review_from_a_cloud_session_takes_the_pr_off_review_open(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(pipeline_shas, "PIPELINE_URL", str(tmp_path / "missing"))
    monkeypatch.setattr(sprint_state, "CACHE", tmp_path / "cache.git")
    handoff = {
        "issue_url": "https://api.github.com/repos/acme/widgets/issues/2",
        "body": "#### משימות המשך\n\nאין משימות המשך",
    }
    fake_github(monkeypatch, [node(2, "in-review", prs=[41])], [handoff])
    review = {
        "commit_id": "sha41",
        "body": "## סוקר לפני מיזוג\n\nהתוצאה: עובר לדולב.\n\nלא ברור\n\n"
        f"{review_marks.MARKS['dolev']}\n\n---\n"
        "_Generated by [Claude Code](https://claude.ai/code)_",
        "html_url": "https://x/r",
    }
    monkeypatch.setattr(review_marks, "reviews_of", lambda repo, pr: [review])
    sprint_state.main([])
    result = json.loads(capsys.readouterr().out)
    entry = result["merge_queue"][0]
    assert result["review_open"] == [] and entry["window"] is True
    assert "לא ברור" in entry["window_line"] and "https://x/r" in entry["window_line"]


def test_reviewing_flag_rejects_a_bad_value(monkeypatch):
    fake_github(monkeypatch, [])
    with pytest.raises(SystemExit) as raised:
        sprint_state.main(["--reviewing", "x"])
    assert raised.value.code == 2


def test_spec_gaps_leave_out_an_exempt_issue():
    """S-1.136: a process task and a manual task are no gap, a plain task is."""
    nodes = [
        spec_node(1, labels=("status:explore", "process")),
        spec_node(2, labels=("status:plan-questions", "task")),
        spec_node(3),
    ]
    found = sprint_state.spec_gaps(nodes, {}, sprint_state.spec_exempt.rule("o/r", ""))
    assert [gap["message"].split()[0] for gap in found] == ["#3"]


def test_an_exempt_proposal_is_not_dispatched_to_a_spec_child():
    result = sprint_state.state(
        [node(3, "backlog", labels=("process",)), node(4, "backlog")],
        "W1",
        [],
        no_pr_status,
        exempt=sprint_state.spec_exempt.rule("o/r", ""),
    )
    assert [p["stage"] for p in result["proposals"]] == ["exempt", "waiting"]
    assert result["dispatch"][0]["numbers"] == [4]


def test_repo_exempt_reads_the_mark_on_the_default_branch(monkeypatch):
    monkeypatch.setattr(sprint_state, "git", lambda *args: ".")
    monkeypatch.setattr(
        sprint_state.spec_exempt, "read_docs", lambda root, ref: "Spec exempt: yes"
    )
    monkeypatch.setattr(sprint_state.spec_exempt, "git", lambda *args: ".")
    assert sprint_state.repo_exempt("o/r", "main")({"labels": set(), "body": ""}) == (
        "repo"
    )


def test_repo_exempt_not_read_marks_nothing(monkeypatch):
    def broken(*args):
        raise ValueError("not a repo")

    monkeypatch.setattr(sprint_state, "git", broken)
    assert (
        sprint_state.repo_exempt("o/r", "main")({"labels": set(), "body": ""}) is None
    )
