"""gh_list.py: the list command of the skills' text, its output and its arguments."""

import json
import subprocess
import sys
from pathlib import Path

import gh_list
import pytest
from gh_list import field_value, render

ITEMS = [
    {"number": 1, "title": "first", "head": {"ref": "claude/a"}},
    {"number": 2, "title": "two\nlines", "head": None, "labels": [{"name": "x"}]},
]


def test_without_fields_prints_one_json_array():
    assert json.loads(render(ITEMS, [])) == ITEMS


def test_empty_list_is_an_empty_array_or_nothing():
    assert render([], []) == "[]"
    assert render([], ["number"]) == ""


def test_fields_are_one_line_per_item_separated_by_tabs():
    assert render(ITEMS, ["number", "title"]) == "1\tfirst\n2\ttwo\\nlines"


def test_a_dotted_field_reads_a_nested_value():
    assert render(ITEMS, ["head.ref"]) == "claude/a\n"


@pytest.mark.parametrize(
    "item, name, expected",
    [
        ({"a": 1}, "b", ""),
        ({"a": None}, "a", ""),
        ({"a": "x"}, "a.b", ""),
        ({"a": [{"n": 1}]}, "a", '[{"n": 1}]'),
        ({"a": {"b": "ש"}}, "a", '{"b": "ש"}'),
        ({"a": True}, "a", "true"),
        ({"a": "x\ty"}, "a", "x y"),
    ],
)
def test_field_value_edge_cases(item, name, expected):
    assert field_value(item, name) == expected


def test_main_passes_path_and_key_and_prints(monkeypatch, capsys):
    seen = []

    def fake_list(path, key=None):
        seen.append((path, key))
        return ITEMS

    monkeypatch.setattr(gh_list, "api_list", fake_list)
    assert (
        gh_list.main(
            [
                "repos/x/y/commits/s/check-runs",
                "--key",
                "check_runs",
                "--field",
                "number",
            ]
        )
        == 0
    )
    assert seen == [("repos/x/y/commits/s/check-runs", "check_runs")]
    assert capsys.readouterr().out == "1\n2\n"


def test_no_pulls_leaves_out_pull_requests(monkeypatch, capsys):
    rows = [{"number": 1}, {"number": 2, "pull_request": {"url": "u"}}]
    monkeypatch.setattr(gh_list, "api_list", lambda path, key=None: rows)
    assert gh_list.main(["repos/x/y/issues", "--no-pulls", "--field", "number"]) == 0
    assert capsys.readouterr().out == "1\n"


def test_run_without_a_path_fails():
    script = Path(__file__).with_name("gh_list.py")
    result = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 2
    assert "path" in result.stderr
