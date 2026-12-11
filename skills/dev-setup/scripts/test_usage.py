"""Tests for usage.py: the record per stage, the baseline and the report (S-1.103)."""

import json
from argparse import Namespace
from pathlib import Path

import pytest
import usage

OPUS = "claude-opus-5-5"
SONNET = "claude-sonnet-5-5"


def reply(uuid: str, at: str, model: str = OPUS, output: int = 100, **extra) -> dict:
    """One assistant transcript entry with a usage block."""
    return {
        "type": "assistant",
        "uuid": uuid,
        "timestamp": at,
        "sessionId": "s1",
        "effort": "high",
        "message": {
            "id": f"msg-{uuid}",
            "model": model,
            "usage": {
                "input_tokens": 10,
                "cache_creation_input_tokens": 1000,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": 0,
                    "ephemeral_1h_input_tokens": 1000,
                },
                "cache_read_input_tokens": 5000,
                "output_tokens": output,
            },
            "content": extra.get("content", []),
        },
    }


def skill_call(uuid: str, at: str, skill: str) -> dict:
    """An assistant entry that calls the Skill tool."""
    entry = reply(uuid, at)
    entry["message"]["content"] = [
        {"type": "tool_use", "name": "Skill", "input": {"skill": skill}}
    ]
    return entry


def write_jsonl(path: Path, rows: list[dict]) -> Path:
    """Writes rows as JSON lines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def plan_then_code(tmp_path: Path) -> Path:
    """A session that ran dev-plan, then dev-code, with a reviewer subagent."""
    main = write_jsonl(
        tmp_path / "s1.jsonl",
        [
            {"type": "user", "uuid": "u0", "timestamp": "T00", "sessionId": "s1"},
            reply("a0", "T01"),
            skill_call("a1", "T02", "dev-plan"),
            reply("a2", "T03"),
            skill_call("a3", "T04", "dev-code"),
            reply("a4", "T05", output=500),
        ],
    )
    write_jsonl(
        tmp_path / "s1" / "subagents" / "agent-r.jsonl",
        [
            {
                "type": "user",
                "timestamp": "T06",
                "message": {"content": "Review the diff, read only."},
            },
            reply("r1", "T07", model=OPUS),
        ],
    )
    return main


def test_cost_matches_the_session_of_713():
    """The prices give the costUSD the service reported for a real session."""
    tokens = {
        "input": 84,
        "cache_write_5m": 94903,
        "cache_write_1h": 131398,
        "cache_read": 6418837,
        "output": 23503,
    }
    assert usage.cost_of(OPUS, tokens) == pytest.approx(3.2798624, abs=1e-4)


def test_cost_of_unknown_model_is_none():
    """A model with no price has no cost, rather than a wrong one."""
    assert usage.cost_of("claude-future-9", {"input": 1}) is None


def test_model_family_drops_suffixes():
    """A dated or context-suffixed id prices like its family."""
    assert usage.model_family("claude-opus-5-5[1m]") == OPUS
    assert usage.model_family("claude-opus-5-5-20260101") == OPUS


def test_split_by_skill_and_reviewer(plan_then_code: Path):
    """Messages split by the skill they ran under; a reviewer is its own stage."""
    result = usage.split_session(plan_then_code, [], "short", repair=False)
    stages = result["stages"]
    assert set(stages) == {"plan", "code", "review_code"}
    # a0 came before any skill: it belongs to the first one.
    assert stages["plan"][f"{OPUS} high"]["output"] == 300
    assert stages["code"][f"{OPUS} high"]["output"] == 600
    assert result["agents"] == ["agent-r.jsonl"]
    assert result["last_uuid"] == "a4"


def test_repair_round_is_its_own_stage(plan_then_code: Path):
    """dev-code on a repair round is the stage `repair`."""
    stages = usage.split_session(plan_then_code, [], "short", repair=True)["stages"]
    assert "repair" in stages and "code" not in stages


def test_second_record_starts_after_the_first(plan_then_code: Path):
    """A second record in the same session counts only what came after the first."""
    first = {"session": "s1", "last_uuid": "a2", "agents": ["agent-r.jsonl"]}
    stages = usage.split_session(plan_then_code, [first], "short", False)["stages"]
    assert set(stages) == {"code"}
    assert stages["code"][f"{OPUS} high"]["output"] == 600


def test_no_skill_uses_the_fallback(tmp_path: Path):
    """A session that never called a pipeline skill is the fallback stage."""
    main = write_jsonl(tmp_path / "x.jsonl", [reply("a", "T1")])
    assert set(usage.split_session(main, [], "merge", False)["stages"]) == {"merge"}


def test_duplicate_blocks_count_once(tmp_path: Path):
    """Entries of one response share its id and usage: counted once."""
    one, two = reply("a", "T1"), reply("b", "T1")
    two["message"]["id"] = one["message"]["id"]
    main = write_jsonl(tmp_path / "x.jsonl", [one, two])
    stages = usage.split_session(main, [], "code", False)["stages"]
    assert stages["code"][f"{OPUS} high"]["output"] == 100


def test_typed_command_starts_a_stage(tmp_path: Path):
    """A typed /dev-ship starts the merge stage, like a Skill call."""
    typed = {
        "type": "user",
        "timestamp": "T2",
        "message": {"content": "<command-name>/dev-ship</command-name>"},
    }
    main = write_jsonl(
        tmp_path / "x.jsonl",
        [skill_call("a", "T1", "dev-code"), typed, reply("b", "T3")],
    )
    assert set(usage.split_session(main, [], "short", False)["stages"]) == {
        "code",
        "merge",
    }


def test_comment_round_trip(plan_then_code: Path):
    """The comment's hidden marker reads back as the record."""
    record = usage.split_session(plan_then_code, [], "short", False)
    body = usage.comment_body(record)
    assert body.startswith("צריכה: תכנון")
    assert usage.records_in([{"body": body}, {"body": "שאלה"}]) == [record]


