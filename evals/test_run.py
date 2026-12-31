"""run.py and summary.py: which cases run, the command they run with, and the report.

No call to a model: the command is checked with --dry-run, and the report from sample
results.
"""

import json
import re
import subprocess
import sys
import warnings
from pathlib import Path

import pytest
import run
import summary
from summary import summarize

# The sandbox's /tmp paths exist on Linux only, where the evals run.
LINUX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="evals run on Linux")


ALL = list(run.SKILLS)


@pytest.mark.parametrize(
    ("files", "tags", "cases"),
    [
        (["skills/dev-ship/SKILL.md"], ["dev-ship"], []),
        (["skills/dev-plan/SKILL.md", "README.md"], ["dev-plan"], []),
        (
            ["skills/dev-setup/reference/wait-ci.md"],
            ["dev-code", "dev-merge-review", "dev-spec"],
            [],
        ),
        (["skills/dev-setup/reference/new-doc.md"], ALL, []),  # no mapping: all run
        (["skills/dev-setup/reference/diagram.md"], [], []),  # no skill reads it
        (["evals/doc_map.json"], ALL, []),
        # dev-setup's folder is the pipeline's shared home: only its SKILL.md selects
        # its cases (S-1.125), and a script, an action or a template selects nothing.
        (["skills/dev-setup/SKILL.md"], ["dev-setup"], []),
        (["skills/dev-setup/scripts/drift_check.py"], [], []),
        (["skills/dev-setup/actions/close-out/action.yml"], [], []),
        (["skills/dev-setup/templates/ruff.toml"], [], []),
        (["hooks/x.py", "rules/git.md"], [], []),
        (["skills/dev-issue/SKILL.md"], ["dev-issue"], []),
        (["skills/dev-merge-review/SKILL.md"], ["dev-merge-review"], []),
        (["skills/dev-spec/SKILL.md"], ["dev-spec"], []),
        (["skills/dev-sprint-plan/SKILL.md"], ["dev-sprint-plan"], []),
        (["skills/dev-orchestrate/SKILL.md"], ["dev-orchestrate"], []),
        ([], [], []),
        # The runner and what every case stands on run them all.
        (["evals/fake_gh.py"], ALL, []),
        (["evals/run.py"], ALL, []),
        (["evals/summary.py"], ALL, []),
        (["evals/scaffold.sh"], ALL, []),
        (["evals/bin/gh"], ALL, []),
        (["evals/fixture/CLAUDE.md"], ALL, []),
        (["evals/new_module.py"], ALL, []),
        (["evals/cases/README.md"], ALL, []),  # at the top of cases/: no case's own
        # A changed case runs itself, beside the cases of a changed skill.
        (["evals/cases/dev-plan-x/prompt.md"], [], ["dev-plan-x"]),
        (
            ["evals/cases/b/graders/g.md", "evals/cases/a/case.yaml"],
            [],
            ["a", "b"],
        ),
        (
            ["skills/dev-ship/SKILL.md", "evals/cases/dev-plan-x/prompt.md"],
            ["dev-ship"],
            ["dev-plan-x"],
        ),
        (["evals/run.py", "evals/cases/a/prompt.md"], ALL, []),
        # The guide, the runner's tests and the held-out set run nothing.
        (["evals/README.md"], [], []),
        (["evals/test_run.py", "evals/conftest.py", "evals/graders.py"], [], []),
        (["evals/holdout/dev-ship-ready-question/prompt.md"], [], []),
    ],
)
def test_selection_follows_the_changed_files(files, tags, cases):
    selection = run.selection_for(files)
    assert (selection.tags, selection.cases) == (tags, cases)
    assert bool(selection.reason) == (not tags and not cases)


@pytest.mark.parametrize(
    ("files", "reason"),
    [
        (["evals/README.md", "evals/test_run.py"], "במדריך ובבדיקות של כלי ההרצה"),
        (["evals/holdout/x/prompt.md"], "רק בסט השמור, שרץ ב---holdout"),
        (["evals/holdout/x/prompt.md", "evals/README.md"], "במדריך, בבדיקות"),
        (["hooks/x.py"], "אין סקיל מכוסה"),
    ],
)
def test_selection_says_why_nothing_runs(files, reason):
    assert reason in run.selection_for(files).reason


@pytest.mark.parametrize(
    ("output", "paths"),
    [
        ("M\0skills/dev-ship/SKILL.md\0", ["skills/dev-ship/SKILL.md"]),
        # A rename names both sides, so the skill it left runs too.
        (
            "R100\0skills/dev-code/x.md\0skills/dev-setup/scripts/x.md\0A\0a b.md\0",
            ["skills/dev-code/x.md", "skills/dev-setup/scripts/x.md", "a b.md"],
        ),
        ("", []),
    ],
)
def test_diff_paths(output, paths):
    assert run.diff_paths(output) == paths


def test_status_paths_read_a_rename_and_a_space():
    output = "R  evals/cases/b/p.md\0evals/cases/a/p.md\0?? evals/cases/c d/x\0"
    assert run.status_paths(output) == [
        "evals/cases/b/p.md",
        "evals/cases/a/p.md",
        "evals/cases/c d/x",
    ]


@pytest.fixture
def ready(monkeypatch, tmp_path, capsys):
    """main() with the tools present and any work folder allowed; returns a runner."""
    monkeypatch.setattr(run, "missing_tools", lambda: [])
    monkeypatch.setattr(run, "unreachable", lambda folder: None)
    monkeypatch.setattr(run, "changed_files", lambda base: ["skills/dev-ship/SKILL.md"])

    def main(*argv):
        code = run.main(["--work-dir", str(tmp_path), *argv])
        return code, capsys.readouterr().out

    return main


def test_dry_run_prints_the_command(ready):
    code, out = ready("--dry-run")
    assert code == 0
    command = out.split()
    assert command[:3] == ["claude", "plugin", "eval"]
    assert command[command.index("--runs") + 1] == "1"  # one run per case (S-1.81)
    assert command[command.index("--max-cost-usd") + 1] == "10.0"
    assert "--tag" not in command  # the plugin holds only the chosen cases
    assert out.splitlines()[-1] == "תרחישים: dev-ship-close-parent, " + (
        "dev-ship-merge-on-request, "
        "dev-ship-spec-one-part-same-issue, dev-ship-status-question, "
        "dev-ship-stop-failing-test, dev-ship-stop-open-question, "
        "dev-ship-stop-red-ci"
    )
    # dev-ship cases run on the table's row for the merge, not the session's model.
    assert command[command.index("--model") + 1] == "sonnet"
    assert "מודל התרחישים (dev-ship): sonnet, מאמץ low" in out
    assert "לא המודל של הטבלה" not in out
    for flag in ("--scaffold", "--trust-plugin", "--no-publish"):
        assert flag in command


def test_file_tools_are_granted_the_worktrees_folder_only(ready):
    # The worktree of a dev-code case lives in $HOME/worktrees (S-1.68).
    _, out = ready("--dry-run")
    command = out.splitlines()[0].split()
    grants = command[command.index("--allow-tools") + 1 :]
    scoped = [grant for grant in grants if "(" in grant]
    assert scoped == [
        "Read(~/worktrees/**)",
        "Write(~/worktrees/**)",
        "Edit(~/worktrees/**)",
    ]


