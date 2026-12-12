"""How much of the quota each pipeline stage uses, before and after a model change.

The quota is read per stage (S-1.103).

Usage:
    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/usage.py" record <N> [<N> ...] [--repair] [--transcript <file>]
    python "$S/usage.py" models <N> [--repair] [--transcript <file>]
    python "$S/usage.py" baseline --sessions <rows.json> --repo <owner/name> ...
    python "$S/usage.py" report [--repo <owner/name> ...] [--sessions <rows.json>]
        [--since <ISO time>]

`record` reads the transcript of the running session (the newest one under
~/.claude/projects, unless --transcript names it) and the transcripts of its subagents,
splits what it did not record yet by the pipeline skill each message ran under, and
posts it on each issue named, divided evenly between them, as a comment: one visible
line, and the JSON in a hidden `<!-- stage-usage: ... -->` marker. Exit 1 when the
transcript is missing or unreadable; the stage goes on, and the task shows in the
report with the reason.

`models` prints the hand-off line of S-1.104 and writes nothing: for each stage of the
task, the models and efforts that really ran it, from the records already on the issue
and what this session did not record yet.

`baseline` builds the starting point once, from cloud session summaries: the rows the
agent copied from `list_sessions` and from each session's last `result` event
(`{id, title, tags, created_at, model_usage}`), for the last BASELINE_TASKS merged.

`report` prints the table per stage: the average per merged task before (the baseline)
and after (the records on the issues merged since).

The mechanism, and when each command runs: ../reference/usage.md.
"""

import argparse
import json
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import models as models_script
import params
from gh_rest import api, api_list, current_repo, gh_api

MARKER = "stage-usage"
MARKER_RE = re.compile(r"<!-- stage-usage: (\{.*?\}) -->", re.DOTALL)
BASELINE = Path(__file__).resolve().parents[3] / "docs" / "usage-baseline.json"
BASELINE_TASKS = params.require("baseline-tasks")  # reference/params.md (S-1.112)
COPY_TOLERANCE = 0.02  # a copied session whose cost is off by more is rejected
SUM_TOLERANCE = 0.10  # a task whose stages and sessions differ by more is flagged
MIN_AFTER = params.require("min-after")

# USD per million tokens: input, output, cache read (the list prices). A cache write
# costs 1.25 times the input price for 5 minutes and 2 times for an hour; checked
# against the costUSD of a real session (#713) to the cent.
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.20),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
KINDS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")

STAGES = {
    "spec": "אפיון",
    "plan": "תכנון",
    "code": "קידוד",
    "plan_code": "תכנון וקידוד",
    "repair": "סבב תיקון",
    "review_code": "הסוקר שבתוך הקידוד",
    "review_merge": "הסוקר שלפני המיזוג",
    "merge": "מיזוג",
    "orchestrator": "המתזמר",
    "short": "סקילים קצרים ושיחות",
}
SKILL_STAGES = {
    "dev-spec": "spec",
    "dev-plan": "plan",
    "dev-code": "code",
    "dev-ship": "merge",
    "dev-merge-review": "review_merge",
    "dev-orchestrate": "orchestrator",
    "dev-next": "short",
    "dev-issue": "short",
    "status": "short",
}
REVIEW_RE = re.compile(r"review|reviewer|סוקר|סקירת|לסקור", re.IGNORECASE)
COMMAND_RE = re.compile(r"<command-name>/?([\w:-]+)</command-name>")
ORCHESTRATOR = "מתזמר הספרינט"


# ---------- tokens and prices ----------


def model_family(model: str) -> str:
    """The price key of a model id: the id without a date or a context suffix."""
    base = re.sub(r"\[.*\]$", "", model or "")
    base = re.sub(r"-\d{8}$", "", base)
    return base


def cost_of(model: str, tokens: dict) -> float | None:
    """The nominal cost of `tokens` on `model`, or None for a model with no price."""
    price = PRICES.get(model_family(model))
    if not price:
        return None
    unit_in, unit_out, unit_read = price
    return (
        tokens.get("input", 0) * unit_in
        + tokens.get("cache_write_5m", 0) * unit_in * 1.25
        + tokens.get("cache_write_1h", 0) * unit_in * 2
        + tokens.get("cache_read", 0) * unit_read
        + tokens.get("output", 0) * unit_out
    ) / 1_000_000