def test_record_without_transcript_exits_1(tmp_path: Path, monkeypatch):
    """No transcript: exit 1, nothing posted."""
    monkeypatch.setattr(usage.Path, "home", lambda: tmp_path)
    assert usage.main(["record", "5", "--repo", "o/r"]) == 1


def test_record_dry_run_prints(plan_then_code: Path, monkeypatch, capsys):
    """--dry-run prints the comment and posts nothing."""
    posted = []
    monkeypatch.setattr(usage, "post_comment", lambda *a: posted.append(a))
    code = usage.main(
        ["record", "5", "--repo", "o/r", "--transcript", str(plan_then_code)]
        + ["--dry-run"]
    )
    assert code == 0 and not posted
    assert "stage-usage" in capsys.readouterr().out


def test_record_on_two_issues_splits_and_does_not_count_twice(
    plan_then_code: Path, tmp_path: Path, monkeypatch
):
    """Two issues share the usage evenly; a second run finds nothing new."""
    monkeypatch.setattr(usage.Path, "home", lambda: tmp_path)
    posted = []
    monkeypatch.setattr(usage, "post_comment", lambda *a: posted.append(a))
    args = ["record", "5", "6", "--repo", "o/r", "--transcript", str(plan_then_code)]
    assert usage.main(args) == 0
    assert [p[1] for p in posted] == [5, 6]
    record = usage.records_in([{"body": posted[0][2]}])[0]
    assert record["issues"] == [5, 6]
    assert record["stages"]["code"][f"{OPUS} high"]["output"] == 300
    assert usage.main(args) == 0
    assert len(posted) == 2


def test_share_divides_evenly():
    """A record on three issues gives each a third, rounded."""
    shared = usage.share({"code": {"m": {"output": 10}}}, 3)
    assert shared == {"code": {"m": {"output": 3}}}


# ---------- sessions and the baseline ----------


def model_usage(cost: float | None = None, output: int = 1000) -> dict:
    """A modelUsage block of one Opus session; cost defaults to the right one."""
    entry = {
        "inputTokens": 0,
        "cacheCreationEphemeral5mInputTokens": 0,
        "cacheCreationEphemeral1hInputTokens": 0,
        "cacheReadInputTokens": 0,
        "outputTokens": output,
    }
    entry["costUSD"] = output * 20 / 1_000_000 if cost is None else cost
    return {OPUS: entry}


@pytest.mark.parametrize(
    ("title", "tags", "expected"),
    [
        ("r: claude/spec-x", ["repo:o/r", "issue:7"], ("o/r", 7, "spec")),
        ("r: claude/issue-7-x", ["repo:o/r", "issue:7"], ("o/r", 7, "plan_code")),
        ("r: claude/issue-7-x (קוד)", ["repo:o/r", "issue:7"], ("o/r", 7, "code")),
        ("r: claude/issue-7-x (תיקון)", [], ("o/r", 7, "repair")),
        ("r: מתזמר הספרינט", [], (None, None, "orchestrator")),
        ("תחקור את #7", [], (None, None, "short")),
        ("r: תחקור את #7", [], ("o/r", 7, "plan_code")),
        ("x: תחקור את #7", [], (None, None, "short")),
        ('בדיקת ספרינט "מתזמר במחשב"', [], (None, None, "short")),
    ],
)
def test_session_place(title, tags, expected):
    """A session's repo, issue and stage come from its tags and title."""
    row = {"title": title, "tags": tags}
    assert usage.session_place(row, ["o/r"]) == expected


