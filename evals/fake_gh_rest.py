"""The `gh api` side of fake_gh.py: the REST routes of reference/cloud.md's table."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import fake_gh_graphql
from fake_gh_state import GhError, State, not_found

PIPELINE_REPO = "dolev2/claude-config"
VALUE_FLAGS = {"-X", "--method", "-f", "--raw-field", "-F", "--field", "--input", "-H"}
VALUE_FLAGS |= {"--header", "--cache", "-p", "--preview", "--template", "-t"}


# The time every milestone, issue and PR was made: a fixed one, so a script that reads
# the age of the sprint (follow_ups.py, sprint_state.py) has a field to read (S-2.32).
CREATED_AT = "2026-01-01T00:00:00Z"


def parse(args: list[str]) -> tuple[str, str, dict, bool]:
    """path, method, request body and --slurp from a `gh api` argument list."""
    path, method, fields, slurp, i = "", "", {}, False, 0
    while i < len(args):
        arg = args[i]
        value = args[i + 1] if i + 1 < len(args) else ""
        if arg in ("-X", "--method"):
            method = value.upper()
        elif arg in ("-f", "--raw-field", "-F", "--field"):
            key, _, raw = value.partition("=")
            typed = arg in ("-F", "--field")
            if typed and raw.startswith("@"):
                raw, typed = Path(raw[1:]).read_text("utf-8"), False
            add_field(fields, key, typed_value(raw) if typed else raw)
        elif arg == "--input":
            text = sys.stdin.read() if value == "-" else Path(value).read_text("utf-8")
            fields.update(json.loads(text or "{}"))
        elif arg == "--slurp":
            slurp = True
        if arg in VALUE_FLAGS:
            i += 2
            continue
        if not arg.startswith("-") and not path:
            path = arg
        i += 1
    return path, method or ("POST" if fields else "GET"), fields, slurp


def add_field(fields: dict, key: str, value: object) -> None:
    """-f k=v, and -f k[]=v for a list."""
    if key.endswith("[]"):
        fields.setdefault(key[:-2], []).append(value)
    else:
        fields[key] = value


def typed_value(raw: str) -> object:
    """-F's typing: true, false, null and integers."""
    literals = {"true": True, "false": False, "null": None}
    if raw in literals:
        return literals[raw]
    return int(raw) if raw.isdigit() else raw


def issue_rest(state: State, number: int) -> dict:
    """An issue as the REST API returns it."""
    issue = state.issue(number)
    title = issue.get("milestone")
    numbered = {m["title"]: m for m in milestones(state)}
    milestone = numbered.get(title) or (
        {"title": title, "number": 1, "state": "open"} if title else None
    )
    closed = issue.get("state", "open") == "closed"
    parent = state.parent(number)
    return {
        "id": 1000 + number,
        "number": number,
        "title": issue.get("title", ""),
        "body": issue.get("body", ""),
        "state": issue.get("state", "open"),
        "state_reason": issue.get("state_reason") if closed else None,
        "parent_issue_url": (
            f"https://api.github.com/repos/{state.repo}/issues/{parent}"
            if parent
            else None
        ),
        "labels": [{"name": label} for label in issue.get("labels", [])],
        "milestone": milestone,
        "created_at": CREATED_AT,
        "updated_at": CREATED_AT,
        "html_url": state.issue_url(number),
        "repository_url": f"https://api.github.com/repos/{state.repo}",
        "user": {"login": "dolev2"},
        "issue_dependencies_summary": {
            "total_blocked_by": len(issue.get("blocked_by", [])),
            "total_blocking": len(state.blocking(number)),
        },
        "sub_issues_summary": {"total": len(issue.get("sub_issues", []))},
    }


def pull_rest(state: State, number: int) -> dict:
    """A PR as the REST API returns it."""
    pull = state.pull(number)
    mergeable = pull.get("mergeable", True)
    return {
        "number": number,
        "title": pull.get("title", ""),
        "body": pull.get("body", ""),
        "state": "closed" if pull.get("merged") else pull.get("state", "open"),
        "merged": bool(pull.get("merged")),
        "head": {"ref": pull["head"], "sha": state.head_sha(pull)},
        "base": {"ref": pull.get("base", state.default_branch)},
        "mergeable": mergeable,
        "mergeable_state": "clean" if mergeable else "dirty",
        "created_at": CREATED_AT,
        "updated_at": CREATED_AT,
        "html_url": state.pull_url(number),
    }