def tokens_of_message(usage: dict) -> dict:
    """The token kinds of one API response's `usage`, as a transcript stores it."""
    creation = usage.get("cache_creation") or {}
    write_5m = creation.get("ephemeral_5m_input_tokens")
    write_1h = creation.get("ephemeral_1h_input_tokens", 0)
    if write_5m is None:
        write_5m = usage.get("cache_creation_input_tokens", 0) - write_1h
    return {
        "input": usage.get("input_tokens", 0),
        "cache_write_5m": write_5m,
        "cache_write_1h": write_1h,
        "cache_read": usage.get("cache_read_input_tokens", 0),
        "output": usage.get("output_tokens", 0),
    }


def tokens_of_model_usage(entry: dict) -> dict:
    """The token kinds of one model's entry in a `result` event's `modelUsage`."""
    write_1h = entry.get("cacheCreationEphemeral1hInputTokens", 0)
    write_5m = entry.get("cacheCreationEphemeral5mInputTokens")
    if write_5m is None:
        write_5m = entry.get("cacheCreationInputTokens", 0) - write_1h
    return {
        "input": entry.get("inputTokens", 0),
        "cache_write_5m": write_5m,
        "cache_write_1h": write_1h,
        "cache_read": entry.get("cacheReadInputTokens", 0),
        "output": entry.get("outputTokens", 0),
    }


def add_tokens(into: dict, tokens: dict) -> None:
    """Adds `tokens` into `into`, kind by kind."""
    for kind in KINDS:
        into[kind] = into.get(kind, 0) + tokens.get(kind, 0)


def add_usage(stages: dict, stage: str, model: str, effort: str, tokens: dict) -> None:
    """Adds one message's tokens to stage -> "model effort" -> kinds."""
    key = f"{model} {effort}".strip()
    add_tokens(stages.setdefault(stage, {}).setdefault(key, {}), tokens)


def total_tokens(tokens: dict) -> int:
    """Every token of every kind."""
    return sum(tokens.get(kind, 0) for kind in KINDS)


def stage_totals(models: dict) -> dict:
    """{tokens, cost, priced} of one stage's "model effort" -> kinds map."""
    tokens, cost, priced = 0, 0.0, True
    for key, kinds in models.items():
        tokens += total_tokens(kinds)
        one = cost_of(key.split(" ")[0], kinds)
        if one is None:
            priced = False
        else:
            cost += one
    return {"tokens": tokens, "cost": round(cost, 4), "priced": priced}


# ---------- record: the transcript of this session ----------


def read_jsonl(path: Path) -> list[dict]:
    """The JSON lines of a file; a line that is not JSON is skipped."""
    rows = []
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def newest_transcript(root: Path) -> Path | None:
    """The transcript written last under ~/.claude/projects: the running session's."""
    files = [p for p in root.glob("*/*.jsonl") if p.is_file()]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def skill_of(entry: dict) -> str | None:
    """The pipeline skill this entry starts, from a Skill call or a typed /command."""
    content = (entry.get("message") or {}).get("content")
    if entry.get("type") == "assistant" and isinstance(content, list):
        for block in content:
            if block.get("type") == "tool_use" and block.get("name") == "Skill":
                skill = str((block.get("input") or {}).get("skill", ""))
                return skill.split(":")[-1]
    if entry.get("type") == "user":
        text = content if isinstance(content, str) else json.dumps(content)
        match = COMMAND_RE.search(text or "")
        if match:
            return match[1].split(":")[-1]
    return None


def assistant_messages(entries: list[dict]) -> list[dict]:
    """One row per API response: {uuid, at, model, effort, tokens}, the last copy.

    A response with several content blocks is written as several entries with the
    same message id and the same usage, so it counts once.
    """
    by_id: dict[str, dict] = {}
    for entry in entries:
        message = entry.get("message") or {}
        if entry.get("type") != "assistant" or not message.get("usage"):
            continue
        model = message.get("model") or ""
        if model.startswith("<"):
            continue
        by_id[message.get("id") or entry.get("uuid")] = {
            "uuid": entry.get("uuid"),
            "at": entry.get("timestamp", ""),
            "model": model,
            "effort": str(entry.get("effort") or ""),
            "tokens": tokens_of_message(message["usage"]),
        }
    return list(by_id.values())


def segments(entries: list[dict], fallback: str, repair: bool) -> list[tuple[str, str]]:
    """(start time, stage) for each pipeline skill the session ran, in order.

    Messages before the first skill belong to it; with no skill at all, everything is
    `fallback`. dev-code on a repair round is the stage `repair`.
    """
    found = []
    for entry in entries:
        skill = skill_of(entry)
        if skill in SKILL_STAGES:
            stage = SKILL_STAGES[skill]
            if stage == "code" and repair:
                stage = "repair"
            if not found or found[-1][1] != stage:
                found.append((entry.get("timestamp", ""), stage))
    if not found:
        return [("", fallback)]
    return [("", found[0][1]), *found[1:]]