def test_copy_that_does_not_match_the_prices_is_rejected():
    """A cost more than 2% off the prices means a number was copied wrong."""
    models, why = usage.session_usage({"model_usage": model_usage(cost=1.0)})
    assert models is None and "לא תואמת" in why
    models, why = usage.session_usage({"model_usage": model_usage()})
    assert why is None and models[OPUS]["output"] == 1000


def test_build_baseline():
    """Tasks get their sessions by stage; a task with no session is missing."""
    merged = [
        {"repo": "o/r", "issue": 7, "closed_at": "2026-12-06"},
        {"repo": "o/r", "issue": 8, "closed_at": "2026-12-05"},
    ]
    rows = [
        {
            "id": "a",
            "title": "r: claude/spec-x",
            "tags": ["repo:o/r", "issue:7"],
            "created_at": "2026-12-04",
            "model_usage": model_usage(),
        },
        {
            "id": "b",
            "title": "r: claude/issue-7-x",
            "tags": ["repo:o/r", "issue:7"],
            "created_at": "2026-12-05",
            "model_usage": model_usage(output=2000),
        },
        {
            "id": "c",
            "title": "r: מתזמר הספרינט",
            "created_at": "2026-12-04",
            "model_usage": model_usage(),
        },
        {"id": "d", "title": "r: claude/issue-99-old", "model_usage": model_usage()},
    ]
    result = usage.build_baseline(rows, merged, ["o/r"])
    assert result["merged_count"] == 2
    assert [t["issue"] for t in result["tasks"]] == [7]
    assert set(result["tasks"][0]["stages"]) == {"spec", "plan_code"}
    assert result["missing"][0]["issue"] == 8
    assert "orchestrator" in result["period_stages"]


# ---------- the report ----------


def opus_stage(output: int) -> dict:
    """A stage that used `output` Opus output tokens."""
    return {f"{OPUS} high": {"output": output}}


def test_average_per_task_and_period():
    """Task stages average over measured tasks, period stages over all merged."""
    tasks = [
        {"stages": {"code": opus_stage(1_000_000)}},
        {"stages": {"code": opus_stage(3_000_000), "plan": opus_stage(1_000_000)}},
    ]
    period = {"orchestrator": opus_stage(4_000_000)}
    result = usage.average(tasks, period, merged_count=4)
    assert result["code"]["cost"] == pytest.approx(40.0)
    assert result["plan"]["cost"] == pytest.approx(10.0)
    assert result["plan_code"]["cost"] == pytest.approx(50.0)
    tasks.append({"stages": {"plan_code": opus_stage(6_000_000)}})
    combined = usage.average(tasks, {}, merged_count=3)["plan_code"]["cost"]
    assert combined == pytest.approx((20 + 60 + 20 + 120) / 3)
    assert result["orchestrator"]["cost"] == pytest.approx(20.0)


def test_report_text_says_when_there_is_too_little_after():
    """Fewer than five tasks after the change: the report says so and stops there."""
    before = {"code": {"tokens": 1e6, "cost": 10.0, "models": [OPUS], "priced": True}}
    text = usage.report_text(before, {}, 2, [])
    assert "| קידוד | 10.00 |" in text
    assert "לא מספיק כדי להסיק" in text
    assert "לא מספיק" not in usage.report_text(before, before, 5, [])


def test_escalations_and_repair_rounds():
    """Escalations count by reason; each repair round names its models."""
    tasks = [
        {
            "repo": "o/r",
            "issue": 1,
            "records": [
                {"escalations": [{"reason": "בדיקות אדומות"}], "stages": {}},
                {"repair": True, "stages": {"repair": {f"{SONNET} medium": {}}}},
            ],
        }
    ]
    lines = "\n".join(usage.escalation_lines(tasks))
    assert "בדיקות אדומות: 1" in lines
    assert f"o/r#1 סבב 1 ({SONNET} medium)" in lines


