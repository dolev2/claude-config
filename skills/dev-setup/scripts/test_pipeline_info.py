"""pipeline_info.py: where the issue forms are read from, and what counts as missing."""

import importlib.util
import json
from pathlib import Path

import gh_rest
import pytest

SCRIPT = Path(__file__).resolve().parent / "pipeline_info.py"
spec = importlib.util.spec_from_file_location("pipeline_info", SCRIPT)
pipeline_info = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline_info)


def fake_gh(monkeypatch, *, defaults=True, root=None):
    """Answer the gh/git calls main() makes; record the paths asked of contents API."""
    asked = []

    def gh_run(*args):
        if args[:2] == ("git", "rev-parse"):
            return (0, str(root), "") if root else (1, "", "")
        if args[:3] == ("gh", "api", "repos/acme/widgets"):
            return 0, "main", ""
        if args[:2] == ("gh", "api") and "/contents/" in args[2]:
            asked.append(args[2])
            if defaults == "blocked":
                return 1, "", "access is not enabled for this session (HTTP 403)"
            if defaults:
                return 0, ".github/ISSUE_TEMPLATE/task.yml", ""
            return 1, "", "Not Found (HTTP 404)"
        return 1, "", "HTTP 403: blocked"

    def api_list(path):
        if path.endswith("/labels"):
            return [{"name": name} for name in pipeline_info.REQUIRED_LABELS]
        raise SystemExit("gh api failed:\nHTTP 403: blocked")

    monkeypatch.setattr(pipeline_info, "gh_run", gh_run)
    monkeypatch.setattr(pipeline_info, "api_list", api_list)
    monkeypatch.setattr(pipeline_info, "current_repo", lambda: "acme/widgets")
    return asked


def write_forms(root):
    for f in pipeline_info.FORM_FILES:
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_text("name: x\n", encoding="utf-8")


def test_local_forms_win(monkeypatch, tmp_path):
    write_forms(tmp_path)
    asked = fake_gh(monkeypatch)
    assert pipeline_info.issue_forms(tmp_path, "acme/widgets") == "repo"
    assert asked == []


def test_one_local_form_is_not_enough(monkeypatch, tmp_path):
    write_forms(tmp_path)
    (tmp_path / pipeline_info.FORM_FILES[1]).unlink()
    fake_gh(monkeypatch)
    assert pipeline_info.issue_forms(tmp_path, "acme/widgets") == "acme/.github"


def test_defaults_come_from_the_repo_owner(monkeypatch, tmp_path):
    asked = fake_gh(monkeypatch)
    assert pipeline_info.issue_forms(tmp_path, "acme/widgets") == "acme/.github"
    assert asked == ["repos/acme/.github/contents/.github/ISSUE_TEMPLATE/task.yml"]


def test_no_forms_anywhere(monkeypatch, tmp_path):
    fake_gh(monkeypatch, defaults=False)
    assert pipeline_info.issue_forms(tmp_path, "acme/widgets") is None


def run_main(monkeypatch, capsys, argv=("--json",)):
    pipeline_info.main(list(argv))
    return json.loads(capsys.readouterr().out)


def test_default_forms_are_not_missing(monkeypatch, capsys, tmp_path):
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert info["issue_forms"] == "acme/.github"
    assert not any("ISSUE_TEMPLATE" in f for f in info["missing_files"])