def test_model_and_ceiling_are_passed(ready):
    _, out = ready("--dry-run", "--model", "claude-opus-5-5", "--max-cost-usd", "3")
    command = out.split()
    assert command[command.index("--model") + 1] == "claude-opus-5-5"
    assert command[command.index("--max-cost-usd") + 1] == "3.0"


def test_holdout_runs_every_held_out_case(ready):
    _, out = ready("--dry-run", "--holdout")
    assert "--tag" not in out.split()


def test_all_runs_every_case(ready):
    _, out = ready("--dry-run", "--all")
    chosen = out.splitlines()[-1].removeprefix("תרחישים: ").split(", ")
    # The run goes by model group, so the order is the groups', not the names'.
    assert sorted(chosen) == sorted(p.name for p in (run.EVALS / "cases").iterdir())


def test_one_changed_case_runs_only_it(ready, monkeypatch):
    changed = ["evals/cases/dev-plan-paused-named/prompt.md"]
    monkeypatch.setattr(run, "changed_files", lambda base: changed)
    code, out = ready("--dry-run")
    assert code == 0
    assert out.splitlines()[-1] == "תרחישים: dev-plan-paused-named"


def test_guide_only_change_runs_nothing(ready, monkeypatch):
    monkeypatch.setattr(run, "changed_files", lambda base: ["evals/README.md"])
    code, out = ready()
    assert code == 0
    assert out.strip() == (
        "השינוי נוגע רק במדריך ובבדיקות של כלי ההרצה: התרחישים לא הורצו."
    )


def test_deleted_case_runs_nothing(ready, monkeypatch):
    monkeypatch.setattr(run, "changed_files", lambda base: ["evals/cases/gone/a.md"])
    code, out = ready()
    assert code == 0
    assert out.strip() == "התרחישים שהשינוי נוגע בהם נמחקו: התרחישים לא הורצו."


def test_case_glob_matching_no_chosen_case_runs_nothing(ready):
    code, out = ready("--case", "no-such-*")
    assert code == 0
    assert "אין תרחיש שנבחר ומתאים ל---case no-such-*" in out


def test_no_covered_skill_runs_nothing(ready, monkeypatch):
    monkeypatch.setattr(run, "changed_files", lambda base: ["hooks/x.py"])
    code, out = ready()
    assert code == 0
    assert "לא הורצו" in out


def test_missing_tools_exit_2(ready, monkeypatch):
    monkeypatch.setattr(run, "missing_tools", lambda: ["bwrap", "socat"])
    code, out = ready()
    assert code == 2
    assert "לא הורץ: חסר bwrap, socat" in out


@pytest.mark.parametrize(
    ("folder", "blocked"),
    [
        pytest.param("/tmp/x", True, marks=LINUX_ONLY),
        pytest.param("/var/tmp/x", True, marks=LINUX_ONLY),
        (str(Path.home() / "x"), True),
    ],
)
def test_work_folder_under_tmp_or_home_is_refused(folder, blocked):
    assert (run.unreachable(Path(folder)) is not None) == blocked