def test_sum_check_flags_a_gap():
    """A task whose records and sessions differ by more than 10% is flagged."""
    task = {
        "repo": "o/r",
        "issue": 7,
        "records": [{"session": "s"}],
        "stages": {"code": opus_stage(1000)},
    }
    close = {"title": "r: claude/issue-7-x", "model_usage": model_usage(output=1050)}
    far = {"title": "r: claude/issue-7-x", "model_usage": model_usage(output=2000)}
    assert usage.sum_check([task], [close], ["o/r"]) == []
    assert len(usage.sum_check([task], [far], ["o/r"])) == 1


def test_report_end_to_end(tmp_path: Path, monkeypatch, capsys):
    """The report runs over a baseline and an issue without records, and exits 0."""
    base = {
        "repos": ["o/r"],
        "period": {"from": "2026-12-01", "to": "2026-12-05"},
        "merged_count": 1,
        "tasks": [{"repo": "o/r", "issue": 1, "stages": {"code": opus_stage(10)}}],
        "missing": [],
        "period_stages": {},
    }
    path = tmp_path / "b.json"
    path.write_text(json.dumps(base), encoding="utf-8")
    monkeypatch.setattr(
        usage,
        "merged_tasks",
        lambda repos: [{"repo": "o/r", "issue": 9, "closed_at": "2026-12-06"}],
    )
    monkeypatch.setattr(usage, "api_list", lambda path: [])
    assert usage.main(["report", "--baseline", str(path)]) == 0
    out = capsys.readouterr().out
    assert "o/r#9: אין רשומת צריכה" in out
    assert "| קידוד |" in out


def test_report_without_baseline_exits_1(tmp_path: Path):
    """No baseline file: exit 1."""
    assert usage.main(["report", "--baseline", str(tmp_path / "none.json")]) == 1


def test_unpriced_model_is_marked():
    """A stage with a model that has no price gets a star and a line."""
    row = {"tokens": 1e6, "cost": 1.0, "models": ["x"], "priced": False}
    text = usage.report_text({"code": row}, {}, 5, [])
    assert "| קידוד | 1.00\\* |" in text and "בלי מחיר" in text


def test_period_adds_to_what_tasks_recorded():
    """A period stage adds to the same stage recorded on tasks, not replaces it."""
    tasks = [{"stages": {"short": opus_stage(1_000_000)}}]
    result = usage.average(tasks, {"short": opus_stage(1_000_000)}, merged_count=2)
    assert result["short"]["cost"] == pytest.approx(20 + 10)


def test_baseline_task_with_a_rejected_session_is_missing():
    """Half a task is not averaged: it goes to missing with the reason."""
    merged = [{"repo": "o/r", "issue": 7, "closed_at": "2026-12-06"}]
    good = {
        "id": "a",
        "title": "r: claude/spec-x",
        "tags": ["repo:o/r", "issue:7"],
        "created_at": "2026-12-04",
        "model_usage": model_usage(),
    }
    bad = {**good, "id": "b", "title": "r: claude/issue-7-x", "model_usage": None}
    result = usage.build_baseline([good, bad], merged, ["o/r"])
    assert result["tasks"] == []
    assert result["missing"][0]["reason"].startswith("חלק מהסשנים")


def test_baseline_counts_only_tasks_merged_in_the_period():
    """The period stages divide by the tasks merged after the first session."""
    merged = [
        {"repo": "o/r", "issue": 7, "closed_at": "2026-12-06"},
        {"repo": "o/r", "issue": 6, "closed_at": "2026-12-01"},
    ]
    rows = [
        {
            "id": "a",
            "title": "r: claude/issue-7-x",
            "tags": ["repo:o/r", "issue:7"],
            "created_at": "2026-12-04",
            "model_usage": model_usage(),
        }
    ]
    assert usage.build_baseline(rows, merged, ["o/r"])["merged_count"] == 1


def test_sum_check_keeps_repos_apart():
    """The same issue number in another repo is not this task's session."""
    task = {
        "repo": "o/r",
        "issue": 7,
        "records": [{"session": "s"}],
        "stages": {"code": opus_stage(1000)},
    }
    other = {
        "title": "q: claude/issue-7-x",
        "tags": ["repo:o/q", "issue:7"],
        "model_usage": model_usage(output=9000),
    }
    assert usage.sum_check([task], [other], ["o/r", "o/q"]) == []


def test_sum_check_skips_a_shared_record():
    """A record split between issues is a share of the session, not a gap."""
    task = {
        "repo": "o/r",
        "issue": 7,
        "records": [{"session": "s", "issues": [7, 8]}],
        "stages": {"code": opus_stage(1000)},
    }
    far = {"title": "r: claude/issue-7-x", "model_usage": model_usage(output=2000)}
    assert usage.sum_check([task], [far], ["o/r"]) == []