def stage_at(at: str, spans: list[tuple[str, str]]) -> str:
    """The stage that ran at time `at`."""
    current = spans[0][1]
    for start, stage in spans:
        if start and at >= start:
            current = stage
    return current


def review_stage(stage: str) -> str:
    """The stage of a reviewer that ran inside `stage`."""
    if stage in ("code", "repair"):
        return "review_code"
    if stage == "merge":
        return "review_merge"
    return stage


def agent_description(path: Path, entries: list[dict]) -> str:
    """What a subagent was asked to be: its description, or the start of its brief.

    The description sits in the `.meta.json` next to the transcript; an older one
    without it is read from its first user message.
    """
    meta = path.with_suffix(".meta.json")
    if meta.is_file():
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
            return f"{data.get('description', '')} {data.get('agentType', '')}"
        except json.JSONDecodeError:
            pass
    for entry in entries:
        if entry.get("type") == "user":
            content = (entry.get("message") or {}).get("content")
            text = (
                content
                if isinstance(content, str)
                else json.dumps(content, ensure_ascii=False)
            )
            return text[:200]
    return ""


def subagent_files(transcript: Path) -> list[Path]:
    """The subagent transcripts of a session, next to its own transcript."""
    folder = transcript.with_suffix("") / "subagents"
    return sorted(folder.glob("*.jsonl")) if folder.is_dir() else []


def split_session(
    transcript: Path, previous: list[dict], fallback: str, repair: bool
) -> dict:
    """What the session used since its previous records, by stage.

    Returns {session, last_uuid, agents, stages}; `stages` maps a stage to
    "model effort" -> token kinds. `previous` are this session's earlier records.
    """
    entries = read_jsonl(transcript)
    spans = segments(entries, fallback, repair)
    session = next((e.get("sessionId") for e in entries if e.get("sessionId")), "")
    done_uuid = previous[-1]["last_uuid"] if previous else None
    done_agents = {a for record in previous for a in record.get("agents", [])}
    messages = assistant_messages(entries)
    uuids = [m["uuid"] for m in messages]
    if done_uuid in uuids:
        messages = messages[uuids.index(done_uuid) + 1 :]
    stages: dict = {}
    for message in messages:
        stage = stage_at(message["at"], spans)
        add_usage(stages, stage, message["model"], message["effort"], message["tokens"])
    agents = []
    for path in subagent_files(transcript):
        if path.name in done_agents:
            continue
        rows = read_jsonl(path)
        replies = assistant_messages(rows)
        if not replies:
            continue
        stage = stage_at(replies[0]["at"], spans)
        if REVIEW_RE.search(agent_description(path, rows)):
            stage = review_stage(stage)
        for reply in replies:
            add_usage(stages, stage, reply["model"], reply["effort"], reply["tokens"])
        agents.append(path.name)
    last = messages[-1]["uuid"] if messages else done_uuid
    return {"session": session, "last_uuid": last, "agents": agents, "stages": stages}


def short_number(count: int) -> str:
    """1234567 -> 1.2M; 12345 -> 12K."""
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1_000:
        return f"{count // 1_000}K"
    return str(count)


def comment_body(record: dict) -> str:
    """The comment of one record: a visible line, and the JSON in a hidden marker."""
    parts = []
    for stage, models in record["stages"].items():
        totals = stage_totals(models)
        names = ", ".join(sorted(models))
        cost = f"{totals['cost']:.2f} דולר" if totals["priced"] else "מחיר לא ידוע"
        parts.append(
            f"{STAGES.get(stage, stage)} ({names}), "
            f"{short_number(totals['tokens'])} טוקנים, {cost}"
        )
    line = "צריכה: " + (" · ".join(parts) if parts else "אין הודעות חדשות בסשן")
    data = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    return f"{line}\n\n<!-- {MARKER}: {data} -->"


def records_in(comments: list[dict]) -> list[dict]:
    """The stage-usage records in REST issue comments, oldest first."""
    found = []
    for comment in comments:
        match = MARKER_RE.search(comment.get("body") or "")
        if not match:
            continue
        try:
            found.append(json.loads(match[1]))
        except json.JSONDecodeError:
            continue
    return found