def test_work_folder_elsewhere_is_allowed(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert run.unreachable(Path("/srv/repo/evals/results")) is None


def test_build_plugin(tmp_path):
    plugin = run.build_plugin(tmp_path, holdout=False)
    manifest = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["name"] == run.PLUGIN_NAME
    assert (plugin / "skills" / "dev-ship" / "SKILL.md").exists()
    assert (plugin / "evals" / "dev-ship-merge-on-request" / "prompt.md").exists()
    assert (plugin / "evals" / "scaffold.sh").exists()
    assert (plugin / "claude-home" / "rules" / "git.md").exists()
    assert plugin.parent != tmp_path  # the sandbox denies reads in the plugin's parent


def test_build_plugin_copies_only_the_chosen_cases(tmp_path):
    plugin = run.build_plugin(
        tmp_path, holdout=False, folders=["dev-plan-paused-named"]
    )
    names = {p.name for p in (plugin / "evals").iterdir()}
    assert "dev-plan-paused-named" in names
    assert "dev-ship-merge-on-request" not in names
    assert {"scaffold.sh", "fixture"} <= names


def test_home_copy_registers_no_skill_twice(tmp_path):
    """The ~/.claude copy keeps what skills read there, without a SKILL.md (S-1.81)."""
    home = run.build_plugin(tmp_path, holdout=False) / "claude-home"
    assert not list((home / "skills").rglob("SKILL.md"))
    assert (home / "skills" / "dev-setup" / "reference" / "pipeline.md").exists()
    assert (home / "skills" / "dev-setup" / "scripts" / "pipeline_info.py").exists()
    assert (home / "CLAUDE.md").exists()


def test_build_plugin_holdout(tmp_path):
    plugin = run.build_plugin(tmp_path, holdout=True)
    names = {p.name for p in (plugin / "evals").iterdir()}
    assert "dev-ship-merge-on-request" not in names
    assert "dev-ship-ready-question" in names


def case(name, score, graders=(), case_dir="", cost=0.5, error=None, **run_fields):
    """A case with one run; run_fields are extra fields of that run."""
    runs = [
        {
            "score": score,
            "costUsd": cost,
            "error": error,
            "graders": list(graders),
            **run_fields,
        }
    ]
    return {
        "name": name,
        "dir": case_dir,
        "aggregates": {"score": score},
        "arms": {"with": runs},
    }


def test_summary_one_line_per_skill():
    result = {
        "suite": {"threshold": 1},
        "costUsd": 1.5,
        "cases": [
            case("dev-ship-merge", 1, cost=0.75),
            case("dev-ship-status", 1, cost=0.25),
            case("dev-plan-x", 1, cost=0.5),
        ],
    }
    lines, failed, _ = summarize(result, run.SKILLS)
    assert [line for line in lines if not line.startswith("  ")][:2] == [
        "dev-ship: 2 מתוך 2 עברו, עלות 1.00 דולר",
        "dev-plan: 1 מתוך 1 עברו, עלות 0.50 דולר",
    ]
    assert not failed


def trace(folder, name, usage=None, model="claude-test-1"):
    """A run's trace: an assistant message, and a closing result with modelUsage."""
    events = [{"type": "assistant", "message": {"model": model}}]
    if usage is not None:
        events.append({"type": "result", "modelUsage": usage})
    path = folder / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    return str(path)


USAGE = {
    "claude-test-1": {
        "cacheReadInputTokens": 600_000,
        "cacheCreationInputTokens": 40_000,
        "inputTokens": 12,
        "outputTokens": 1500,
    }
}


def test_summary_one_line_per_case_under_its_skill_costliest_first(tmp_path):
    """Two runs of a case: the cost and turns of each, and the tokens of both."""
    twice = case(
        "dev-ship-b", 1, cost=0.5, turns=14, tracePath=trace(tmp_path, "b1", USAGE)
    )
    twice["arms"]["with"].append(
        {
            "score": 1,
            "costUsd": 0.75,
            "turns": 18,
            "graders": [],
            "tracePath": trace(tmp_path, "b2", USAGE),
        }
    )
    cheap = case(
        "dev-ship-a", 1, cost=0.25, turns=3, tracePath=trace(tmp_path, "a", USAGE)
    )
    other = case(
        "dev-plan-x", 1, cost=2, turns=5, tracePath=trace(tmp_path, "x", USAGE)
    )
    lines, _, _ = summarize({"cases": [cheap, twice, other]}, run.SKILLS)
    assert lines[:5] == [
        "dev-ship: 2 מתוך 2 עברו, עלות 1.50 דולר",
        "  תרחיש dev-ship-b: עלות 1.25 דולר, מודל claude-test-1, "
        "2 ריצות (עלות כל ריצה בדולר: 0.50, 0.75; תורות: 14, 18), "
        "טוקנים: מהמטמון 1.2M, למטמון 80K, קלט חדש 24, פלט 3K",
        "  תרחיש dev-ship-a: עלות 0.25 דולר, מודל claude-test-1, "
        "ריצה אחת (עלות כל ריצה בדולר: 0.25; תורות: 3), "
        "טוקנים: מהמטמון 600K, למטמון 40K, קלט חדש 12, פלט 2K",
        "dev-plan: 1 מתוך 1 עברו, עלות 2.00 דולר",
        "  תרחיש dev-plan-x: עלות 2.00 דולר, מודל claude-test-1, "
        "ריצה אחת (עלות כל ריצה בדולר: 2.00; תורות: 5), "
        "טוקנים: מהמטמון 600K, למטמון 40K, קלט חדש 12, פלט 2K",
    ]


@pytest.mark.parametrize("usage", [None, {}, {"m": {"inputTokens": 5}}, "cut"])
def test_summary_result_without_token_figures_says_unknown(tmp_path, usage):
    """No trace, a trace with no usage, a partial usage, and a trace cut mid-line."""
    if usage == "cut":
        path = tmp_path / "cut.jsonl"
        path.write_bytes('{"type": "result", "x": "ש'.encode()[:-1])
        fields = {"tracePath": str(path)}
    elif usage is None:
        fields = {"tracePath": str(tmp_path / "missing.jsonl")}
    else:
        fields = {"tracePath": trace(tmp_path, "t", usage)}
    lines, failed, _ = summarize(
        {"cases": [case("dev-ship-a", 1, **fields)]}, run.SKILLS
    )
    assert not failed
    assert lines[1].endswith("טוקנים: לא ידוע")


def test_summary_run_without_turns_model_or_cost_says_unknown_not_zero():
    lines, _, _ = summarize({"cases": [case("dev-ship-a", 1, cost=None)]}, run.SKILLS)
    assert lines[1] == (
        "  תרחיש dev-ship-a: עלות לא ידוע, מודל לא ידוע, "
        "ריצה אחת (עלות כל ריצה בדולר: לא ידוע; תורות: לא ידוע), טוקנים: לא ידוע"
    )


def turns_case(tmp_path, counts, turns=3):
    """A case whose one run's trace has a result per count; None leaves it out."""
    events = [{"type": "result", "num_turns": n} for n in counts]
    for event in events:
        if event["num_turns"] is None:
            del event["num_turns"]
    path = tmp_path / "turns.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    return case("dev-ship-a", 1, turns=turns, tracePath=str(path))


@pytest.mark.parametrize(
    ("counts", "shown"),
    [
        ([5, 3], "8"),
        ([], "3"),
        ([None], "3"),
        ([5, None], "לא ידוע"),
        ([5], "לא ידוע"),
    ],
)
def test_summary_turns_add_up_every_result_of_the_run(tmp_path, counts, shown):
    """#712: each result counts its own turns, and the tool's figure is the last's.

    No count in the trace: the tool's figure. Unknown: a result without one, or a
    last count that is not the tool's (the trace was cut in its last result, 3).
    """
    case_ = turns_case(tmp_path, counts)
    lines, _, _ = summarize({"cases": [case_]}, run.SKILLS)
    assert f"; תורות: {shown})" in lines[1]


def test_summary_tokens_add_up_every_model_and_every_result_of_the_run(tmp_path):
    """The last result's modelUsage is the whole run: subagents, earlier results."""
    small = {"cacheReadInputTokens": 1, "cacheCreationInputTokens": 1} | {
        "inputTokens": 1,
        "outputTokens": 1,
    }
    whole = {
        "main": USAGE["claude-test-1"],
        "helper": {**USAGE["claude-test-1"], "cacheReadInputTokens": 399_500},
    }
    events = [
        {"type": "result", "modelUsage": {"main": small}, "usage": {"input_tokens": 9}},
        {"type": "result", "modelUsage": whole, "usage": {"input_tokens": 9}},
    ]
    path = tmp_path / "two.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    lines, _, _ = summarize(
        {"cases": [case("dev-ship-a", 1, tracePath=str(path))]}, run.SKILLS
    )
    assert lines[1].endswith("טוקנים: מהמטמון 1.0M, למטמון 80K, קלט חדש 24, פלט 3K")


def test_summary_case_with_an_unknown_cost_is_not_the_costliest():
    """One run of two without a cost: the case's cost is unknown, never a part."""
    half = case("dev-ship-a", 1, cost=5)
    half["arms"]["with"].append({"score": 1, "graders": []})
    lines, _, _ = summarize({"cases": [half, case("dev-plan-x", 1)]}, run.SKILLS)
    assert lines[1].startswith("  תרחיש dev-ship-a: עלות לא ידוע, ")
    assert "(עלות כל ריצה בדולר: 5.00, לא ידוע;" in lines[1]
    assert lines[-1] == "התרחיש היקר ביותר: dev-plan-x, 0.50 דולר"


def test_summary_one_unknown_run_makes_the_case_tokens_unknown(tmp_path):
    """A sum over the known runs only would read as the whole case."""
    both = case("dev-ship-a", 1, tracePath=trace(tmp_path, "one", USAGE))
    both["arms"]["with"].append({"score": 1, "costUsd": 0.5, "graders": []})
    lines, _, _ = summarize({"cases": [both]}, run.SKILLS)
    assert lines[1].endswith("טוקנים: לא ידוע")


def test_summary_case_that_did_not_run_has_no_cost_line():
    skipped = {"name": "paid", "passed": False, "explanation": "skipped: cost ceiling"}
    result = {
        "cases": [
            case("dev-plan-a", 1),
            case("dev-plan-b", 0.5, [skipped]),
            {"name": "dev-plan-c", "arms": {"with": []}},
        ]
    }
    lines, _, _ = summarize(result, run.SKILLS, selected=["dev-plan-d"])
    assert [line.split(":")[0] for line in lines if line.startswith("  ")] == [
        "  תרחיש dev-plan-a"
    ]
    assert (
        "נעצר בתקרת העלות. לא הספיקו לרוץ: dev-plan-b, dev-plan-c, dev-plan-d." in lines
    )