def test_unreadable_transcript_exits_1(tmp_path: Path):
    """A transcript with no readable line, or bad UTF-8, exits 1 and posts nothing."""
    path = tmp_path / "x.jsonl"
    path.write_bytes(b"not json\n\xff\xfe\n")
    assert usage.main(["record", "5", "--repo", "o/r", "--transcript", str(path)]) == 1


def test_orchestrator_session_records_nothing(tmp_path: Path, monkeypatch, capsys):
    """dev-ship inside the orchestrator does not record: it is measured per period."""
    posted = []
    monkeypatch.setattr(usage, "post_comment", lambda *a: posted.append(a))
    main = write_jsonl(
        tmp_path / "o.jsonl",
        [skill_call("a", "T1", "dev-orchestrate"), skill_call("b", "T2", "dev-ship")],
    )
    args = ["record", "5", "--repo", "o/r", "--transcript", str(main)]
    assert usage.main(args) == 0 and not posted
    assert "per period" in capsys.readouterr().out


def test_hebrew_reviewer_brief_is_found(tmp_path: Path):
    """A Hebrew brief given as a content list still marks the agent as a reviewer."""
    main = write_jsonl(
        tmp_path / "s.jsonl", [skill_call("a", "T1", "dev-code"), reply("b", "T2")]
    )
    write_jsonl(
        tmp_path / "s" / "subagents" / "agent-h.jsonl",
        [
            {
                "type": "user",
                "timestamp": "T3",
                "message": {
                    "content": [{"type": "text", "text": "סוקר: קרא את ה-diff"}]
                },
            },
            reply("r", "T4"),
        ],
    )
    assert "review_code" in usage.split_session(main, [], "short", False)["stages"]


def test_meta_description_decides_the_reviewer(tmp_path: Path):
    """The description in the agent's meta file wins over its brief."""
    main = write_jsonl(
        tmp_path / "s.jsonl", [skill_call("a", "T1", "dev-code"), reply("b", "T2")]
    )
    agent = write_jsonl(
        tmp_path / "s" / "subagents" / "agent-m.jsonl",
        [
            {"type": "user", "timestamp": "T3", "message": {"content": "review x"}},
            reply("r", "T4"),
        ],
    )
    agent.with_suffix(".meta.json").write_text(
        json.dumps({"description": "Copy session usage", "agentType": "general"})
    )
    stages = usage.split_session(main, [], "short", False)["stages"]
    assert "review_code" not in stages


def test_models_line_names_each_stage_in_order():
    """S-1.104: the hand-off line, plan and code in one session, the reviewer apart."""
    line = usage.models_line(
        [
            {
                "code": {f"{SONNET} medium": {}},
                "review_code": {f"{OPUS} high": {}},
            },
            {"plan": {f"{OPUS} high": {}}, "code": {f"{OPUS} high": {}}},
        ]
    )
    assert line == (
        "מודלים: תכנון Opus high · קידוד Opus high, Sonnet medium"
        " · הסוקר שבתוך הקידוד Opus high"
    )


def test_models_line_with_no_data():
    assert usage.models_line([]) == "מודלים: אין נתונים"


def test_model_name_keeps_an_unknown_model():
    assert usage.model_name("gpt-x low") == "gpt-x low"
    assert usage.model_name("claude-haiku-5-5") == "Haiku"


def test_models_reads_issue_and_session_and_posts_nothing(
    plan_then_code: Path, tmp_path: Path, monkeypatch, capsys
):
    """An earlier spec record on the issue, and this session's plan, code and review."""
    monkeypatch.setattr(usage.Path, "home", lambda: tmp_path)
    earlier = {"stages": {"spec": {f"{OPUS} high": {"output": 1}}}}
    body = f"x\n<!-- stage-usage: {json.dumps(earlier)} -->"
    monkeypatch.setattr(usage, "api_list", lambda path: [{"body": body}])
    monkeypatch.setattr(usage, "post_comment", lambda *a: pytest.fail("posted"))
    code = usage.main(
        ["models", "5", "--repo", "o/r", "--transcript", str(plan_then_code)]
    )
    assert code == 0
    assert capsys.readouterr().out.strip() == (
        "מודלים: אפיון Opus high · תכנון Opus high · קידוד Opus high"
        " · הסוקר שבתוך הקידוד Opus high"
    )


