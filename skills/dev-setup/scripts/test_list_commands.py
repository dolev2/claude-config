"""The text never tells an agent to read a GitHub list in a form that stops (S-5.10).

A list command in a skill, a pipeline doc, the child contract or the rules goes through
gh_list.py, which reads every page in a cloud session and on the computer alike.
The forms caught here are `--paginate` (it follows GitHub's next links, which the cloud
proxy can refuse), the GraphQL list commands (blocked in the cloud), and a plain
`gh api` read of a collection (it stops at the first page, 30 items).
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
INSTEAD = 'python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "<path>"'

GRAPHQL_LIST = re.compile(
    r"gh (?:issue|pr|label) list\b|gh issue view\b[^`\n|]*--comments\b"
    r"|--json\b[^`\n|]*\b(?:closedByPullRequestsReferences|closingIssuesReferences)\b"
)
PAGINATE = re.compile(r"gh api\b[^`\n]*--paginate\b")
GRAPHQL_FIRST = re.compile(r"\b(?:first|last):\s*\d+")
GH_API = re.compile(r"gh api\b([^`\n|;]*)")
WRITE_FLAG = re.compile(r"(?:^|\s)(?:-f|-F|--field|--raw-field|--input)(?:\s|=)")
METHOD = re.compile(r"(?:^|\s)(?:-X|--method)[\s=]*(\w+)")
COLLECTIONS = {
    "issues",
    "pulls",
    "labels",
    "milestones",
    "branches",
    "comments",
    "timeline",
    "sub_issues",
    "blocked_by",
    "blocking",
    "check-runs",
    "check-suites",
    "commits",
    "events",
    "reviews",
    "files",
    "runs",
    "jobs",
    "artifacts",
    "tags",
    "rulesets",
    "releases",
    "collaborators",
}

# Text where an old form is not an instruction to run it, with why.
EXEMPT = {
    # The board's GraphQL is blocked in the cloud over REST too (cloud.md,
    # "מה חסום גם ב-REST"), so it has no form there; dev-setup runs it on the computer.
    "skills/dev-setup/reference/board.md": {"graphql-first"},
    "skills/dev-setup/reference/setup.md": {"graphql-first"},
}


def collection_read(args: str) -> str | None:
    """The path of a `gh api` read whose last segment is a collection, else None."""
    method = METHOD.search(args)
    if method and method[1].upper() != "GET":
        return None
    if not method and WRITE_FLAG.search(args):
        return None
    words = [w.strip("\"'()") for w in args.split()]
    paths = [w for w in words if "/" in w and not w.startswith("-")]
    if not paths:
        return None
    if paths[0].startswith("search/"):
        # A search is a query, answered by relevance, not a list of the repo to read
        # whole; the cloud service gives its own search instructions (S-5.10, out).
        return None
    last = paths[0].split("?")[0].rstrip("/").rsplit("/", 1)[-1]
    return paths[0] if last in COLLECTIONS else None


def cloud_table_command_cell(path: str, line: str) -> str:
    """The line without the first cell of a cloud.md table row: the command it maps."""
    if path.endswith("reference/cloud.md") and line.startswith("|"):
        cells = line.split("|")
        return "|".join(cells[2:])
    return line


def problems(path: str, text: str) -> list[str]:
    """One message per old list form in `text`: the file, the line and what to write."""
    found = []
    exempt = EXEMPT.get(path, set())
    for number, raw in enumerate(text.splitlines(), 1):
        line = cloud_table_command_cell(path, raw)
        where = f"{path}:{number}"
        if PAGINATE.search(line):
            found.append(f"{where}: --paginate; write {INSTEAD}")
        if match := GRAPHQL_LIST.search(line):
            found.append(f"{where}: `{match[0]}` (GraphQL); write {INSTEAD}")
        if "graphql-first" not in exempt and GRAPHQL_FIRST.search(line):
            found.append(f"{where}: a GraphQL list (first:/last:); write {INSTEAD}")
        for args in GH_API.findall(line):
            if "--paginate" in args:
                continue
            if listed := collection_read(args):
                found.append(
                    f"{where}: gh api {listed} reads one page; write {INSTEAD}"
                )
    return found


def text_files() -> list[Path]:
    """The skills, the pipeline docs (the child contract among them) and the rules."""
    return sorted(
        {
            *ROOT.glob("skills/**/*.md"),
            *ROOT.glob("rules/*.md"),
            ROOT / "CLAUDE.md",
            ROOT / ".claude" / "CLAUDE.md",
        }
    )


def test_no_text_reads_a_list_in_an_old_form():
    found = [
        message
        for path in text_files()
        if path.is_file()
        for message in problems(
            path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")
        )
    ]
    assert found == [], "\n".join(found)


@pytest.mark.parametrize(
    "line",
    [
        'gh api "repos/<repo>/labels?per_page=100" --paginate',
        "gh issue list --state open --label status:in-review --json number",
        "gh pr list --head <branch> --state open",
        "gh label list --limit 300",
        "gh issue view <N> --comments",
        "gh api repos/{owner}/{repo}/issues/<N>/dependencies/blocked_by --jq '.[]'",
        'gh api "repos/{owner}/{repo}/milestones?state=open&per_page=100"',
        "`gh api R/commits/<sha>/check-runs`",
        "gh api -X GET repos/o/r/issues/1/comments",
        "subIssues(first:50){ nodes{ number } }",
        "gh issue view <I> --json closedByPullRequestsReferences",
        "gh pr view <N> --json closingIssuesReferences --jq '.[]'",
        "gh api repos/{owner}/{repo}/rulesets --jq '.[].id'",
        "X=$(gh api repos/o/r/labels)",
        "gh api -XGET repos/o/r/labels -f per_page=100",
    ],
)
def test_an_old_form_fails_with_its_line_and_the_form_instead(line):
    found = problems("skills/x/SKILL.md", f"intro\n{line}\n")
    assert found
    assert all(
        m.startswith("skills/x/SKILL.md:2: ") and "gh_list.py" in m for m in found
    )


@pytest.mark.parametrize(
    "line",
    [
        'python "$S/gh_list.py" "repos/{owner}/{repo}/labels" --field name',
        "gh api repos/{owner}/{repo}/issues/<N>",
        "gh api R/pulls/<N> --jq .head.sha",
        'gh api -X POST R/issues/<N>/labels -f "labels[]=<a>"',
        "gh api repos/{owner}/{repo}/milestones -f title=<name>",
        "gh api -X PATCH R/issues/<N> --input body.json",
        "gh api -X DELETE R/issues/<N>/labels/<l>",
        "gh issue view <N> --json body,labels,title",
        "BID=$(gh api repos/{owner}/{repo}/issues/<B> --jq .id)",
        "`--paginate` נחסם בענן, ולכן הסקריפטים לא משתמשים בו.",
        "gh api -X GET search/issues -f q='repo:o/r is:issue \"x\"'",
    ],
)
def test_the_new_form_writes_and_single_reads_pass(line):
    assert problems("skills/x/SKILL.md", line) == []


def test_the_command_cell_of_the_cloud_table_is_not_an_instruction():
    row = "| `gh label list` | `gh api R/labels` |"
    path = "skills/dev-setup/reference/cloud.md"
    found = problems(path, row)
    assert len(found) == 1 and "gh api R/labels" in found[0]
    assert problems(path, "| `gh label list` | gh_list.py `R/labels` |") == []


def test_the_board_docs_may_keep_their_graphql():
    line = "views(first:20){nodes{id}}"
    assert problems("skills/dev-setup/reference/setup.md", line) == []
    assert problems("skills/dev-setup/reference/pipeline.md", line) != []