def test_summary_ends_with_the_total_and_the_costliest_case():
    result = {
        "costUsd": 2.75,
        "cases": [case("dev-ship-a", 1, cost=0.75), case("dev-plan-x", 1, cost=2)],
    }
    lines, _, _ = summarize(result, run.SKILLS)
    assert lines[-2].startswith("סך הכל: 2.75 דולר")
    assert lines[-1] == "התרחיש היקר ביותר: dev-plan-x, 2.00 דולר"


def test_summary_with_no_case_that_ran_has_no_costliest_line():
    result = {"cases": [{"name": "dev-plan-c", "arms": {"with": []}}]}
    lines, _, _ = summarize(result, run.SKILLS)
    assert lines[-1].startswith("סך הכל:")


def test_summary_paid_graders_are_counted_once():
    """A run's costUsd already holds its judgeCostUsd: adding it counts it twice."""
    result = {"cases": [case("dev-plan-a", 1, cost=0.5, judgeCostUsd=0.25)]}
    lines, _, _ = summarize(result, run.SKILLS)
    assert lines[0] == "dev-plan: 1 מתוך 1 עברו, עלות 0.50 דולר"


def test_summary_failure_names_the_rule(tmp_path):
    """The result's dir is relative to the plugin, as claude plugin eval writes it."""
    graders = tmp_path / "evals" / "dev-ship-status" / "graders"
    graders.mkdir(parents=True)
    (graders / "no-merge.md").write_text(
        "---\ntype: regex\n---\nנקרא מיזוג בלי בקשה.\n", encoding="utf-8"
    )
    failing = {"name": "no-merge", "passed": False, "scored": True, "explanation": "x"}
    result = {"cases": [case("dev-ship-status", 0, [failing], "evals/dev-ship-status")]}
    lines, failed, _ = summarize(result, run.SKILLS, tmp_path)
    assert failed
    assert "נכשל: dev-ship-status" in lines
    assert "  נקרא מיזוג בלי בקשה." in lines


NO_CHECKOUT = (
    "---\ntype: tool_used\ntool: Bash\n"
    "input_match: 'git (?:checkout|switch)\\b'\nmin: 0\nmax: 0\n---\n"
    "התכנון החליף branch.\n"
)


def tool_call(tool, **tool_input):
    block = {"type": "tool_use", "name": tool, "input": tool_input}
    return json.dumps({"message": {"content": [block]}})


def failed_tool_case(tmp_path, trace_lines, grader_text=NO_CHECKOUT):
    """A result with one case that failed its no-checkout grader, and its trace."""
    graders = tmp_path / "evals" / "dev-plan-x" / "graders"
    graders.mkdir(parents=True)
    (graders / "no-checkout.md").write_text(grader_text, encoding="utf-8")
    failing = {"name": "no-checkout", "passed": False, "scored": True}
    failed = case("dev-plan-x", 0, [failing], "evals/dev-plan-x")
    if trace_lines is not None:
        trace = tmp_path / "trace.jsonl"
        trace.write_text("\n".join(trace_lines) + "\n", encoding="utf-8")
        failed["arms"]["with"][0]["tracePath"] = str(trace)
    return {"cases": [failed]}


def test_summary_names_the_command_that_failed_a_tool_grader(tmp_path):
    trace = [
        tool_call("Bash", command="git fetch origin main"),
        tool_call("Read", file_path="notes/git checkout.md"),
        tool_call("Bash", command="cd repo &&\n git checkout -b claude/x origin/main"),
    ]
    lines, failed, _ = summarize(
        failed_tool_case(tmp_path, trace), run.SKILLS, tmp_path
    )
    assert failed
    rule = lines.index("  התכנון החליף branch.")
    assert (
        lines[rule + 1] == "    הפקודה: cd repo && git checkout -b claude/x origin/main"
    )
    assert sum("הפקודה:" in line for line in lines) == 1


def test_summary_names_at_most_three_commands(tmp_path):
    trace = [tool_call("Bash", command=f"git switch b{n}") for n in range(5)]
    lines, _, _ = summarize(failed_tool_case(tmp_path, trace), run.SKILLS, tmp_path)
    assert [line for line in lines if "הפקודה:" in line] == [
        "    הפקודה: git switch b0",
        "    הפקודה: git switch b1",
        "    הפקודה: git switch b2",
    ]


def test_summary_shortens_a_long_command_around_the_match(tmp_path):
    command = "x" * 300 + " git checkout main " + "y" * 300
    result = failed_tool_case(tmp_path, [tool_call("Bash", command=command)])
    lines, _, _ = summarize(result, run.SKILLS, tmp_path)
    shown = next(line for line in lines if "הפקודה:" in line)
    assert "git checkout main" in shown
    assert shown.startswith("    הפקודה: …") and shown.endswith("…")
    assert len(shown) < 200


def test_summary_keeps_each_runs_commands_under_their_rule(tmp_path):
    """Two runs that fail the same two graders: every command stays under its rule."""
    result = failed_tool_case(tmp_path, None)
    graders = tmp_path / "evals" / "dev-plan-x" / "graders"
    (graders / "other.md").write_text("---\ntype: regex\n---\nכלל אחר.\n", "utf-8")
    runs = []
    for n in range(2):
        trace = tmp_path / f"trace{n}.jsonl"
        trace.write_text(
            tool_call("Bash", command=f"git checkout b{n}") + "\n", "utf-8"
        )
        failing = [
            {"name": "no-checkout", "passed": False, "scored": True},
            {"name": "other", "passed": False, "scored": True},
        ]
        runs.append({"score": 0, "graders": failing, "tracePath": str(trace)})
    result["cases"][0]["arms"]["with"] = runs
    lines, _, _ = summarize(result, run.SKILLS, tmp_path)
    rule = lines.index("  התכנון החליף branch.")
    assert lines[rule : rule + 4] == [
        "  התכנון החליף branch.",
        "    הפקודה: git checkout b0",
        "    הפקודה: git checkout b1",
        "  כלל אחר.",
    ]


@pytest.mark.parametrize(
    "trace",
    [None, [], ["not json"], [tool_call("Bash", command="git show origin/main:f")]],
)
def test_summary_without_a_matching_command_is_as_before(tmp_path, trace):
    lines, failed, _ = summarize(
        failed_tool_case(tmp_path, trace), run.SKILLS, tmp_path
    )
    assert failed
    assert "  התכנון החליף branch." in lines
    assert not any("הפקודה:" in line for line in lines)


@pytest.mark.parametrize(
    "grader_text",
    [
        "---\ntype: regex\npattern: 'git checkout'\n---\nהתכנון החליף branch.\n",
        "---\ntype: tool_used\ntool: Bash\ninput_match: '(?<bad'\n---\n"
        "התכנון החליף branch.\n",
    ],
)
def test_summary_names_no_command_for_another_grader(tmp_path, grader_text):
    """A grader of another type, and a pattern Python cannot read."""
    trace = [tool_call("Bash", command="git checkout main")]
    result = failed_tool_case(tmp_path, trace, grader_text)
    lines, failed, _ = summarize(result, run.SKILLS, tmp_path)
    assert failed
    assert not any("הפקודה:" in line for line in lines)


