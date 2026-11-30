"""The shared close-out action in dev-setup/actions/close-out (S-1.60, #401).

Every repo with the pipeline runs this one copy, and the retired board sync's action
runs it too, so these tests guard all of them.
"""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ACTION = ROOT / "actions" / "close-out"
SHIM = ROOT / "actions" / "project-sync" / "action.yml"
TEMPLATE = ROOT / "templates" / ".github" / "workflows" / "close-out.yml"


def load():
    spec = importlib.util.spec_from_file_location("close_out", ACTION / "close_out.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def issue(labels, state="closed", reason="completed"):
    return {
        "labels": [{"name": name} for name in labels],
        "state": state,
        "state_reason": reason,
    }


class FakeGh:
    """Stands in for the gh CLI: answers the issue read, records the label writes."""

    def __init__(self, item, fail=False):
        self.item = item
        self.fail = fail
        self.writes = []

    def __call__(self, *args, stdin=None):
        if self.fail:
            raise RuntimeError("gh api repos/x failed: HTTP 401")
        if "DELETE" in args:
            self.writes.append(("remove", args[-1].rsplit("/", 1)[1]))
            return "[]"
        if "POST" in args:
            self.writes.append(("add", *json.loads(stdin)["labels"]))
            return "[]"
        return json.dumps(self.item)


@pytest.mark.parametrize(
    ("labels", "state", "reason", "expected"),
    [
        (["status:in-review", "task"], "CLOSED", "COMPLETED", True),
        (["decision"], "closed", "completed", True),
        (["status:done", "task"], "CLOSED", "COMPLETED", False),
        (["status:in-review"], "CLOSED", "NOT_PLANNED", False),
        (["status:in-review"], "CLOSED", None, False),
        (["status:in-review"], "OPEN", None, False),
        (["task"], "CLOSED", "COMPLETED", False),
        ([], "CLOSED", "COMPLETED", False),
    ],
)
def test_needs_done_label(labels, state, reason, expected):
    assert load().needs_done_label(labels, state, reason) is expected


def test_close_out_writes_status_done(monkeypatch):
    module = load()
    fake = FakeGh(issue(["task", "status:in-review", "process"]))
    monkeypatch.setattr(module, "gh", fake)
    assert module.close_out("dolev2/x", "7") == "#7 closed as completed -> status:done"
    # Only the status label is touched, so a label added meanwhile is kept.
    assert fake.writes == [("remove", "status:in-review"), ("add", "status:done")]


def test_close_out_leaves_not_planned_alone(monkeypatch):
    module = load()
    fake = FakeGh(issue(["task", "status:explore"], reason="not_planned"))
    monkeypatch.setattr(module, "gh", fake)
    assert module.close_out("dolev2/x", "7") is None
    assert fake.writes == []


def test_main_without_an_issue_does_nothing(monkeypatch, capsys):
    module = load()
    monkeypatch.setenv("ISSUE_NUMBER", "")
    monkeypatch.setattr(module, "gh", FakeGh({}, fail=True))
    assert module.main() == 0
    assert "nothing to close out" in capsys.readouterr().out


def test_main_exits_0_when_nothing_changes(monkeypatch, capsys):
    module = load()
    monkeypatch.setenv("ISSUE_NUMBER", "7")
    monkeypatch.setenv("GITHUB_REPOSITORY", "dolev2/x")
    monkeypatch.setattr(module, "gh", FakeGh(issue(["status:done"])))
    assert module.main() == 0
    assert "no label to change" in capsys.readouterr().out


def test_main_exits_1_when_github_fails(monkeypatch, capsys):
    module = load()
    monkeypatch.setenv("ISSUE_NUMBER", "7")
    monkeypatch.setenv("GITHUB_REPOSITORY", "dolev2/x")
    monkeypatch.setattr(module, "gh", FakeGh({}, fail=True))
    assert module.main() == 1
    assert "HTTP 401" in capsys.readouterr().err


def test_old_sync_action_runs_close_out_and_no_board():
    """A repo that still has sync-project.yml must not fail (S-1.60, state 1)."""
    text = SHIM.read_text(encoding="utf-8")
    assert "close-out/close_out.py" in text
    assert (SHIM.parent.parent / "close-out" / "close_out.py").exists()
    # Only on a close: an expired PROJECT_TOKEN must not fail every label change.
    assert "if: github.event.action == 'closed'" in text
    for name in ("token", "project-number", "sync-marker", "project-owner", "issue"):
        assert f"  {name}:" in text
    assert sorted(p.name for p in SHIM.parent.iterdir()) == ["action.yml"]


def test_template_runs_on_close_with_the_default_token():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "types: [closed]" in text
    assert "actions/close-out@main" in text
    assert "secrets." not in text