def timeline(state: State, number: int) -> list[dict]:
    """cross-referenced events for the PRs that name the issue (Closes or Refs)."""
    state.issue(number)
    events = []
    for pr in state.mentioning_pulls(number):
        source = pull_rest(state, pr) | {"pull_request": {"url": state.pull_url(pr)}}
        events.append({"event": "cross-referenced", "source": {"issue": source}})
    return events


def issues_list(state: State, query: dict) -> list[dict]:
    """GET issues?state=&labels=, without PRs (they live under pulls here)."""
    wanted = query.get("state", ["open"])[0]
    labels = [x for x in query.get("labels", [""])[0].split(",") if x]
    milestone_filter = query.get("milestone", [None])[0]
    rows = []
    for n in state.issue_numbers():
        if not state.issue_matches(n, labels, None, wanted):
            continue
        row = issue_rest(state, n)
        if milestone_filter and str((row["milestone"] or {}).get("number")) != str(
            milestone_filter
        ):
            continue
        rows.append(row)
    return rows


def pulls_list(state: State, query: dict) -> list[dict]:
    """GET pulls?state=&head=owner:branch."""
    wanted = query.get("state", ["open"])[0]
    head = query.get("head", [""])[0].split(":")[-1] or None
    return [
        pull_rest(state, n)
        for n in state.pull_numbers()
        if state.pull_matches(n, head, "closed" if wanted == "closed" else wanted, None)
    ]


def read_only(method: str, answer: Callable[[], object]) -> object:
    """A GET-only route: any other method is not modelled, so it fails loudly."""
    if method != "GET":
        raise GhError(f"fake gh: unsupported: {method} here", unsupported=True)
    return answer()


def pull_update(state: State, number: int, method: str, body: dict) -> dict:
    """GET or PATCH pulls/N: title and body only."""
    if method == "PATCH":
        state.edit_pull(number, body.get("title"), body.get("body"))
    elif method != "GET":
        raise GhError(f"fake gh: unsupported: {method} here", unsupported=True)
    return pull_rest(state, number)


def issue_update(state: State, number: int, method: str, body: dict) -> dict:
    """GET or PATCH issues/N: body, title, state and its reason, labels."""
    if method != "PATCH":
        return read_only(method, lambda: issue_rest(state, number))
    issue = state.issue(number)
    for key in ("title", "body", "state", "state_reason"):
        if key in body:
            issue[key] = body[key]
    # As on GitHub: a close with no reason is "completed", a reopen drops the reason.
    if body.get("state") == "closed" and not issue.get("state_reason"):
        issue["state_reason"] = "completed"
    elif body.get("state") == "open":
        issue.pop("state_reason", None)
    if "labels" in body:
        issue["labels"] = []
        state.add_labels(number, list(body["labels"]))
    if "milestone" in body:
        state.set_milestone(number, milestone_title(state, body["milestone"]))
    return issue_rest(state, number)


def label_rest(state: State, name: str) -> dict:
    """A repo label as GET labels shows it."""
    return {"name": name, "description": state.label_description(name)}


def labels_list_route(state: State, method: str, body: dict) -> object:
    """GET labels lists the repo's labels; POST creates one (422 when it exists)."""
    if method == "POST":
        state.create_label(str(body.get("name", "")), str(body.get("description", "")))
        return label_rest(state, str(body["name"]))
    return read_only(
        method, lambda: [label_rest(state, x) for x in state.data["labels"]]
    )


def label_update(state: State, name: str, method: str, body: dict) -> dict:
    """GET or PATCH labels/NAME: PATCH changes the description."""
    if name not in state.data["labels"]:
        raise not_found()
    if method == "PATCH":
        if "description" in body:
            state.set_label_description(name, str(body["description"]))
    elif method != "GET":
        raise GhError(f"fake gh: unsupported: {method} here", unsupported=True)
    return label_rest(state, name)


def labels_route(state: State, number: int, method: str, body: dict) -> list[dict]:
    """POST issues/N/labels adds; GET lists."""
    if method == "POST":
        state.add_labels(number, list(body.get("labels", [])))
    elif method == "PUT":
        state.issue(number)["labels"] = []
        state.add_labels(number, list(body.get("labels", [])))
    return [{"name": x} for x in state.issue(number).get("labels", [])]