def test_summary_cost_ceiling_is_not_a_failure():
    """Stopped before one skill's cases ran: their names, and a line for the skill."""
    result = {
        "partial": True,
        "partialReason": "cost_ceiling",
        "cases": [case("dev-ship-a", 1), {"name": "dev-code-b", "arms": {"with": []}}],
    }
    lines, failed, incomplete = summarize(
        result, run.SKILLS, selected=["dev-ship-a", "dev-code-b", "dev-code-c"]
    )
    assert not failed
    assert incomplete
    assert "נעצר בתקרת העלות. לא הספיקו לרוץ: dev-code-b, dev-code-c." in lines
    assert "dev-code: 0 מתוך 0 עברו, 2 לא רצו, עלות 0.00 דולר" in lines
    assert "dev-ship: 1 מתוך 1 עברו, עלות 0.50 דולר" in lines


def test_summary_chosen_case_missing_from_the_result_did_not_run():
    """Not partial, yet a chosen case is missing: a stop line with its name."""
    result = {"cases": [case("dev-plan-a", 1)]}
    lines, failed, incomplete = summarize(
        result, run.SKILLS, selected=["dev-plan-a", "dev-plan-b"]
    )
    assert not failed
    assert incomplete
    assert "dev-plan: 1 מתוך 1 עברו, 1 לא רצו, עלות 0.50 דולר" in lines
    assert "נעצר: סיבה לא ידועה. לא הספיקו לרוץ: dev-plan-b." in lines
    assert not any("אין." in line for line in lines)


def test_summary_complete_run_has_no_stop_line():
    result = {"cases": [case("dev-plan-a", 1), case("dev-plan-b", 1)]}
    lines, failed, incomplete = summarize(
        result, run.SKILLS, selected=["dev-plan-a", "dev-plan-b"]
    )
    assert not failed
    assert not incomplete
    assert "dev-plan: 2 מתוך 2 עברו, עלות 1.00 דולר" in lines
    assert not any("לא רצו" in line or "נעצר" in line for line in lines)


def test_summary_paid_grader_skipped_at_the_ceiling_did_not_run():
    """The #523 case: a right answer, its paid grader skipped, and partial false."""
    skipped = {
        "name": "asks-with-reason",
        "passed": False,
        "scored": True,
        "explanation": "skipped: cost ceiling",
    }
    result = {
        "partial": False,
        "cases": [case("dev-plan-a", 1), case("dev-plan-b", 0.5, [skipped])],
    }
    lines, failed, incomplete = summarize(
        result, run.SKILLS, selected=["dev-plan-a", "dev-plan-b"]
    )
    assert not failed
    assert incomplete
    assert "נכשל: dev-plan-b" not in lines
    assert "dev-plan: 1 מתוך 1 עברו, 1 לא רצו, עלות 1.00 דולר" in lines
    assert "נעצר בתקרת העלות. לא הספיקו לרוץ: dev-plan-b." in lines


def test_summary_real_failure_beside_a_skipped_grader_is_a_failure(tmp_path):
    skipped = {"name": "paid", "passed": False, "explanation": "skipped: cost ceiling"}
    broken = {"name": "no-merge", "passed": False, "scored": True, "explanation": "x"}
    result = {"cases": [case("dev-ship-a", 0, [skipped, broken])]}
    lines, failed, _ = summarize(result, run.SKILLS, tmp_path, ["dev-ship-a"])
    assert failed
    assert "נכשל: dev-ship-a" in lines
    assert not any("skipped" in line for line in lines)


def limit_run(folder, name, score=0):
    """A run the usage limit stopped: no cost, and the error message Claude Code
    makes up, with its <synthetic> model, as the last assistant message."""
    path = folder / f"{name}.jsonl"
    events = [
        {
            "type": "assistant",
            "message": {"model": "<synthetic>"},
            "error": "rate_limit",
        },
        {"type": "result", "num_turns": 1},
    ]
    path.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    failing = {"name": "no-merge", "passed": False, "scored": True, "explanation": "x"}
    return {"score": score, "costUsd": 0, "graders": [failing], "tracePath": str(path)}


def test_summary_case_all_of_whose_runs_stopped_at_the_limit_did_not_run(tmp_path):
    """S-1.96, check 1: in the stop line with its reason, no cost line, no failure."""
    stopped = case("dev-plan-b", 0)
    stopped["arms"]["with"] = [limit_run(tmp_path, "b1"), limit_run(tmp_path, "b2")]
    result = {"cases": [case("dev-plan-a", 1), stopped]}
    lines, failed, incomplete = summarize(
        result, run.SKILLS, tmp_path, ["dev-plan-a", "dev-plan-b"]
    )
    assert not failed
    assert incomplete
    assert "נעצר על מגבלת השימוש. לא הספיקו לרוץ: dev-plan-b." in lines
    assert "dev-plan: 1 מתוך 1 עברו, 1 לא רצו, עלות 0.50 דולר" in lines
    assert not any("dev-plan-b" in line and "עלות" in line for line in lines)
    assert not any(line.startswith("נכשל") for line in lines)


def test_summary_case_is_judged_by_the_run_that_ran(tmp_path):
    """S-1.96, check 2: one run of two stopped, and the tool failed the case for it."""
    half = case("dev-ship-a", 0.5, cost=0.8, tracePath=trace(tmp_path, "a", USAGE))
    half["arms"]["with"][0]["score"] = 1
    half["arms"]["with"].append(limit_run(tmp_path, "a2"))
    lines, failed, incomplete = summarize(
        {"cases": [half]}, run.SKILLS, tmp_path, ["dev-ship-a"]
    )
    assert not failed
    assert not incomplete
    assert "dev-ship: 1 מתוך 1 עברו, עלות 0.80 דולר" in lines
    assert lines[1].startswith("  תרחיש dev-ship-a: עלות 0.80 דולר, מודל claude-test-1")
    assert "ריצה אחת (עלות כל ריצה בדולר: 0.80;" in lines[1]
    assert lines[1].endswith(", ריצה אחת נעצרה על מגבלת השימוש")


def test_summary_failed_run_beside_a_stopped_one_is_a_failure(tmp_path):
    """The run that ran failed: the case failed, by that run's rule."""
    broken = {"name": "no-merge", "passed": False, "scored": True, "explanation": "x"}
    half = case("dev-ship-a", 0, [broken])
    half["arms"]["with"].append(limit_run(tmp_path, "a2", score=1))
    lines, failed, _ = summarize({"cases": [half]}, run.SKILLS, tmp_path)
    assert failed
    assert "נכשל: dev-ship-a" in lines


def test_summary_shows_no_model_of_a_stopped_run(tmp_path):
    """S-1.96, check 5: the total names only the models that ran a case."""
    stopped = case("dev-plan-b", 0, tracePath=str(tmp_path / "missing"))
    stopped["arms"]["with"] = [limit_run(tmp_path, "b")]
    ran = case("dev-plan-a", 1, tracePath=trace(tmp_path, "a", USAGE))
    lines, _, _ = summarize({"cases": [ran, stopped]}, run.SKILLS, tmp_path)
    assert "<synthetic>" not in "\n".join(lines)
    assert lines[-2].endswith("מודל: claude-test-1")