def test_missing_forms_are_reported(monkeypatch, capsys, tmp_path):
    fake_gh(monkeypatch, defaults=False, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert info["issue_forms"] is None
    assert info["missing_files"][0] == ".github/ISSUE_TEMPLATE (repo or acme/.github)"


def test_missing_forms_are_reported_for_a_remote_repo(monkeypatch, capsys):
    fake_gh(monkeypatch, defaults=False)
    info = run_main(monkeypatch, capsys, ("--json", "--repo", "acme/widgets"))
    assert info["missing_files"] == [".github/ISSUE_TEMPLATE (repo or acme/.github)"]


def test_unreadable_labels_are_all_missing_without_stopping(monkeypatch, capsys):
    fake_gh(monkeypatch)

    def blocked(path):
        raise SystemExit("gh api failed:\nHTTP 403: blocked")

    monkeypatch.setattr(pipeline_info, "api_list", blocked)
    info = run_main(monkeypatch, capsys, ("--json", "--repo", "acme/widgets"))
    assert info["missing_labels"] == list(pipeline_info.REQUIRED_LABELS)
    assert info["current_sprint"] is None


def write_readme(root, text):
    (root / "README.md").write_text(text, encoding="utf-8")


def test_no_readme_is_no_file_guide(tmp_path):
    assert not pipeline_info.has_file_guide(tmp_path)


def test_readme_without_the_heading_is_no_file_guide(tmp_path):
    write_readme(
        tmp_path, "# widgets\n\nSee the file guide below, and the מדריך קבצים too.\n"
    )
    assert not pipeline_info.has_file_guide(tmp_path)


def test_file_guide_heading_in_hebrew_or_english_at_any_level(tmp_path):
    for heading in (
        "## מדריך קבצים",
        "# File guide",
        "### file Guide: root",
        "#### מדריך קבצים לריפו",
    ):
        write_readme(tmp_path, f"# widgets\n\n{heading}\n| a | b |\n")
        assert pipeline_info.has_file_guide(tmp_path), heading


def test_missing_file_guide_is_reported(monkeypatch, capsys, tmp_path):
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert "README.md (file guide)" in info["missing_files"]


def test_present_file_guide_is_not_reported(monkeypatch, capsys, tmp_path):
    write_readme(tmp_path, "# widgets\n\n## מדריך קבצים\n")
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert not any("file guide" in f for f in info["missing_files"])


def write_netlify(root, text):
    (root / "netlify.toml").write_text(text, encoding="utf-8")


def test_no_netlify_config_has_no_gap(tmp_path):
    assert pipeline_info.netlify_gaps(tmp_path) == []


def test_netlify_config_with_ignore_has_no_gap(tmp_path):
    write_netlify(tmp_path, '[build]\n  publish = "site"\n  ignore = "git diff"\n')
    assert pipeline_info.netlify_gaps(tmp_path) == []


def test_netlify_config_without_ignore_is_reported(monkeypatch, capsys, tmp_path):
    write_netlify(tmp_path, '[build]\n  publish = "."\n  command = ""\n')
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert info["netlify"] == ["no build.ignore in netlify.toml"]


def test_netlify_config_that_does_not_parse_is_reported(tmp_path):
    write_netlify(tmp_path, "[build\n")
    assert pipeline_info.netlify_gaps(tmp_path) == [
        "netlify.toml does not parse as TOML"
    ]


def test_netlify_template_has_the_ignore_rule():
    template = SCRIPT.parent.parent / "templates" / "netlify.toml"
    settings = pipeline_info.tomllib.loads(template.read_text(encoding="utf-8"))
    assert "git diff --quiet" in settings["build"]["ignore"]


def test_repo_and_branch_come_from_the_remote_and_rest(monkeypatch, capsys, tmp_path):
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert info["repo"] == "acme/widgets"
    assert info["default_branch"] == "main"
    assert info["ready"] is True


def test_no_board_field_and_close_out_is_a_pipeline_file(monkeypatch, capsys, tmp_path):
    """The board is gone (S-1.60): no project number, and close-out.yml is required."""
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert "project_number" not in info
    assert ".github/workflows/close-out.yml" in info["missing_files"]
    assert not any("sync-project" in f for f in info["missing_files"])


def test_the_sprint_goal_guard_is_a_pipeline_file(monkeypatch, capsys, tmp_path):
    """A repo without the guard lists it in missing_files and stays ready (S-6.6)."""
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert ".github/workflows/sprint-goal-guard.yml" in info["missing_files"]
    assert info["ready"] is True


def test_unreadable_repo_exits_with_gh_error(monkeypatch):
    monkeypatch.setattr(pipeline_info, "gh_run", lambda *args: (1, "", "HTTP 401"))
    with pytest.raises(SystemExit, match="repos/acme/widgets failed:\nHTTP 401"):
        pipeline_info.main(["--repo", "acme/widgets"])


def test_forms_out_of_reach_are_unknown_not_missing(monkeypatch, capsys, tmp_path):
    """A cloud session reaches only its own repos: the owner's .github answers 403."""
    fake_gh(monkeypatch, defaults="blocked", root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert info["issue_forms"] == pipeline_info.FORMS_UNKNOWN
    assert not any("ISSUE_TEMPLATE" in f for f in info["missing_files"])


def test_current_sprint_skips_a_milestone_with_only_an_open_pr(monkeypatch):
    # milestone.open_issues counts PRs, so M1 used to be reported here while
    # rank_issues.py said M2 (#164). The issues are read page by page.
    def issue(number, pr=False):
        found = {
            "state": "open",
            "milestone": {"number": number, "title": f"M{number}"},
        }
        found["milestone"]["state"] = "open"
        return {**found, "pull_request": {}} if pr else found

    asked = []

    def api_list(path):
        asked.append(path)
        return [issue(1, pr=True), issue(2)]

    monkeypatch.setattr(pipeline_info, "api_list", api_list)
    assert pipeline_info.current_sprint("acme/widgets") == "M2"
    assert asked == ["repos/acme/widgets/issues?state=open"]


def test_the_sprint_is_read_from_every_page(monkeypatch):
    # The issues of M2 fill the first page; M1, the sprint, has one, on the second.
    def issue(number):
        milestone = {"number": number, "title": f"M{number}", "state": "open"}
        return {"state": "open", "milestone": milestone}

    rows = [issue(2)] * 100 + [issue(1)]

    def run(*args):
        page = int(args[-1].rsplit("page=", 1)[1])
        return 0, json.dumps(rows[(page - 1) * 100 : page * 100]), ""

    monkeypatch.setattr(gh_rest, "run", run)
    assert pipeline_info.current_sprint("acme/widgets") == "M1"


def test_unreadable_issues_mean_no_sprint(monkeypatch):
    def blocked(path):
        raise SystemExit("gh api failed:\nHTTP 403")

    monkeypatch.setattr(pipeline_info, "api_list", blocked)
    assert pipeline_info.current_sprint("acme/widgets") is None


def test_the_old_approval_label_is_not_required(monkeypatch, capsys, tmp_path):
    # S-1.64 (#466): the plan is no gate, so a repo without the label is ready.
    assert "status:waiting-approval" not in pipeline_info.REQUIRED_LABELS
    fake_gh(monkeypatch, root=tmp_path)
    info = run_main(monkeypatch, capsys)
    assert info["missing_labels"] == []
    assert info["ready"] is True