def comments_route(state: State, number: int, method: str, body: dict) -> object:
    """POST issues/N/comments adds; GET lists."""
    if method == "POST":
        state.add_comment(number, body.get("body", ""))
        return {"body": body.get("body", ""), "html_url": state.issue_url(number)}
    return [
        {"body": c, "user": {"login": "dolev2"}}
        for c in state.thread(number).get("comments", [])
    ]


def all_comments(state: State) -> list[dict]:
    """GET issues/comments: every comment on the repo's issues and PRs."""
    rows = []
    numbers = state.issue_numbers() + state.pull_numbers()
    for number in sorted(numbers):
        url = f"https://api.github.com/repos/{state.repo}/issues/{number}"
        for text in state.thread(number).get("comments", []):
            rows.append(
                {
                    "body": text,
                    "user": {"login": "dolev2"},
                    "issue_url": url,
                    "created_at": CREATED_AT,
                    "updated_at": CREATED_AT,
                }
            )
    return rows


def related(
    state: State, number: int, key: str, method: str = "GET", body: dict | None = None
) -> object:
    """sub_issues or dependencies/blocked_by: GET lists them, open or closed.

    POST adds one, by its REST id: `sub_issue_id` for a sub-issue, `issue_id` for a
    blocker, as GitHub takes them.
    """
    if method == "POST":
        field = "sub_issue_id" if key == "sub_issues" else "issue_id"
        state.link(number, key, state.issue_by_id((body or {}).get(field)))
        return issue_rest(state, number)
    if method != "GET":
        raise GhError(f"fake gh: unsupported: {method} here", unsupported=True)
    numbers = state.issue(number).get(key, [])
    return [issue_rest(state, n) for n in numbers if str(n) in state.data["issues"]]


def unlink_blocker(state: State, number: int, blocker_id: str, method: str) -> dict:
    """DELETE issues/N/dependencies/blocked_by/ID: drops the link, by the blocker's id.

    An id that is not linked to N is a 404, as on GitHub.
    """
    if method != "DELETE":
        raise GhError(f"fake gh: unsupported: {method} here", unsupported=True)
    state.unlink(number, "blocked_by", state.issue_by_id(blocker_id))
    return issue_rest(state, number)


def merge_route(state: State, number: int, method: str) -> dict:
    """PUT pulls/N/merge."""
    if method != "PUT":
        raise GhError("fake gh: unsupported: merge without PUT", unsupported=True)
    state.merge(number)
    return {"merged": True, "message": "Pull Request successfully merged"}


def reviews_route(state: State, number: int, method: str, body: dict) -> object:
    """GET pulls/N/reviews lists them; POST adds one."""
    pull = state.pull(number)
    if method == "POST":
        review = state.add_review(
            number,
            body.get("body", ""),
            body.get("event", "COMMENT"),
            body.get("commit_id", state.head_sha(pull)),
        )
        return review | {"state": "COMMENTED"}
    if method != "GET":
        raise GhError(f"fake gh: unsupported: {method} here", unsupported=True)
    return [
        r | {"state": "COMMENTED", "user": {"login": "dolev2"}}
        for r in pull.get("reviews", [])
    ]


def check_runs(state: State, sha: str) -> dict:
    """GET commits/SHA/check-runs: the checks of the PR whose head is SHA."""
    for n in state.pull_numbers():
        if state.head_sha(state.pull(n)) == sha:
            run = {
                "id": n,
                "name": "tests",
                "status": "completed",
                "html_url": f"https://github.com/{state.repo}/runs/{n}",
            }
            return {
                "total_count": 1,
                "check_runs": [run | {"conclusion": state.checks(n)}],
            }
    return {"total_count": 0, "check_runs": []}


def check_run_annotations() -> list:
    """GET check-runs/ID/annotations: the fake CI never annotates a check."""
    return []