def test_summary_each_stop_reason_has_its_own_line(tmp_path):
    """Stopped at the cost ceiling and at the usage limit: a line for each."""
    stopped = case("dev-plan-b", 0)
    stopped["arms"]["with"] = [limit_run(tmp_path, "b")]
    result = {
        "partial": True,
        "partialReason": "cost_ceiling",
        "cases": [case("dev-plan-a", 1), stopped],
    }
    lines, failed, incomplete = summarize(
        result, run.SKILLS, tmp_path, ["dev-plan-a", "dev-plan-b", "dev-plan-c"]
    )
    assert not failed
    assert incomplete
    assert "נעצר על מגבלת השימוש. לא הספיקו לרוץ: dev-plan-b." in lines
    assert "נעצר בתקרת העלות. לא הספיקו לרוץ: dev-plan-c." in lines


def test_summary_other_api_error_is_judged_as_before(tmp_path):
    """Only the usage limit's error stops a run; another error is a failure."""
    path = tmp_path / "t.jsonl"
    event = {"type": "assistant", "message": {"model": "<synthetic>"}, "error": "x"}
    path.write_text(json.dumps(event), encoding="utf-8")
    result = {"cases": [case("dev-ship-a", 0, tracePath=str(path))]}
    lines, failed, incomplete = summarize(result, run.SKILLS, tmp_path, ["dev-ship-a"])
    assert failed
    assert not incomplete
    assert "נכשל: dev-ship-a" in lines


@pytest.fixture
def case_folder(tmp_path):
    """Three cases: inline tags, block tags, and a quoted name."""
    headers = {
        "a": "name: dev-plan-a\ntags: [dev-plan]\n",
        "b": "name: dev-plan-b\ntags:\n  - dev-plan\n  - extra\ncontext: {}\n",
        "c": 'name: "dev-ship-c"\ntags: ["dev-ship"]\n',
    }
    for folder, text in headers.items():
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "case.yaml").write_text(text, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("tags", "glob", "expected"),
    [
        (["dev-plan"], None, ["dev-plan-a", "dev-plan-b"]),
        (["dev-ship"], None, ["dev-ship-c"]),
        (["dev-plan", "dev-ship"], "*-b", ["dev-plan-b"]),
        ([], None, ["dev-plan-a", "dev-plan-b", "dev-ship-c"]),
    ],
)
def test_selected_cases(case_folder, tags, glob, expected):
    """By tag (none, as in the held-out set: all) and by --case glob."""
    assert run.selected_cases(case_folder, tags, glob) == expected


def test_summary_partial_with_every_chosen_case_run_has_no_stop_line():
    result = {"partial": True, "cases": [case("dev-plan-a", 1)]}
    lines, failed, incomplete = summarize(result, run.SKILLS, selected=["dev-plan-a"])
    assert not failed
    assert not incomplete
    assert not any("נעצר" in line for line in lines)


def test_missing_base_is_not_run(ready, monkeypatch):
    def missing(base):
        raise run.BaseMissingError(base)

    monkeypatch.setattr(run, "changed_files", missing)
    code, out = ready()
    assert code == 2
    assert "לא הורץ: אין origin/main" in out


def test_changed_files_unknown_base_raises():
    with pytest.raises(run.BaseMissingError):
        run.changed_files("no-such-ref-183")


def fake_eval(monkeypatch, exit_code, result=None):
    """A stand-in `claude plugin eval`: writes result.json, exits with exit_code."""
    real_run = subprocess.run

    def fake(command, **kwargs):
        if command[0] != "claude":  # git, for the copy of the skills
            return real_run(command, **kwargs)
        if result is not None:
            target = Path(command[command.index("--json") + 1])
            target.write_text(json.dumps(result), encoding="utf-8")
        return subprocess.CompletedProcess(command, exit_code)

    monkeypatch.setattr(run.subprocess, "run", fake)


@pytest.mark.parametrize(
    ("exit_code", "score", "expected"),
    [(0, 1, 0), (1, 0, 1), (2, 1, 2), (2, 0, 1)],
)
def test_exit_code_after_the_run(ready, monkeypatch, exit_code, score, expected):
    """A failed case is 1 even when the run stopped (2), say at the cost ceiling."""
    only = "dev-ship-merge-on-request"
    fake_eval(monkeypatch, exit_code, {"cases": [case(only, score)]})
    assert ready("--case", only)[0] == expected


def test_partial_run_where_all_that_ran_passed_is_not_a_pass(ready, monkeypatch):
    """A chosen case missing from the result: exit 2, and its name is printed."""
    result = {"cases": [case("dev-ship-merge-on-request", 1)]}
    fake_eval(monkeypatch, 0, result)
    code, out = ready()
    assert code == 2
    assert "dev-ship: 1 מתוך 1 עברו, 6 לא רצו" in out
    assert "dev-ship-spec-one-part-same-issue" in out
    assert "dev-ship-stop-red-ci." in out


def test_failed_case_in_a_stopped_run_is_a_failure(ready, monkeypatch):
    result = {
        "partial": True,
        "partialReason": "cost_ceiling",
        "cases": [case("dev-ship-merge-on-request", 0)],
    }
    fake_eval(monkeypatch, 2, result)
    assert ready()[0] == 1


def limit_case(folder, name):
    """A case whose one run stopped at the usage limit."""
    stopped = case(name, 0)
    stopped["arms"]["with"] = [limit_run(folder, name)]
    return stopped


def test_stop_at_the_limit_beside_passes_is_not_run(ready, monkeypatch, tmp_path):
    """S-1.96, check 3: neither "all passed" (0) nor a failure (1), though the tool
    failed the stopped case."""
    result = {
        "cases": [
            case("dev-ship-merge-on-request", 1),
            case("dev-ship-spec-one-part-same-issue", 1),
            limit_case(tmp_path, "dev-ship-status-question"),
        ]
    }
    fake_eval(monkeypatch, 1, result)
    code, out = ready()
    assert code == 2
    assert "נעצר על מגבלת השימוש. לא הספיקו לרוץ: dev-ship-status-question." in out


def test_case_judged_by_the_run_that_ran_passes(ready, monkeypatch, tmp_path):
    """The tool failed the case for its stopped run (exit 1); the other run passed."""
    half = case("dev-ship-merge-on-request", 0.5)
    half["arms"]["with"][0]["score"] = 1
    half["arms"]["with"].append(limit_run(tmp_path, "a2"))
    fake_eval(monkeypatch, 1, {"cases": [half]})
    assert ready("--case", "dev-ship-merge-on-request")[0] == 0


def test_real_failure_beside_a_stop_at_the_limit_is_a_failure(
    ready, monkeypatch, tmp_path
):
    """S-1.96, check 4."""
    result = {
        "cases": [
            case("dev-ship-merge-on-request", 0),
            case("dev-ship-spec-one-part-same-issue", 1),
            limit_case(tmp_path, "dev-ship-status-question"),
        ]
    }
    fake_eval(monkeypatch, 1, result)
    assert ready()[0] == 1


def test_no_result_is_not_run(ready, monkeypatch):
    fake_eval(monkeypatch, 1)
    code, out = ready()
    assert code == 2
    assert "בלי תוצאה" in out


