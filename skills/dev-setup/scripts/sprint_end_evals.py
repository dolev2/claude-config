"""Does the full skill-evals run of the end of the sprint come now? (S-2.30, #738)

Run by the sprint orchestrator when nothing is left to dispatch, or by a session Dolev
asked to run the evals of the sprint:

    python "$HOME/.claude/skills/dev-setup/scripts/sprint_end_evals.py" --sprint <name>

It prints one JSON object and exits 0, or 2 when GitHub cannot be read:

    run      true when the full run comes now
    reason   why not, when `run` is false (a line for the sprint's summary)
    open     the open issues of the sprint that hold the run back: [{number, title}]
    touched  the files of the PRs merged for the sprint's closed issues
    tags     the skills the diff selects, and `cases` the case folders (as run.py):
             what the sprint touched. The full run is `--all` regardless

The run comes when no sprint issue is open (a task whose work is the evals themselves
does not count, S-1.101) and a merged PR touched what triggers the evals. The rule of
what triggers them is `selection_for` of evals/run.py, imported, never copied.
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import follow_ups
import sprint_evals
from gh_rest import api, closing_prs, current_repo
from sprint_github import pr_files
from sprint_state import specs_or_warning

NOT_FINISHED = "הספרינט עוד לא נגמר: יש בו issues פתוחים"
NOTHING_TOUCHED = "הספרינט נגמר בלי הרצת תרחישים: אף PR לא נגע במה שמפעיל אותם"
NO_EVALS = "הספרינט נגמר בלי הרצת תרחישים: אין תרחישים בריפו הזה"
RUN_PY = Path(__file__).resolve().parents[3] / "evals" / "run.py"


def selection_for(files: list[str]) -> tuple[list[str], list[str]] | None:
    """(skills, case folders) evals/run.py runs for these files; None: no evals here."""
    if not RUN_PY.is_file():
        return None
    # run.py imports its sibling summary.py: its folder is on the path while loading.
    sys.path.insert(0, str(RUN_PY.parent))
    try:
        spec = importlib.util.spec_from_file_location("evals_run", RUN_PY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(RUN_PY.parent))
    selection = module.selection_for(files)
    return selection.tags, selection.cases


def decide(open_issues: list[dict], eval_issues: set[int], touched: set[str]) -> dict:
    """The answer, from the sprint's open issues and the files its merged PRs changed.

    `open_issues` are the sprint's open issues ({number, title}); those in
    `eval_issues` are tasks whose work is the evals and do not hold the run back.
    """
    files = sorted(touched)
    holding = [i for i in open_issues if i["number"] not in eval_issues]
    answer = {"run": False, "reason": "", "open": holding, "touched": files}
    if holding:
        answer["reason"] = NOT_FINISHED
        return answer
    selection = selection_for(files)
    if selection is None:
        answer["reason"] = NO_EVALS
        return answer
    answer["tags"], answer["cases"] = selection
    if any(selection):
        answer["run"] = True
    else:
        answer["reason"] = NOTHING_TOUCHED
    return answer


def read_sprint(repo: str, sprint: str, base: str) -> dict:
    """Read the sprint from GitHub and answer."""
    issues, comments, pulls = follow_ups.fetch(repo, sprint)
    only_issues = [i for i in issues if "pull_request" not in i]
    open_issues = [i for i in only_issues if i["state"] == "open"]
    specs, _ = specs_or_warning(base)
    evals = sprint_evals.eval_issues(
        open_issues,
        [(follow_ups.issue_number(c), c.get("body") or "") for c in comments],
        sprint_evals.end_of_sprint_issues(specs),
    )
    merged = {p["number"] for p in pulls if p.get("merged_at")}
    touched: set[str] = set()
    for issue in only_issues:
        if issue["state"] != "closed":
            continue
        for pr in closing_prs(issue["number"], pulls):
            if pr["number"] in merged:
                touched |= pr_files(repo, pr["number"])
    rows = [{"number": i["number"], "title": i["title"]} for i in open_issues]
    return decide(rows, evals, touched)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sprint", required=True, help="the milestone's title")
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    repo = args.repo or current_repo()
    try:
        base = api(f"repos/{repo}")["default_branch"]
        result = read_sprint(repo, args.sprint, base)
    except SystemExit as err:
        print(f"sprint_end_evals: {err}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
