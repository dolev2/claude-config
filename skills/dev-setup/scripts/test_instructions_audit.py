"""Tests for instructions_audit.py: stale references, groups, report, skip (S-7.7)."""

import json
import subprocess
import sys
from pathlib import Path

import instructions_audit as audit
import pytest

SCRIPT = Path(audit.__file__)
SPEC = "## פרק\n### S-1.1 · חלק\n**מצב:** פתוח (#1)\n\nטקסט\n"


def write(root: Path, path: str, text: str) -> None:
    """Writes a file under root, creating its folders."""
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small tree: a base, one skill naming one doc, a doc nobody names, a spec."""
    write(tmp_path, "CLAUDE.md", "הבסיס\n")
    write(tmp_path, "docs/specs/s.md", SPEC)
    write(
        tmp_path,
        "skills/dev-a/SKILL.md",
        "ראו `pipeline.md` ו-`missing.md` ו-`owners.md`.\n"
        'ראו `pipeline.md`, "סעיף ישן" ו-`pipeline.md`, "סעיף חי".\n'
        "החלק S-1.1 והחלק S-9.9.\n"
        "```\n`inside-fence.md`\n```\n"
        "`<name>.md` ו-`.md` ו-`scripts/x-*.py`\n",
    )
    write(tmp_path, "skills/dev-setup/reference/pipeline.md", "# כותרת\n## סעיף חי\n")
    write(tmp_path, "skills/dev-setup/reference/owners.md", "לא מוזכר\n")
    write(tmp_path, "skills/dev-setup/reference/diagram.md", "`gone.md`\n")
    return tmp_path


def stale_whats(repo: Path) -> list[str]:
    """The `what` of every stale finding."""
    return [f["what"] for f in audit.stale(repo)]


def test_stale_finds_a_missing_file_section_and_part(repo: Path) -> None:
    whats = stale_whats(repo)
    assert any("`missing.md`" in w for w in whats)
    assert any("סעיף ישן" in w for w in whats)
    assert any("S-9.9" in w for w in whats)


def test_stale_ignores_what_exists_or_cannot_be_checked(repo: Path) -> None:
    text = " ".join(stale_whats(repo))
    assert "לקובץ `pipeline.md`" not in text
    assert "סעיף חי" not in text
    assert "S-1.1" not in text
    assert "inside-fence" not in text
    assert "<name>" not in text
    assert "x-*" not in text
    assert "gone.md" not in text  # diagram.md is for people, not audited


def test_stale_gives_the_line_of_the_reference(repo: Path) -> None:
    missing = next(f for f in audit.stale(repo) if "missing.md" in f["what"])
    assert missing["places"] == [{"file": "skills/dev-a/SKILL.md", "line": 1}]


def test_groups_hold_the_skill_its_docs_and_the_base(repo: Path) -> None:
    by_name = {g["name"]: g for g in audit.groups(repo)}
    files = by_name["dev-a"]["files"]
    assert files[0] == "skills/dev-a/SKILL.md"
    assert "skills/dev-setup/reference/pipeline.md" in files
    assert "CLAUDE.md" in files
    assert by_name["dev-a"]["bytes"] > 0


def test_every_audited_file_is_in_some_group(repo: Path) -> None:
    covered = {f for g in audit.groups(repo) for f in g["files"]}
    assert "skills/dev-setup/reference/owners.md" in covered
    assert "skills/dev-setup/reference/diagram.md" not in covered


def test_a_group_over_the_cap_splits_and_keeps_skill_and_base(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(audit, "GROUP_CAP", 1)
    parts = [g for g in audit.groups(repo) if g["name"].startswith("dev-a")]
    assert len(parts) == 2
    assert parts[0]["name"] == "dev-a (1/2)"
    for part in parts:
        assert "skills/dev-a/SKILL.md" in part["files"]
        assert "CLAUDE.md" in part["files"]


def agent_file(tmp_path: Path, name: str, rows: list[dict]) -> str:
    """Writes findings as JSON lines; returns the path."""
    path = tmp_path / name
    path.write_text(audit.to_lines(rows), encoding="utf-8")
    return str(path)


def item(kind: str, file: str, line: int, what: str = "x") -> dict:
    """A one-place finding."""
    return audit.finding(kind, file, line, what)


def test_report_merges_dedupes_and_orders(tmp_path: Path) -> None:
    one = agent_file(
        tmp_path,
        "a.jsonl",
        [item("duplicate", "b.md", 2), item("contradiction", "a.md", 9)],
    )
    two = agent_file(tmp_path, "b.jsonl", [item("duplicate", "b.md", 2, "same place")])
    rows = audit.report([one, two], root=tmp_path, run_stale=False)
    assert [(r["n"], r["kind"]) for r in rows] == [
        (1, "contradiction"),
        (2, "duplicate"),
    ]
    assert "`a.md:9`" in audit.render(rows)


def test_report_drops_what_the_last_audit_skipped_even_when_lines_moved(
    tmp_path: Path,
) -> None:
    now = agent_file(
        tmp_path,
        "now.jsonl",
        [item("duplicate", "b.md", 40, "אותו דבר"), item("stale", "c.md", 1)],
    )
    old = agent_file(tmp_path, "old.jsonl", [item("duplicate", "b.md", 2, "אותו דבר")])
    rows = audit.report([now], skip=old, root=tmp_path, run_stale=False)
    assert [r["places"][0]["file"] for r in rows] == ["c.md"]


def test_a_bad_line_exits_2_with_file_and_line(tmp_path: Path) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text(
        audit.to_lines([item("stale", "a.md", 1)]) + "not json\n", encoding="utf-8"
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "report", str(bad)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 2
    assert "bad.jsonl:2" in result.stderr


def test_skip_keeps_the_unchosen_and_the_older_list(tmp_path: Path) -> None:
    rows = [
        {"n": 1, **item("stale", "a.md", 1, "a")},
        {"n": 2, **item("duplicate", "b.md", 2, "b")},
    ]
    findings = agent_file(tmp_path, "f.jsonl", rows)
    older = agent_file(tmp_path, "old.jsonl", [item("stale", "z.md", 3, "z")])
    kept = audit.skip_list(audit.read_findings(findings), "1", older)
    assert [k["what"] for k in kept] == ["b", "z"]
    assert all("n" not in k for k in kept)
    assert len(audit.skip_list(audit.read_findings(findings), "none", None)) == 2
    assert audit.skip_list(audit.read_findings(findings), "1,2", None) == []


def test_previous_takes_the_newest_audit_issue_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    block = '```jsonl\n{"kind": "stale"}\n```'
    issues = [
        {"number": 5, "body": f"{audit.AUDIT_LINE}\n\n## {audit.NOT_CHOSEN}\n{block}"},
        {
            "number": 3,
            "body": f"{audit.AUDIT_LINE}\n\n## {audit.NOT_CHOSEN}\n```jsonl\nold\n```",
        },
        {"number": 9, "body": "באג אחר", "labels": []},
        {"number": 11, "pull_request": {}, "body": audit.AUDIT_LINE},
    ]
    monkeypatch.setattr(audit.gh_rest, "api_list", lambda path: issues)
    assert audit.previous_skip("o/r") == '{"kind": "stale"}\n'


def test_previous_is_empty_without_an_audit_issue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        audit.gh_rest, "api_list", lambda path: [{"number": 1, "body": "x"}]
    )
    assert audit.previous_skip("o/r") == ""


def test_the_script_runs_end_to_end(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "findings.jsonl"
    run = lambda *a: subprocess.run(  # noqa: E731
        [sys.executable, str(SCRIPT), "--root", str(repo), *a],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    shown = run("report", "--json", str(out))
    assert shown.returncode == 0
    assert "1. **ישן**" in shown.stdout
    numbered = [
        json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()
    ]
    assert numbered[0]["n"] == 1
    skipped = run("skip", str(out), "--chosen", "none")
    assert len(skipped.stdout.splitlines()) == len(numbered)
    assert run("groups").returncode == 0


def cli(*args: str, root: Path | None = None) -> subprocess.CompletedProcess:
    """Runs the script; returns the finished process."""
    base = ["--root", str(root)] if root else []
    return subprocess.run(
        [sys.executable, str(SCRIPT), *base, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_a_bold_lead_in_counts_as_a_section(tmp_path: Path) -> None:
    write(
        tmp_path,
        "skills/dev-setup/reference/owners.md",
        "**מטרות (S-1).** טקסט\n- **אחר:** x\n",
    )
    write(
        tmp_path,
        "skills/dev-a/SKILL.md",
        '`owners.md`, "מטרות" ו-`owners.md`, "אחר" ו-`owners.md`, "אין"\n',
    )
    whats = [f["what"] for f in audit.stale(tmp_path)]
    assert len(whats) == 1 and "אין" in whats[0]


def test_skip_with_an_unknown_number_exits_2(tmp_path: Path) -> None:
    findings = agent_file(tmp_path, "f.jsonl", [{"n": 1, **item("stale", "a.md", 1)}])
    assert cli("skip", findings, "--chosen", "7").returncode == 2
    assert cli("skip", findings, "--chosen", "x").returncode == 2
    assert cli("skip", findings, "--chosen", "none").returncode == 0


def test_a_missing_input_file_exits_2(tmp_path: Path) -> None:
    result = cli("report", str(tmp_path / "nope.jsonl"))
    assert result.returncode == 2
    assert "no such file" in result.stderr


def test_previous_reads_a_block_with_windows_line_endings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = f"{audit.AUDIT_LINE}\r\n## {audit.NOT_CHOSEN}\r\n```jsonl\r\nrow\r\n```"
    monkeypatch.setattr(
        audit.gh_rest, "api_list", lambda path: [{"number": 2, "body": body}]
    )
    assert audit.previous_skip("o/r").strip() == "row"


def test_the_report_of_nothing_is_empty(tmp_path: Path) -> None:
    assert audit.report([], root=tmp_path, run_stale=False) == []