def new_escalations(comments: list[dict]) -> list[dict]:
    """The escalation markers on the issue that no earlier record carries yet.

    A marker is `<!-- escalation: <stage> <reason> -->` (models.py, S-1.105); a record
    keeps {stage, reason}, so the next record of the issue does not count it again.
    """
    seen = {
        (item.get("stage"), item.get("reason"))
        for one in records_in(comments)
        for item in one.get("escalations", [])
    }
    marks = models_script.escalation_marks([c.get("body") or "" for c in comments])
    found = []
    for mark in marks:
        key = (mark["stage"], mark["reason"])
        if key not in seen:
            seen.add(key)
            found.append(mark)
    return found


def escalation_note(comments: list[dict], labels: list[str]) -> str:
    """The hand-off's escalation part: marker stage and reason, or the override."""
    notes = [
        f"הסלמה: {mark['stage']}, {mark['reason'] or 'בלי סיבה'}"
        for mark in models_script.escalation_marks(
            [c.get("body") or "" for c in comments]
        )
    ]
    if models_script.STRONG_LABEL in labels:
        notes.append("עקיפה ידנית")
    return " · ".join(notes)


def post_comment(repo: str, number: int, body: str) -> None:
    """Posts `body` on the issue, through a file (cloud.md: never -f body=...)."""
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, encoding="utf-8"
    ) as f:
        json.dump({"body": body}, f, ensure_ascii=False)
    gh_api(f"repos/{repo}/issues/{number}/comments", "-X", "POST", "--input", f.name)
    Path(f.name).unlink()


def state_file(session: str) -> Path:
    """Where this machine keeps what a session already recorded.

    Local, not on the issue: one session can record on several issues (a plan run of
    three issues, a spec PR of several proposals), and what it recorded on one must
    not be counted again on the next.
    """
    return Path.home() / ".claude" / "usage-state" / f"{session or 'unknown'}.json"


def read_state(path: Path) -> list[dict]:
    """The earlier records of the session, as its state file keeps them."""
    if not path.is_file():
        return []
    try:
        return [json.loads(path.read_text(encoding="utf-8"))]
    except json.JSONDecodeError:
        return []


def share(stages: dict, parts: int) -> dict:
    """`stages` divided evenly between `parts` issues, token by token."""
    return {
        stage: {
            key: {kind: round(count / parts) for kind, count in kinds.items()}
            for key, kinds in models.items()
        }
        for stage, models in stages.items()
    }