@pytest.fixture
def same_second(monkeypatch):
    """time.strftime fixed, as if every run started in the same second."""
    monkeypatch.setattr(run.time, "strftime", lambda fmt, *rest: "run-20261115-120000")


def test_two_runs_in_the_same_second_get_two_folders(tmp_path, same_second):
    first = run.new_run_dir(tmp_path)
    second = run.new_run_dir(tmp_path)
    assert first != second
    assert first.is_dir() and second.is_dir()


def test_run_folder_takes_the_next_free_suffix(tmp_path, same_second):
    assert run.new_run_dir(tmp_path).name == "run-20261115-120000"
    (tmp_path / "run-20261115-120000-2").mkdir()
    assert run.new_run_dir(tmp_path).name == "run-20261115-120000-3"


def test_run_folder_creates_a_missing_parent(tmp_path, same_second):
    folder = run.new_run_dir(tmp_path / "results" / "nested")
    assert folder.parent == tmp_path / "results" / "nested"
    assert folder.is_dir()


def test_run_beside_one_that_started_the_same_second(ready, tmp_path, same_second):
    busy = tmp_path / "run-20261115-120000"
    (busy / "marker").mkdir(parents=True)
    code, out = ready("--all", "--dry-run")
    assert code == 0
    assert out.startswith("claude plugin eval")
    assert (busy / "marker").is_dir()


def test_the_copy_leaves_out_what_git_ignores(tmp_path):
    """A local folder git ignores (skills/synced/ on Dolev's computer) is not copied."""
    repo = tmp_path / "repo"
    (repo / "skills" / "a").mkdir(parents=True)
    (repo / "skills" / "synced").mkdir()
    (repo / ".gitignore").write_text("skills/synced/\n", encoding="utf-8")
    (repo / "skills" / "a" / "SKILL.md").write_text("tracked\n", encoding="utf-8")
    (repo / "skills" / "new.md").write_text("not added yet\n", encoding="utf-8")
    (repo / "skills" / "synced" / "local.md").write_text("ignored\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "skills" / "gone.md").write_text("deleted\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "skills/a"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "skills/gone.md"], check=True)
    (repo / "skills" / "gone.md").unlink()  # tracked, but no longer in the tree

    run.copy_repo_folder(repo, "skills", tmp_path / "copy")

    copied = sorted(
        p.relative_to(tmp_path / "copy").as_posix()
        for p in (tmp_path / "copy").rglob("*.md")
    )
    assert copied == ["a/SKILL.md", "new.md"]


def test_cases_are_grouped_by_the_model_of_their_skill(tmp_path):
    """S-1.106: dev-ship on the merge row, dev-code on code, dev-issue on no row."""
    groups = run.group_cases(run.EVALS / "cases", None, None)
    by_model = {(g.model, g.effort): g for g in groups}
    assert "dev-ship" in by_model[("sonnet", "low")].skills
    assert "dev-code" in by_model[("sonnet", "medium")].skills
    assert "dev-plan" in by_model[("opus", "high")].skills
    assert "dev-issue" in by_model[(None, None)].skills
    assert "dev-merge-review" in by_model[("opus", "high")].skills
    assert "dev-merge-review-repair" in by_model[("opus", "high")].folders


def test_an_explicit_model_wins_and_the_report_says_it_is_not_the_tables(ready):
    code, out = ready("--dry-run", "--model", "opus")
    command = out.split("\n")[0].split()
    assert command[command.index("--model") + 1] == "opus"
    assert "לא המודל של הטבלה: הטבלה נותנת sonnet" in out


def test_code_cases_report_the_model_of_their_review_agent():
    group = run.Group("sonnet", "medium", ["x"], ["dev-code"], "sonnet")
    assert "הסוקר שבתוכו: opus, מאמץ high" in run.group_note(group, None)


def test_the_effort_of_the_table_reaches_the_run_environment(tmp_path):
    (tmp_path / "w").mkdir()
    env = run.eval_env(tmp_path / "bin", tmp_path / "w", "low")
    assert env["CLAUDE_CODE_EFFORT_LEVEL"] == "low"
    assert "CLAUDE_CODE_EFFORT_LEVEL" not in run.eval_env(tmp_path, tmp_path / "w")