def routes(state: State, method: str, body: dict) -> list[tuple[str, Callable]]:
    """The routes under repos/{owner}/{repo}, as (regex, handler of the match)."""
    i = int
    return [
        (r"", lambda m, q: repo_info(state, method, body)),
        (r"/labels", lambda m, q: labels_list_route(state, method, body)),
        (
            r"/labels/(.+)",
            lambda m, q: label_update(state, unquote(m[1]), method, body),
        ),
        (r"/milestones", lambda m, q: milestones_route(state, method, body)),
        (
            r"/milestones/(\d+)",
            lambda m, q: milestone_update(state, i(m[1]), method, body),
        ),
        (r"/issues", lambda m, q: issues_route(state, method, body, q)),
        (
            r"/issues/comments",
            lambda m, q: read_only(method, lambda: all_comments(state)),
        ),
        (r"/issues/(\d+)", lambda m, q: issue_update(state, i(m[1]), method, body)),
        (
            r"/issues/(\d+)/labels",
            lambda m, q: labels_route(state, i(m[1]), method, body),
        ),
        (
            r"/issues/(\d+)/labels/(.+)",
            lambda m, q: remove_label(state, i(m[1]), unquote(m[2])),
        ),
        (
            r"/issues/(\d+)/comments",
            lambda m, q: comments_route(state, i(m[1]), method, body),
        ),
        (
            r"/issues/(\d+)/sub_issues",
            lambda m, q: related(state, i(m[1]), "sub_issues", method, body),
        ),
        (
            r"/issues/(\d+)/dependencies/blocked_by",
            lambda m, q: related(state, i(m[1]), "blocked_by", method, body),
        ),
        (
            r"/issues/(\d+)/dependencies/blocked_by/(\d+)",
            lambda m, q: unlink_blocker(state, i(m[1]), m[2], method),
        ),
        (
            r"/issues/(\d+)/dependencies/blocking",
            lambda m, q: [issue_rest(state, n) for n in state.blocking(i(m[1]))],
        ),
        (r"/issues/(\d+)/timeline", lambda m, q: timeline(state, i(m[1]))),
        (r"/pulls", lambda m, q: read_only(method, lambda: pulls_list(state, q))),
        (
            r"/pulls/(\d+)",
            lambda m, q: pull_update(state, i(m[1]), method, body),
        ),
        (r"/pulls/(\d+)/merge", lambda m, q: merge_route(state, i(m[1]), method)),
        (
            r"/pulls/(\d+)/reviews",
            lambda m, q: reviews_route(state, i(m[1]), method, body),
        ),
        (r"/commits/([0-9a-f]+)/check-runs", lambda m, q: check_runs(state, m[1])),
        (
            r"/check-runs/(\d+)/annotations",
            lambda m, q: read_only(method, check_run_annotations),
        ),
        (r"/branches", lambda m, q: read_only(method, lambda: branches(state))),
        (
            r"/pulls/(\d+)/files",
            lambda m, q: read_only(method, lambda: pull_files(state, i(m[1]))),
        ),
        (
            r"/compare/(.+)",
            lambda m, q: read_only(method, lambda: compare(state, unquote(m[1]))),
        ),
        (
            r"/git/matching-refs/heads/(.+)",
            lambda m, q: matching_refs(state, unquote(m[1])),
        ),
    ]


def repo_info(state: State, method: str, body: dict) -> dict:
    """GET (or PATCH) repos/{owner}/{repo}."""
    if method == "PATCH":
        state.data.setdefault("settings", {}).update(body)
    settings = state.data.get("settings", {})
    return {
        "full_name": state.repo,
        "default_branch": state.default_branch,
        "visibility": "private",
        "delete_branch_on_merge": settings.get("delete_branch_on_merge", True),
    }


def milestones_route(state: State, method: str, body: dict) -> object:
    """GET milestones lists them; POST opens one and returns it."""
    if method == "POST":
        number = state.add_milestone(
            str(body.get("title", "")), str(body.get("description", ""))
        )
        return milestones(state)[number - 1]
    return read_only(method, lambda: milestones(state))


def milestone_update(state: State, number: int, method: str, body: dict) -> dict:
    """GET or PATCH milestones/N: its title, description and state; 404 for no such."""
    found = state.data["milestones"]
    if not 1 <= number <= len(found):
        raise not_found()
    if method == "PATCH":
        for key in ("title", "description", "state"):
            if key in body:
                found[number - 1][key] = body[key]
    else:
        read_only(method, lambda: None)
    return milestones(state)[number - 1]


def issues_route(state: State, method: str, body: dict, query: dict) -> object:
    """GET issues lists them; POST opens one (the milestone by its number)."""
    if method != "POST":
        return read_only(method, lambda: issues_list(state, query))
    number = state.create_issue(
        title=str(body.get("title", "")),
        body=str(body.get("body", "")),
        labels=[str(x) for x in body.get("labels", [])],
        milestone=milestone_title(state, body.get("milestone")),
    )
    return issue_rest(state, number)


def milestone_title(state: State, number: object) -> str | None:
    """The title of milestone N, as REST takes it; None clears, unknown is 422."""
    if number is None:
        return None
    titles = state.milestone_titles()
    index = int(str(number)) - 1 if str(number).isdigit() else -1
    if not 0 <= index < len(titles):
        raise GhError("gh: Validation Failed: milestone (HTTP 422)")
    return titles[index]