def test_models_without_transcript_uses_the_issue(tmp_path: Path, monkeypatch, capsys):
    """No transcript (a session already gone): the line from the issue alone."""
    monkeypatch.setattr(usage.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(usage, "api_list", lambda path: [])
    assert usage.main(["models", "5", "--repo", "o/r"]) == 0
    assert capsys.readouterr().out.strip() == "מודלים: אין נתונים"


def test_models_when_github_fails_says_so(
    plan_then_code: Path, tmp_path: Path, monkeypatch, capsys
):
    """A failed read of the issue: the session's line, a note, exit 1, no traceback."""
    monkeypatch.setattr(usage.Path, "home", lambda: tmp_path)

    def fail(path):
        raise SystemExit("gh api failed")

    monkeypatch.setattr(usage, "api_list", fail)
    code = usage.main(
        ["models", "5", "--repo", "o/r", "--transcript", str(plan_then_code)]
    )
    out = capsys.readouterr()
    assert code == 1
    assert out.out.strip().endswith("(בלי השלבים שעל ה-issue: GitHub לא נקרא)")
    assert out.out.startswith("מודלים: תכנון Opus high")
    assert "gh api failed" in out.err


def test_after_tasks_stops_at_until(monkeypatch):
    """A task closed after `until` is left for the next window; `since` is exclusive."""
    closed = ["2026-12-06", "2026-12-07", "2026-12-08"]
    monkeypatch.setattr(
        usage,
        "merged_tasks",
        lambda repos: [
            {"repo": "o/r", "issue": n, "closed_at": c} for n, c in enumerate(closed)
        ],
    )
    monkeypatch.setattr(usage, "api_list", lambda path: [])
    _, missing, count = usage.after_tasks(["o/r"], "2026-12-06", "2026-12-07")
    assert count == 1
    assert [m["issue"] for m in missing] == [1]


def test_build_report_returns_what_report_prints(tmp_path: Path, monkeypatch, capsys):
    """`build_report` gives the same text `report` prints, plus the data behind it."""
    base = {
        "repos": ["o/r"],
        "period": {"from": "2026-12-01", "to": "2026-12-05"},
        "merged_count": 1,
        "tasks": [{"repo": "o/r", "issue": 1, "stages": {"code": opus_stage(10)}}],
        "missing": [],
        "period_stages": {},
    }
    path = tmp_path / "b.json"
    path.write_text(json.dumps(base), encoding="utf-8")
    monkeypatch.setattr(usage, "merged_tasks", lambda repos: [])
    args = ["report", "--baseline", str(path)]
    assert usage.main(args) == 0
    printed = capsys.readouterr().out.strip()
    text, after, tasks = usage.build_report(
        Namespace(baseline=str(path), repo=None, sessions=None, since=None)
    )
    assert text.strip() == printed
    assert tasks == []


def test_new_escalations_skip_what_a_record_already_carries():
    """S-1.105: a marker is copied to one record only, and a broken one is skipped."""
    marker = {"body": "<!-- escalation: code בדיקות אדומות -->"}
    broken = {"body": "<!-- escalation: -->"}
    assert usage.new_escalations([marker, broken]) == [
        {"stage": "code", "reason": "בדיקות אדומות"}
    ]
    record = {
        "body": usage.comment_body(
            {
                "stages": {},
                "escalations": [{"stage": "code", "reason": "בדיקות אדומות"}],
            }
        )
    }
    assert usage.new_escalations([marker, record]) == []
    assert usage.new_escalations([]) == []


def test_escalation_note_for_marker_and_override():
    marker = {"body": "<!-- escalation: code בדיקות אדומות -->"}
    assert usage.escalation_note([marker], []) == "הסלמה: code, בדיקות אדומות"
    assert usage.escalation_note([], ["strong-model"]) == "עקיפה ידנית"
    assert usage.escalation_note([], ["task"]) == ""


def test_merge_review_skill_is_the_review_merge_stage(tmp_path: Path):
    """A turn under dev-merge-review counts to the pre-merge reviewer (S-1.99)."""
    main = write_jsonl(
        tmp_path / "s2.jsonl",
        [
            {"type": "user", "uuid": "u0", "timestamp": "T00", "sessionId": "s2"},
            skill_call("a1", "T01", "dev-merge-review"),
            reply("a2", "T02", output=700),
        ],
    )
    result = usage.split_session(main, [], "short", repair=False)
    assert set(result["stages"]) == {"review_merge"}
