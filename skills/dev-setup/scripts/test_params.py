"""Tests for params.py: the table of S-1.112, its rules and the copies of its values."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import lookback
import params
import pytest
import sprint_state
import usage

SCRIPT = Path(params.__file__)
ROWS = {
    "children": "3",
    "wip-limit": "3",
    "plan-batch": "3",
    "overlap-wait": "30",
    "evals-ceiling": "10",
    "lookback-window": "30",
    "escalation-share": "25",
    "baseline-tasks": "30",
    "min-after": "5",
}


def table(**changes: str) -> str:
    rows = ROWS | changes
    lines = [f"| `{k}` | קבוצה | פרמטר | `{v}` | יחידה |" for k, v in rows.items()]
    header = "| המפתח | הקבוצה | הפרמטר | הערך | היחידה |\n|---|---|---|---|---|\n"
    return header + "\n".join(lines) + "\n"


def typed(**changes: str) -> dict:
    return params.values(params.parse_table(table(**changes)))


def test_the_values_come_in_their_own_type():
    values = typed()
    assert values["children"] == 3
    assert values["evals-ceiling"] == 10.0
    assert isinstance(values["evals-ceiling"], float)
    assert values["escalation-share"] == 25


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("children", "שלוש"),
        ("children", "0"),
        ("children", "-1"),
        ("children", "2.5"),
        ("escalation-share", "101"),
        ("escalation-share", "0"),
        ("evals-ceiling", "0"),
        ("overlap-wait", "36"),
        ("overlap-wait", "0"),
        ("evals-ceiling", "nan"),
        ("evals-ceiling", "inf"),
    ],
)
def test_an_invalid_value_names_the_key(key, bad):
    with pytest.raises(params.ParamError, match=key):
        typed(**{key: bad})


def test_the_longest_wait_and_the_full_share_are_valid():
    values = typed(**{"overlap-wait": "35", "escalation-share": "100"})
    assert values["overlap-wait"] == 35
    assert values["escalation-share"] == 100


def test_a_missing_key_is_named():
    rows = params.parse_table(table())
    del rows["min-after"]
    with pytest.raises(params.ParamError, match="min-after"):
        params.values(rows)


def test_an_unknown_key_is_an_error():
    with pytest.raises(params.UnknownKeyError):
        params.value("nope")


def test_the_table_of_the_repo_is_valid():
    assert params.check() == []


def copy_tree(tmp_path: Path, text: str) -> Path:
    (tmp_path / "doc.md").write_text(text, encoding="utf-8")
    return tmp_path


COPIES = {"children": [("doc.md", r"עד (\d+) בנים", 0)]}


def test_a_copy_with_the_same_number_passes(tmp_path):
    root = copy_tree(tmp_path, "עד 3 בנים\n")
    assert params.check_copies({"children": 3}, root, COPIES) == []


def test_a_copy_with_another_number_says_where_and_what_to_write(tmp_path):
    root = copy_tree(tmp_path, "שורה\nעד 3 בנים\n")
    [problem] = params.check_copies({"children": 4}, root, COPIES)
    assert problem == "doc.md:2: children: כתוב 3, צריך 4"


def test_a_copy_whose_anchor_is_gone_fails(tmp_path):
    root = copy_tree(tmp_path, "עד שלושה בנים\n")
    [problem] = params.check_copies({"children": 3}, root, COPIES)
    assert "ההעתק לא נמצא" in problem


def test_a_copy_with_an_offset_reads_the_value_plus_it(tmp_path):
    root = copy_tree(tmp_path, "עד המיזוג ה-29\n")
    copies = {"baseline-tasks": [("doc.md", r"המיזוג ה-(\d+)", -1)]}
    assert params.check_copies({"baseline-tasks": 30}, root, copies) == []
    assert params.check_copies({"baseline-tasks": 31}, root, copies) != []


def test_every_constant_of_the_scripts_is_the_value_of_the_table(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parents[3] / "evals"))
    spec = importlib.util.spec_from_file_location(
        "evals_run", SCRIPT.parents[3] / "evals" / "run.py"
    )
    evals_run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evals_run)
    values = params.table()
    assert sprint_state.WIP_LIMIT == values["wip-limit"]
    assert sprint_state.CHILD_LIMIT == values["children"]
    assert sprint_state.OVERLAP_WAIT == values["overlap-wait"]
    assert lookback.WINDOW == values["lookback-window"]
    assert lookback.ESCALATION_SHARE == values["escalation-share"] / 100
    assert usage.BASELINE_TASKS == values["baseline-tasks"]
    assert usage.MIN_AFTER == values["min-after"]
    assert evals_run.DEFAULT_CEILING_USD == values["evals-ceiling"]


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_the_command_value_prints_one_value():
    done = run("value", "children")
    assert (done.returncode, done.stdout.strip()) == (0, str(params.value("children")))


def test_the_command_show_prints_the_table_as_json():
    done = run("show")
    assert json.loads(done.stdout)["overlap-wait"] == params.value("overlap-wait")


def test_the_command_check_passes_on_the_repo():
    assert run("check").returncode == 0


def test_an_unknown_key_exits_2():
    assert run("value", "nope").returncode == 2


def test_require_exits_with_the_message_on_a_broken_table(monkeypatch, capsys):
    monkeypatch.setattr(params, "table", lambda: typed(children="0"))
    monkeypatch.setattr(
        params,
        "value",
        lambda key: (_ for _ in ()).throw(params.ParamError(f"{key}: x")),
    )
    with pytest.raises(SystemExit) as stop:
        params.require("children")
    assert stop.value.code == 2
    assert "children" in capsys.readouterr().err


def test_check_exits_1_on_a_copy_that_differs(tmp_path, monkeypatch):
    monkeypatch.setattr(params, "REPO", tmp_path)
    monkeypatch.setattr(
        params, "check_copies", lambda rows, *a: ["x: children: כתוב 2"]
    )
    assert params.main(["check"]) == 1