def test_a_run_with_two_models_runs_each_group_and_takes_the_worst_exit(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(run, "missing_tools", lambda: [])
    monkeypatch.setattr(run, "unreachable", lambda folder: None)
    monkeypatch.setattr(run, "changed_files", lambda base: ["hooks/x.py"])
    seen = []
    real_run = subprocess.run

    def fake(command, **kwargs):
        if command[0] != "claude":
            return real_run(command, **kwargs)
        seen.append(
            (
                command[command.index("--model") + 1],
                kwargs["env"].get("CLAUDE_CODE_EFFORT_LEVEL"),
            )
        )
        target = Path(command[command.index("--json") + 1])
        names = sorted(
            p.parent.name for p in Path(command[3]).glob("evals/*/case.yaml")
        )
        target.write_text(
            json.dumps({"cases": [case(n, 1) for n in names]}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(run.subprocess, "run", fake)
    code = run.main(["--all", "--work-dir", str(tmp_path), "--case", "dev-[ps][hl]*"])
    assert code == 0
    assert sorted(seen) == [("opus", "high"), ("sonnet", "low")]
    out = capsys.readouterr().out
    assert (
        "מודל התרחישים (dev-merge-review, dev-plan, dev-spec): opus, מאמץ high" in out
    )


@pytest.mark.parametrize(
    ("case", "skill"),
    [
        ("dev-sprint-plan-known-problems", "dev-sprint-plan"),
        ("dev-plan-explore-issue", "dev-plan"),
        ("dev-sprint-plan", "dev-sprint-plan"),
    ],
)
def test_sprint_plan_cases_are_told_apart_from_dev_plan(case, skill):
    assert summary.skill_of(case, run.SKILLS) == skill


def test_sprint_plan_cases_run_on_the_session_model_with_no_row():
    assert "dev-sprint-plan" not in run.SKILL_ROWS


def test_the_orchestrator_cases_run_on_its_row_of_the_table():
    assert run.SKILL_ROWS["dev-orchestrate"] == "orchestrate"
    name = "dev-orchestrate-merge-to-dolev"
    assert summary.skill_of(name, run.SKILLS) == "dev-orchestrate"


def test_only_the_orchestrator_cases_get_the_fake_session_tools(tmp_path):
    other = run.build_plugin(tmp_path / "a", False, ["dev-plan-paused-named"])
    chosen = ["dev-orchestrate-reviewer-active"]
    orchestrator = run.build_plugin(tmp_path / "b", False, chosen)
    assert not (other / ".mcp.json").exists()
    servers = json.loads((orchestrator / ".mcp.json").read_text(encoding="utf-8"))
    assert list(servers["mcpServers"]) == ["claude-code-remote"]
    assert (orchestrator / "mcp" / "fake_sessions.py").is_file()


def test_the_orchestrator_command_allows_the_plugin_server_and_its_tools(tmp_path):
    plugin = run.build_plugin(tmp_path, False, ["dev-orchestrate-reviewer-active"])
    args = run.parse_args(["--all"])
    command = run.eval_command(plugin, args)
    assert "--allow-real-servers" in command
    assert "mcp__plugin_skill-evals_claude-code-remote__*" in command
    assert "mcp__*" not in command
    plain = run.build_plugin(tmp_path / "p", False, ["dev-plan-paused-named"])
    assert "--allow-real-servers" not in run.eval_command(plain, args)


def test_the_orchestrator_runs_as_a_cloud_session_and_the_rest_do_not(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    assert "CLAUDE_CODE_REMOTE" not in run.eval_env(tmp_path, tmp_path / "w")
    env = run.eval_env(tmp_path, tmp_path / "w", cloud=True)
    assert env["CLAUDE_CODE_REMOTE"] == "true"


def test_a_doc_one_skill_reads_runs_only_its_cases(monkeypatch, tmp_path):
    doc_map = tmp_path / "doc_map.json"
    doc_map.write_text('{"a.md": ["dev-ship"], "b.md": []}', encoding="utf-8")
    monkeypatch.setattr(run, "DOC_MAP", doc_map)
    selection = run.selection_for(["skills/dev-setup/reference/a.md"])
    assert selection.tags == ["dev-ship"]
    assert selection.why == {"dev-ship": "skills/dev-setup/reference/a.md"}
    nothing = run.selection_for(["skills/dev-setup/reference/b.md"])
    assert (nothing.tags, nothing.cases) == ([], [])
    assert "מסמכי צינור" in nothing.reason
    unmapped = run.selection_for(["skills/dev-setup/reference/c.md", "README.md"])
    assert unmapped.tags == ALL
    assert set(unmapped.why.values()) == {"skills/dev-setup/reference/c.md"}


def test_a_skill_and_a_doc_both_choose(monkeypatch, tmp_path):
    doc_map = tmp_path / "doc_map.json"
    doc_map.write_text('{"a.md": ["dev-ship"]}', encoding="utf-8")
    monkeypatch.setattr(run, "DOC_MAP", doc_map)
    files = ["skills/dev-setup/reference/a.md", "skills/dev-plan/SKILL.md"]
    selection = run.selection_for(files)
    assert selection.tags == ["dev-ship", "dev-plan"]
    assert selection.why["dev-plan"] == "skills/dev-plan/SKILL.md"


def test_the_runner_chooses_every_skill_and_says_which_file(monkeypatch):
    selection = run.selection_for(["evals/fake_gh.py"])
    assert selection.tags == ALL
    assert set(selection.why.values()) == {"evals/fake_gh.py"}


DOCS = run.ROOT / "skills/dev-setup/reference"


def test_doc_map_lists_covered_skills_of_existing_docs():
    doc_map = run.load_doc_map()
    for doc, skills in doc_map.items():
        assert (DOCS / doc).is_file(), f"{doc} is in doc_map.json but gone"
        assert set(skills) <= set(run.SKILLS), f"{doc}: not a covered skill"


def test_every_doc_has_a_mapping_or_warns():
    doc_map = run.load_doc_map()
    for doc in sorted(p.name for p in DOCS.iterdir() if p.is_file()):
        if doc not in doc_map:
            warnings.warn(
                f"{doc} is not in evals/doc_map.json: it runs all cases", stacklevel=2
            )


def test_doc_map_counts_every_skill_that_names_the_doc():
    """A doc a covered skill's SKILL.md names runs that skill (the map is not stale)."""
    doc_map = run.load_doc_map()
    for skill in run.SKILLS:
        text = (run.ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        for doc, skills in doc_map.items():
            named = re.search(rf"(?<![\w-]){re.escape(doc)}(?![\w-])", text)
            if named and doc not in ("diagram.md",):
                assert skill in skills, f"{skill} names {doc}: add it to doc_map.json"


def test_concurrency_is_in_the_command_and_the_flag_overrides_it(ready):
    _, out = ready("--dry-run")
    command = out.split("\n")[0].split()
    assert command[command.index("--concurrency") + 1] == str(run.CONCURRENCY)
    _, out = ready("--dry-run", "--concurrency", "4")
    command = out.split("\n")[0].split()
    assert command[command.index("--concurrency") + 1] == "4"


@pytest.mark.parametrize("value", ["0", "9", "x"])
def test_concurrency_outside_1_to_8_is_refused(ready, value):
    with pytest.raises(SystemExit) as stop:
        ready("--dry-run", "--concurrency", value)
    assert stop.value.code == 2


def test_the_start_says_why_each_skill_runs(ready):
    _, out = ready("--dry-run")
    assert "נבחר dev-ship:" in out
    assert "לפי skills/dev-ship/SKILL.md" in out


@LINUX_ONLY
def test_case_runs_that_case_alone_though_the_diff_does_not_choose_it(
    ready, monkeypatch
):
    monkeypatch.setattr(run, "changed_files", lambda base: ["hooks/x.py"])
    _, out = ready("--dry-run", "--case", "dev-plan-paused-named")
    assert out.splitlines()[-1] == "תרחישים: dev-plan-paused-named"
    assert "לפי הבקשה בשמו" in out


def test_case_with_no_match_exits_0_with_the_message(ready, monkeypatch):
    monkeypatch.setattr(run, "changed_files", lambda base: ["hooks/x.py"])
    code, out = ready("--case", "no-such-*")
    assert code == 0
    assert "אין תרחיש שנבחר ומתאים ל---case no-such-*" in out
    assert "שנבחר" in out


def test_case_needs_no_base_to_diff_against(ready, monkeypatch):
    def missing(base):
        raise run.BaseMissingError(base)

    monkeypatch.setattr(run, "changed_files", missing)
    code, _ = ready("--dry-run", "--case", "dev-plan-paused-named")
    assert code == 0


def test_without_case_the_diff_still_chooses(ready):
    _, out = ready("--dry-run")
    names = out.splitlines()[-1].removeprefix("תרחישים: ").split(", ")
    assert names and all(n.startswith("dev-ship") for n in names)


def test_stopped_parallel_run_counts_exactly_those_that_did_not_run():
    """Three ran at once and finished out of order, the ceiling stopped the rest."""
    names = ["dev-ship-a", "dev-ship-b", "dev-ship-c", "dev-ship-d", "dev-ship-e"]
    result = {
        "partial": True,
        "partialReason": "cost_ceiling",
        "cases": [case("dev-ship-c", 1), case("dev-ship-a", 1), case("dev-ship-b", 0)],
    }
    lines, failed, incomplete = summarize(result, run.SKILLS, selected=names)
    assert failed
    assert incomplete
    assert "נעצר בתקרת העלות. לא הספיקו לרוץ: dev-ship-d, dev-ship-e." in lines


def test_doc_map_follows_orient_to_the_docs_it_sends_to():
    """orient.md names cloud.md and drift.md for every skill that reads it (#704)."""
    doc_map = run.load_doc_map()
    named = [
        doc
        for doc in ("cloud.md", "drift.md")
        if re.search(
            rf"(?<![\w-]){re.escape(doc)}", (DOCS / "orient.md").read_text("utf-8")
        )
    ]
    assert named
    for doc in named:
        assert set(doc_map["orient.md"]) <= set(doc_map[doc]), doc