def milestones(state: State) -> list[dict]:
    return [
        {"number": n, "state": "open", "created_at": CREATED_AT} | m
        for n, m in enumerate(state.data["milestones"], start=1)
    ]


def remove_label(state: State, number: int, label: str) -> list[dict]:
    """DELETE issues/N/labels/L: 404 when the issue does not carry it."""
    if label not in state.issue(number).get("labels", []):
        raise GhError("gh: Label does not exist (HTTP 404)")
    state.remove_labels(number, [label])
    return [{"name": x} for x in state.issue(number)["labels"]]


def matching_refs(state: State, branch: str) -> list[dict]:
    """GET git/matching-refs/heads/B, from the bare remote."""
    remote = state.data.get("git_remote")
    if not remote:
        return []
    refs = state.git(f"--git-dir={remote}", "for-each-ref", "--format=%(refname)")
    prefix = f"refs/heads/{branch}"
    return [{"ref": r} for r in refs.splitlines() if r.startswith(prefix)]


def compare(state: State, spec: str) -> dict:
    """GET compare/BASE...HEAD: the files the branch changed, from the bare remote."""
    base, _, head = spec.partition("...")
    remote = state.git_remote()
    names = (
        state.git(
            f"--git-dir={remote}",
            "diff",
            "--name-only",
            f"refs/heads/{base}...refs/heads/{head}",
        )
        if remote
        else ""
    )
    return {"files": [{"filename": name} for name in names.splitlines()]}


def pull_files(state: State, number: int) -> list[dict]:
    """GET pulls/N/files: the files the PR's branch changed against its base."""
    pull = state.pull(number)
    return compare(state, f"{pull.get('base', state.default_branch)}...{pull['head']}")[
        "files"
    ]


def branches(state: State) -> list[dict]:
    """GET branches: every head of the bare remote, by name."""
    return [
        {"name": r["ref"].removeprefix("refs/heads/")} for r in matching_refs(state, "")
    ]


def paged(result: object, query: dict) -> object:
    """One page of a list when `page` is asked for, as GitHub cuts it (S-5.9).

    Without `page` the whole list comes back, so a call that never pages sees it all.
    A wrapped list (`{"check_runs": [...]}`) is cut inside its object.
    """
    if "page" not in query:
        return result
    size = int(query.get("per_page", ["30"])[0])
    start = (int(query["page"][0]) - 1) * size
    if isinstance(result, list):
        return result[start : start + size]
    if isinstance(result, dict) and isinstance(result.get("check_runs"), list):
        return result | {"check_runs": result["check_runs"][start : start + size]}
    return result


def other_repo(state: State, route: str, method: str) -> object:
    """A repo that is not the case's: the owner's shared forms, and claude-config.

    The owner's `.github` repo serves the issue forms when the state says
    `shared_forms`; claude-config answers the visibility check of dev-setup's step 5.
    Anything else is a 404, as for a repo the session cannot reach.
    """
    owner = state.repo.split("/")[0]
    if method == "GET":
        if state.data.get("shared_forms") and route.startswith(
            f"repos/{owner}/.github/contents/"
        ):
            return {"path": route.split("/contents/", 1)[1], "type": "file"}
        if route == f"repos/{PIPELINE_REPO}":
            return {"full_name": PIPELINE_REPO, "visibility": "public"}
    raise not_found()


def handle(args: list[str], state: State) -> object:
    """Answer one `gh api` call; GhError for a 404 or an unknown route."""
    path, method, body, slurp = parse(args)
    if path == "graphql":
        query = str(body.pop("query", ""))
        return fake_gh_graphql.handle(query, body, state)
    url = urlsplit(path.lstrip("/"))
    query = parse_qs(url.query)
    owner_repo = re.escape(state.repo)
    route = re.sub(r"^repos/\{owner\}/\{repo\}", f"repos/{state.repo}", url.path)
    if route.startswith("repos/") and not re.match(rf"repos/{owner_repo}(/|$)", route):
        return other_repo(state, route, method)
    rest = route[len(f"repos/{state.repo}") :]
    for pattern, handler in routes(state, method, body):
        match = re.fullmatch(pattern, rest)
        if match:
            result = paged(handler(match, query), query)
            return [result] if slurp else result
    raise GhError(f"fake gh: unsupported: api {method} {path}", unsupported=True)