def record(args: argparse.Namespace) -> int:
    """`record`: posts what this session used since its last record on the issues."""
    root = Path.home() / ".claude" / "projects"
    transcript = Path(args.transcript) if args.transcript else newest_transcript(root)
    if not transcript or not transcript.is_file():
        print(f"no transcript under {root}: nothing recorded", file=sys.stderr)
        return 1
    entries = read_jsonl(transcript)
    if not entries:
        print(f"unreadable transcript {transcript}: nothing recorded", file=sys.stderr)
        return 1
    if any(SKILL_STAGES.get(skill_of(e) or "") == "orchestrator" for e in entries):
        print("an orchestrator session: measured per period, not on the issue")
        return 0
    session = next((e.get("sessionId") for e in entries if e.get("sessionId")), "")
    state = state_file(session)
    result = split_session(transcript, read_state(state), args.stage, args.repair)
    if not result["stages"]:
        print("nothing new since the last record")
        return 0
    numbers = args.numbers
    base = {
        "session": result["session"],
        "last_uuid": result["last_uuid"],
        "agents": result["agents"],
        "issues": numbers,
        "stages": share(result["stages"], len(numbers)),
        "repair": args.repair,
        "escalations": [],
        "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    repo = args.repo or current_repo()
    for number in numbers:
        issue_comments = issue_comments_of(repo, number)
        found = new_escalations(issue_comments)
        body = comment_body({**base, "escalations": found})
        if args.dry_run:
            print(body)
            continue
        post_comment(repo, number, body)
    if args.dry_run:
        return 0
    done = read_state(state)
    agents = sorted({*base["agents"], *(done[0]["agents"] if done else [])})
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(
        json.dumps({"last_uuid": base["last_uuid"], "agents": agents}), "utf-8"
    )
    print(body.splitlines()[0])
    return 0


def issue_comments_of(repo: str, number: int) -> list[dict]:
    """The issue's comments; an unreadable GitHub means no escalations are copied."""
    try:
        return api_list(f"repos/{repo}/issues/{number}/comments")
    except SystemExit:  # gh_api exits with gh's error
        return []


def model_name(key: str) -> str:
    """ "claude-opus-5-5 high" -> "Opus high"; a model with no family stays as it is."""
    model, _, effort = key.partition(" ")
    match = re.search(r"(opus|sonnet|haiku|fable)", model, re.IGNORECASE)
    name = match[1].capitalize() if match else model
    return f"{name} {effort}".strip()


def models_line(stage_maps: list[dict]) -> str:
    """The hand-off line: each stage, in the order of STAGES, with what ran it."""
    ran: dict[str, set[str]] = {}
    for stages in stage_maps:
        for stage, keys in stages.items():
            ran.setdefault(stage, set()).update(model_name(key) for key in keys)
    order = [stage for stage in STAGES if stage in ran]
    order += sorted(stage for stage in ran if stage not in STAGES)
    parts = [
        f"{STAGES.get(stage, stage)} {', '.join(sorted(ran[stage]))}" for stage in order
    ]
    return "מודלים: " + (" · ".join(parts) if parts else "אין נתונים")


def issue_labels(repo: str, number: int) -> list[str]:
    """The issue's label names; [] when GitHub cannot be read."""
    try:
        issue = api(f"repos/{repo}/issues/{number}")
    except SystemExit:
        return []
    return [label["name"] for label in issue.get("labels") or []]


def models(args: argparse.Namespace) -> int:
    """`models`: prints the models line of the issue; reads only."""
    root = Path.home() / ".claude" / "projects"
    transcript = Path(args.transcript) if args.transcript else newest_transcript(root)
    repo = args.repo or current_repo()
    note, code = "", 0
    try:
        comments = api_list(f"repos/{repo}/issues/{args.number}/comments")
    except SystemExit as failure:  # gh_api exits with gh's error
        print(failure.code, file=sys.stderr)
        comments, note, code = [], " (בלי השלבים שעל ה-issue: GitHub לא נקרא)", 1
    maps = [found.get("stages", {}) for found in records_in(comments)]
    entries = read_jsonl(transcript) if transcript and transcript.is_file() else []
    if entries:
        session = next((e.get("sessionId") for e in entries if e.get("sessionId")), "")
        done = read_state(state_file(session))
        maps.append(split_session(transcript, done, args.stage, args.repair)["stages"])
    labels = issue_labels(repo, args.number)
    extra = escalation_note(comments, labels)
    print(models_line(maps) + (f" · {extra}" if extra else "") + note)
    return code


# ---------- the cloud sessions: baseline and period stages ----------


def session_place(row: dict, repos: list[str]) -> tuple[str | None, int | None, str]:
    """(repo, issue, stage) of a session row, by its tags and its title.

    The stage comes from the title the pipeline gives a session (git-flow.md): a spec
    branch, an issue branch with "(קוד)" or "(תיקון)", or the orchestrator.
    """
    title = row.get("title") or ""
    tags = [t for t in row.get("tags") or [] if isinstance(t, str)]
    repo = next((t[5:] for t in tags if t.startswith("repo:")), None)
    issue = next((int(t[6:]) for t in tags if re.fullmatch(r"issue:\d+", t)), None)
    named = re.match(r"([\w.-]+): (?:claude/issue-|.*#)(\d+)\b", title)
    if named and issue is None:
        repo = repo or next(
            (r for r in repos if r.split("/")[1].lower() == named[1].lower()), None
        )
        issue = int(named[2]) if repo else None
    if ORCHESTRATOR in title:
        return repo, None, "orchestrator"
    if issue is None:
        return repo, None, "short"
    if "claude/spec-" in title:
        return repo, issue, "spec"
    if "(תיקון)" in title:
        return repo, issue, "repair"
    if "(קוד)" in title:
        return repo, issue, "code"
    return repo, issue, "plan_code"


def session_usage(row: dict) -> tuple[dict | None, str | None]:
    """The session's "model" -> kinds, or None and why it cannot be used.

    The copied costUSD is checked against the prices: an agent copied the numbers by
    hand, and a cost that does not match means a number was copied wrong.
    """
    usage = row.get("model_usage")
    if not usage:
        return None, row.get("missing") or "אין סיכום צריכה לסשן"
    models: dict = {}
    for model, entry in usage.items():
        if model.startswith("<"):
            continue
        tokens = tokens_of_model_usage(entry)
        copied = entry.get("costUSD")
        computed = cost_of(model, tokens)
        if copied is not None and computed is not None:
            gap = abs(computed - copied) / max(copied, 0.01)
            if gap > COPY_TOLERANCE:
                return None, f"העלות שהועתקה לא תואמת למחירון ({model})"
        models[model] = tokens
    return models, None


def build_baseline(rows: list[dict], merged: list[dict], repos: list[str]) -> dict:
    """The baseline: the last tasks merged, their stages, and the period stages.

    `merged` is [{repo, issue, closed_at}], newest first. A task none of whose
    sessions has a summary, or one of whose sessions was rejected, goes to `missing`
    with the reason: half a task would pull the average down.
    """
    chosen = merged[:BASELINE_TASKS]
    keys = {(m["repo"].lower(), m["issue"]) for m in chosen}
    tasks = {(m["repo"].lower(), m["issue"]): {**m, "stages": {}} for m in chosen}
    rejected, period_rows, reasons = [], [], {}
    for row in rows:
        repo, issue, stage = session_place(row, repos)
        key = ((repo or "").lower(), issue)
        if issue is not None and key not in keys:
            continue
        models, why = session_usage(row)
        if why:
            rejected.append({"session": row.get("id"), "reason": why})
            if issue is not None:
                reasons.setdefault(key, why)
            continue
        if issue is None:
            period_rows.append((row.get("created_at", ""), stage, models))
            continue
        for model, tokens in models.items():
            add_usage(tasks[key]["stages"], stage, model, "", tokens)
    done, missing = [], []
    for key, task in tasks.items():
        if task["stages"] and key not in reasons:
            done.append(task)
            continue
        why = reasons.get(key, "אין סשן בענן (עבודה במחשב, או סשן שנמחק)")
        if task["stages"]:
            why = f"חלק מהסשנים בלי נתונים: {why}"
        missing.append({"repo": task["repo"], "issue": task["issue"], "reason": why})
    start = min(
        (r.get("created_at", "") for r in rows if r.get("created_at")), default=""
    )
    period: dict = {}
    for created, stage, models in period_rows:
        if created >= start:
            for model, tokens in models.items():
                add_usage(period, stage, model, "", tokens)
    return {
        "created": datetime.now(UTC).strftime("%Y-%m-%d"),
        "repos": repos,
        "period": {
            "from": start,
            "to": max((m["closed_at"] for m in chosen), default=""),
        },
        "merged_count": sum(1 for m in chosen if m["closed_at"] >= start),
        "tasks": done,
        "missing": missing,
        "rejected": rejected,
        "period_stages": period,
    }


def merged_tasks(repos: list[str]) -> list[dict]:
    """[{repo, issue, closed_at}] of the issues in status:done, newest first."""
    found = []
    for repo in repos:
        page = api_list(
            f"repos/{repo}/issues?state=closed&labels=status:done"
            "&sort=updated&direction=desc"
        )
        for issue in page:
            if issue.get("closed_at") and "pull_request" not in issue:
                found.append(
                    {
                        "repo": repo,
                        "issue": issue["number"],
                        "closed_at": issue["closed_at"],
                    }
                )
    return sorted(found, key=lambda m: m["closed_at"], reverse=True)


def baseline(args: argparse.Namespace) -> int:
    """`baseline`: writes the starting point from the copied session rows."""
    rows = json.loads(Path(args.sessions).read_text(encoding="utf-8"))
    result = build_baseline(rows, merged_tasks(args.repo), args.repo)
    out = Path(args.out)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(
        f"{len(result['tasks'])} tasks measured, "
        f"{len(result['missing'])} without data, "
        f"{len(result['rejected'])} sessions rejected: {out}"
    )
    return 0


# ---------- report ----------


def stage_row(models: dict, count: int) -> dict:
    """{tokens, cost, models, priced} of one stage, divided by `count` tasks."""
    totals = stage_totals(models)
    count = max(count, 1)
    return {
        "tokens": totals["tokens"] / count,
        "cost": totals["cost"] / count,
        "models": sorted(models),
        "priced": totals["priced"],
    }


def merge_rows(rows: list[dict | None]) -> dict:
    """One row that adds up `rows`."""
    found = [row for row in rows if row]
    return {
        "tokens": sum(row["tokens"] for row in found),
        "cost": sum(row["cost"] for row in found),
        "models": sorted({m for row in found for m in row["models"]}),
        "priced": all(row["priced"] for row in found),
    }


def average(tasks: list[dict], period: dict, merged_count: int) -> dict:
    """stage -> {tokens, cost, models, priced}: the average per merged task.

    Task stages are averaged over the tasks with data; the period stages (orchestrator,
    sessions with no task) over every task merged in the period, and added to what
    the tasks themselves recorded under the same stage.
    """
    sums: dict = {}
    for task in tasks:
        for stage, models in task["stages"].items():
            for key, kinds in models.items():
                add_tokens(sums.setdefault(stage, {}).setdefault(key, {}), kinds)
    result = {stage: stage_row(models, len(tasks)) for stage, models in sums.items()}
    for stage, models in period.items():
        result[stage] = merge_rows([result.get(stage), stage_row(models, merged_count)])
    if "plan" in result or "code" in result:
        result["plan_code"] = merge_rows(
            [result.get("plan_code"), result.get("plan"), result.get("code")]
        )
    return result


def after_tasks(
    repos: list[str], since: str, until: str | None = None
) -> tuple[list[dict], list[dict], int]:
    """The tasks merged after `since` (to `until`): with records, without, how many."""
    measured, missing, count = [], [], 0
    for task in merged_tasks(repos):
        if task["closed_at"] <= since or (until and task["closed_at"] > until):
            continue
        count += 1
        comments = api_list(f"repos/{task['repo']}/issues/{task['issue']}/comments")
        records = records_in(comments)
        if not records:
            missing.append({**task, "reason": "אין רשומת צריכה על ה-issue"})
            continue
        stages: dict = {}
        for one in records:
            for stage, models in one.get("stages", {}).items():
                for key, kinds in models.items():
                    add_tokens(stages.setdefault(stage, {}).setdefault(key, {}), kinds)
        measured.append({**task, "stages": stages, "records": records})
    return measured, missing, count


def cost_cell(row: dict | None) -> str:
    """The dollar amount of a row, a star when a model in it has no price, or a dash."""
    if not row:
        return "—"
    return f"{row['cost']:.2f}" + ("" if row["priced"] else "\\*")


def sum_check(tasks: list[dict], rows: list[dict], repos: list[str]) -> list[str]:
    """A line per task whose stages and cloud sessions differ by more than 10%.

    A task with a record shared between several issues is not checked: its share
    is not the whole session.
    """
    lines = []
    for task in tasks:
        if any(len(r.get("issues", [])) > 1 for r in task.get("records", [])):
            continue
        key = (task["repo"].lower(), task["issue"])
        sessions = []
        for row in rows:
            repo, issue, _ = session_place(row, repos)
            if ((repo or "").lower(), issue) == key and row.get("model_usage"):
                sessions.append(row)
        if not sessions:
            continue
        cloud = sum(
            stage_totals(
                {m: tokens_of_model_usage(e) for m, e in r["model_usage"].items()}
            )["cost"]
            for r in sessions
        )
        own = sum(stage_totals(models)["cost"] for models in task["stages"].values())
        if cloud and abs(own - cloud) / cloud > SUM_TOLERANCE:
            lines.append(
                f"- {task['repo']}#{task['issue']}: השלבים {own:.2f} דולר, "
                f"הסשנים {cloud:.2f} דולר"
            )
    return lines


def report_text(before: dict, after: dict, after_count: int, extra: list[str]) -> str:
    """The report: the table per stage, then the lines under it."""
    lines = [
        "| שלב | לפני: דולר | לפני: טוקנים | אחרי: דולר | אחרי: טוקנים "
        "| המודלים אחרי |",
        "|---|---|---|---|---|---|",
    ]
    for stage, label in STAGES.items():
        old, new = before.get(stage), after.get(stage)
        if not old and not new:
            continue
        lines.append(
            f"| {label} | {cost_cell(old)} | "
            f"{short_number(int(old['tokens'])) if old else '—'} | "
            f"{cost_cell(new)} | "
            f"{short_number(int(new['tokens'])) if new else '—'} | "
            f"{', '.join(new['models']) if new else '—'} |"
        )
    lines.append("")
    if any(not row["priced"] for row in [*before.values(), *after.values()]):
        lines.append("\\* כולל מודל בלי מחיר בסקריפט: העלות שלו לא נספרה.")
    lines.append(
        'הממוצע הוא למשימה שמוזגה. "תכנון וקידוד" כולל גם את התכנון והקידוד '
        "שנמדדו לחוד, כדי שתהיה השוואה לסשנים הישנים."
    )
    if after_count < MIN_AFTER:
        lines.append(
            f"אחרי השינוי מוזגו {after_count} משימות עם מדידה: לא מספיק כדי להסיק."
        )
    return "\n".join(lines + extra)


def escalation_lines(tasks: list[dict]) -> list[str]:
    """The escalations by reason, and the repair rounds with their models."""
    reasons: dict = {}
    rounds = []
    for task in tasks:
        number = 0
        for one in task.get("records", []):
            for item in one.get("escalations", []):
                reason = item.get("reason", "?")
                reasons[reason] = reasons.get(reason, 0) + 1
            if one.get("repair"):
                number += 1
                models = sorted(one.get("stages", {}).get("repair", {}))
                rounds.append(
                    f"{task['repo']}#{task['issue']} סבב {number} ({', '.join(models)})"
                )
    lines = [
        "",
        "**הסלמות:** "
        + (", ".join(f"{r}: {n}" for r, n in sorted(reasons.items())) or "אין"),
    ]
    lines.append(
        f"**סבבי תיקון:** {len(rounds)}" + (f": {'; '.join(rounds)}" if rounds else "")
    )
    return lines


def build_report(args: argparse.Namespace) -> tuple[str, dict, list[dict]]:
    """The report text, the average per stage after, and the measured tasks after.

    Raises FileNotFoundError when the baseline file is missing.
    """
    path = Path(args.baseline)
    if not path.is_file():
        raise FileNotFoundError(path)
    base = json.loads(path.read_text(encoding="utf-8"))
    repos = args.repo or base.get("repos") or [current_repo()]
    wanted = {repo.lower() for repo in repos}
    old_tasks = [t for t in base["tasks"] if t["repo"].lower() in wanted]
    before = average(old_tasks, base["period_stages"], base["merged_count"])
    since = args.since or base["period"]["to"]
    tasks, missing, count = after_tasks(repos, since, getattr(args, "until", None))
    rows = (
        json.loads(Path(args.sessions).read_text(encoding="utf-8"))
        if args.sessions
        else []
    )
    period: dict = {}
    for row in rows:
        _, issue, stage = session_place(row, repos)
        if issue is None and (row.get("created_at") or "") >= since:
            models, _ = session_usage(row)
            for model, tokens in (models or {}).items():
                add_usage(period, stage, model, "", tokens)
    after = average(tasks, period, count)
    extra = escalation_lines(tasks)
    if not rows:
        extra.append(
            "**המתזמר והסקילים הקצרים אחרי:** לא נמדדו, כי לא ניתן קובץ סשנים."
        )
    if args.repo:
        extra.append(
            "**המתזמר והסשנים בלי משימה** נמדדים לכל הריפואים יחד, גם עם `--repo`."
        )
    old_missing = [m for m in base.get("missing", []) if m["repo"].lower() in wanted]
    gone = missing + old_missing
    if gone:
        extra.append("")
        extra.append("**משימות בלי נתונים** (לא נספרות בממוצע):")
        extra += [f"- {m['repo']}#{m['issue']}: {m['reason']}" for m in gone]
    flagged = sum_check(tasks, rows, repos)
    if flagged:
        extra.append("")
        extra.append("**פער של יותר מ-10% בין השלבים לסשנים:**")
        extra += flagged
    return report_text(before, after, len(tasks), extra), after, tasks


def report(args: argparse.Namespace) -> int:
    """`report`: prints the table, from the baseline file and the records since."""
    if not Path(args.baseline).is_file():
        print(f"no baseline at {args.baseline}", file=sys.stderr)
        return 1
    print(build_report(args)[0])
    return 0


def issue_number(text: str) -> int:
    """The issue number from `42` or `#42`."""
    number = int(text.lstrip("#"))
    if number <= 0:
        raise ValueError(text)
    return number


def main(argv: list[str]) -> int:
    """Runs one of the four commands; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    rec = commands.add_parser("record", help="record this session on an issue")
    rec.add_argument("numbers", type=issue_number, nargs="+", metavar="N")
    rec.add_argument("--repo")
    rec.add_argument("--repair", action="store_true", help="dev-code on a repair round")
    rec.add_argument(
        "--stage", default="short", choices=sorted(STAGES), help="stage with no skill"
    )
    rec.add_argument("--transcript")
    rec.add_argument("--dry-run", action="store_true")
    mod = commands.add_parser("models", help="print the hand-off models line")
    mod.add_argument("number", type=issue_number, metavar="N")
    mod.add_argument("--repo")
    mod.add_argument("--repair", action="store_true", help="dev-code on a repair round")
    mod.add_argument(
        "--stage", default="short", choices=sorted(STAGES), help="stage with no skill"
    )
    mod.add_argument("--transcript")
    base = commands.add_parser("baseline", help="build the starting point")
    base.add_argument("--sessions", required=True)
    base.add_argument("--repo", action="append", required=True)
    base.add_argument("--out", default=str(BASELINE))
    rep = commands.add_parser("report", help="print the report")
    rep.add_argument("--repo", action="append")
    rep.add_argument("--sessions")
    rep.add_argument("--since", help="ISO time; default: the end of the baseline")
    rep.add_argument("--baseline", default=str(BASELINE))
    args = parser.parse_args(argv)
    commands_of = {
        "record": record,
        "models": models,
        "baseline": baseline,
        "report": report,
    }
    return commands_of[args.command](args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
