"""Every WINDOW merges, a look back at the model table (S-1.107).

Usage, after a merge and after `usage.py record` (dev-ship, step 6):
    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/lookback.py" check [--repo owner/name] [--dry-run]

Counts the pull requests merged in the repo since the previous look. Fewer than WINDOW:
prints nothing. The WINDOW-th opens one backlog proposal in Triage with the usage report
(`usage.py`), what was checked and the proposed changes to the table. A look that finds
nothing to change, or that has fewer than WINDOW measured tasks, opens the proposal and
closes it at once, so the look is visible. The table itself changes only through the
spec (S-1.104).

The previous look is the newest proposal titled "מבט לאחור על הטבלה" in the repo, which
carries a hidden `<!-- usage-lookback: {"window_end": ...} -->` marker. The window ends
at the WINDOW-th merge, not at the time of the run, so the next merge counts for
the next look. With no earlier proposal the window starts where the baseline ends.

Exit 1 when GitHub or the baseline cannot be read: the merge goes on, and the look comes
at the next merge. The mechanism: ../reference/usage.md, "מבט לאחור".
"""

import argparse
import json
import re
import sys
from argparse import Namespace
from pathlib import Path
from urllib.parse import quote

import models
import params
import usage
from gh_rest import api_list, current_repo, gh_api
from triage import triage_number

WINDOW = params.require("lookback-window")  # reference/params.md (S-1.112)
# A stage that escalated in this share of the tasks or more:
ESCALATION_SHARE = params.require("escalation-share") / 100
SHARE_TEXT = f"{ESCALATION_SHARE:.0%}"
TITLE = "מבט לאחור על הטבלה"
MARKER_RE = re.compile(r"<!-- usage-lookback: (\{.*?\}) -->", re.DOTALL)
# usage stage -> the row of reference/models.md that runs it
TABLE_KEYS = {
    "spec": "spec",
    "plan": "plan",
    "code": "code",
    "review_code": "code-review",
    "review_merge": "merge-review",
    "merge": "merge",
    "orchestrator": "orchestrate",
}
STRONG = "opus"


def search(query: str) -> list[dict]:
    """The issues and pull requests a search finds, every page."""
    return api_list(f"search/issues?q={quote(query)}", key="items")


def looks(repo: str) -> list[dict]:
    """The look issues of the repo: the search, and the newest issues by REST.

    The search index lags by seconds, so a look opened just now is only found in the
    newest issues, which REST lists at once.
    """
    recent = json.loads(
        gh_api(
            f"repos/{repo}/issues?state=all&sort=created&direction=desc&per_page=100"
        )
    )
    found = {}
    for issue in [*search(f'repo:{repo} is:issue in:title "{TITLE}"'), *recent]:
        if issue["title"].startswith(TITLE) and "pull_request" not in issue:
            found[issue["number"]] = issue
    return list(found.values())


def window_end(issue: dict) -> str | None:
    """The `window_end` of a look's hidden marker; None when missing or broken."""
    found = MARKER_RE.search(issue.get("body") or "")
    try:
        return json.loads(found.group(1))["window_end"] if found else None
    except (ValueError, KeyError):
        return None


def previous_end(repo: str) -> str | None:
    """The `window_end` of the newest look in the repo, or None when there was none."""
    ends = [end for end in map(window_end, looks(repo)) if end]
    return max(ends) if ends else None


def merged_since(repo: str, since: str) -> list[str]:
    """The merge times of the pull requests merged after `since`, oldest first."""
    stamps = []
    for pull in search(f"repo:{repo} is:pr is:merged merged:>{since}"):
        merged_at = (pull.get("pull_request") or {}).get("merged_at")
        if merged_at and merged_at > since:
            stamps.append(merged_at)
    return sorted(stamps)


def escalating_stages(tasks: list[dict]) -> dict[str, int]:
    """stage -> in how many tasks it escalated, from the records' `escalations`."""
    counts: dict[str, int] = {}
    for task in tasks:
        stages = {
            item.get("stage")
            for record in task.get("records", [])
            for item in record.get("escalations", [])
        }
        for stage in stages - {None}:
            counts[stage] = counts.get(stage, 0) + 1
    return counts


def bugs_on(repo: str, since: str, tasks: list[dict]) -> list[int]:
    """Numbers of `bug` issues opened after `since` that name a task of the window."""
    numbers = {task["issue"] for task in tasks}
    found = []
    for issue in search(f"repo:{repo} is:issue label:bug created:>{since}"):
        mentioned = {int(n) for n in re.findall(r"#(\d+)", issue.get("body") or "")}
        if mentioned & numbers:
            found.append(issue["number"])
    return sorted(found)


def stage_label(stage: str) -> str:
    """The Hebrew name of a usage stage."""
    return usage.STAGES.get(stage, stage)


def findings(after: dict, tasks: list[dict], bugs: list[int]) -> dict:
    """{escalating, cheapen, top}: the three things S-1.107 looks for.

    `escalating`: stages that escalated in ESCALATION_SHARE of the tasks or more.
    `cheapen`: stages on the strong model with no escalation, no repair round and no
    bug in the window. A bug cannot be tied to one stage, so one bug blocks them all.
    `top`: the stage that costs the most per task, whatever its model.
    """
    escalated = escalating_stages(tasks)
    escalating = sorted(
        stage for stage, n in escalated.items() if n >= ESCALATION_SHARE * len(tasks)
    )
    repaired = any(r.get("repair") for t in tasks for r in t.get("records", []))
    cheapen = []
    if not repaired and not bugs:
        for stage, key in TABLE_KEYS.items():
            if stage in after and not escalated.get(stage):
                if models.row(key)["model"] == STRONG:
                    cheapen.append(stage)
    costs = {s: r["cost"] for s, r in after.items() if s != "plan_code" and r["cost"]}
    top = max(costs, key=costs.get) if costs else None
    return {"escalating": escalating, "cheapen": sorted(cheapen), "top": top}


def proposal_text(found: dict, after: dict) -> list[str]:
    """The Hebrew lines that say what was found and what is proposed."""
    lines = []
    for stage in found["escalating"]:
        lines.append(
            f"- **{stage_label(stage)} מסלים הרבה** ({SHARE_TEXT} מהמשימות או יותר): "
            "המודל הזול שלו חלש מדי. מוצע להתחיל אותו על המודל החזק."
        )
    for stage in found["cheapen"]:
        key = TABLE_KEYS[stage]
        lines.append(
            f"- **{stage_label(stage)} על המודל החזק ולא נכשל** (השורה `{key}`): "
            "בלי הסלמה, בלי סבב תיקון ובלי באג בחלון. אולי אפשר להוזיל: מוצע לנסות "
            "מודל זול ממנו."
        )
    if found["top"]:
        row = after[found["top"]]
        lines.append(
            f"- **הצורך הגדול ביותר: {stage_label(found['top'])}**, "
            f"{usage.cost_cell(row)} דולר למשימה בממוצע, בלי קשר למודל. "
            "לידיעה, בלי שינוי מוצע."
        )
    return lines


def build_body(
    repo: str, start: str, end: str, merged: int, measured: int, outcome: dict
) -> tuple[str, bool]:
    """The issue body and whether it stays open (there is a change to propose)."""
    state = outcome["state"]
    if state == "insufficient":
        verdict = (
            f"נמדדו {measured} משימות מתוך {WINDOW}: אין מספיק נתונים להסיק. "
            "ההצעה נסגרת, והחלון הבא מתחיל עכשיו."
        )
        checked = "לא נבדק כלום: חסרה מדידה."
    else:
        lines = proposal_text(outcome["found"], outcome["after"])
        proposes = bool(outcome["found"]["escalating"] or outcome["found"]["cheapen"])
        verdict = (
            "מה מוצע לטבלה: ראו את הממצאים."
            if proposes
            else "הטבלה נשארת. ההצעה נסגרת, כדי שיראו שהמבט רץ."
        )
        checked = (
            f"נבדקו {measured} משימות מדודות: שלב שמסלים ב-{SHARE_TEXT} "
            "מהמשימות או יותר, "
            "שלב על המודל החזק בלי הסלמה, סבב תיקון או באג בחלון, והשלב שצורך "
            "הכי הרבה.\n\n" + "\n".join(lines)
        )
        state = "proposal" if proposes else "nothing"
    body = f"""### בשורה אחת

מבט לאחור על טבלת המודלים אחרי {merged} מיזוגים: {verdict}

### מה רוצים

{checked}

**הדוח** (`usage.py report`, {start[:10]} עד {end[:10]}):

{outcome["report"]}

הטבלה משתנה רק דרך אפיון (S-1.104), בריפו `dolev2/claude-config`.

### הקשר / קישורים

אפיון: docs/specs/claude-config.md S-1.107
החלון: {merged} מיזוגים בריפו {repo}, מ-{start} עד {end}.

---
### Plan

_טרם נכתבה תוכנית._

### שאלות פתוחות

_אין שאלות פתוחות._

<!-- usage-lookback: {json.dumps({"window_end": end})} -->

---
_Generated by [Claude Code](https://claude.ai/code)_
"""
    return body, state == "proposal"


def decide(repo: str, args: Namespace) -> tuple[str, str, dict] | None:
    """(start, end, outcome) when a look is due, else None. Raises on a read error."""
    start = previous_end(repo)
    if start is None:
        base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        start = base["period"]["to"]
    stamps = merged_since(repo, start)
    if len(stamps) < WINDOW:
        return None
    end = stamps[WINDOW - 1]
    text, after, tasks = usage.build_report(
        Namespace(
            baseline=args.baseline, repo=[repo], sessions=None, since=start, until=end
        )
    )
    if len(tasks) < WINDOW:
        outcome = {"state": "insufficient", "report": text, "measured": len(tasks)}
        return start, end, outcome
    found = findings(after, tasks, bugs_on(repo, start, tasks))
    return (
        start,
        end,
        {
            "state": "found",
            "report": text,
            "found": found,
            "after": after,
            "measured": len(tasks),
        },
    )


def open_proposal(repo: str, start: str, end: str, outcome: dict) -> tuple[int, bool]:
    """Opens the issue, closes it when nothing is proposed: (number, still open)."""
    body, keep_open = build_body(repo, start, end, WINDOW, outcome["measured"], outcome)
    title = f"{TITLE}: {end[:10]}"
    milestone = triage_number(repo)
    made = json.loads(
        gh_api(
            f"repos/{repo}/issues",
            "-X",
            "POST",
            "-f",
            f"title={title}",
            "-f",
            f"body={body}",
            "-F",
            f"milestone={milestone}",
            "-f",
            "labels[]=task",
            "-f",
            "labels[]=status:backlog",
        )
    )
    number = made["number"]
    twins = [
        i["number"]
        for i in looks(repo)
        if window_end(i) == end and i["number"] < number
    ]
    if twins or not keep_open:
        gh_api(
            f"repos/{repo}/issues/{number}",
            "-X",
            "PATCH",
            "-f",
            "state=closed",
            "-f",
            "state_reason=not_planned",
        )
        keep_open = False
    return number, keep_open


def check(args: Namespace) -> int:
    """`check`: opens the look of S-1.107 when this merge is the WINDOW-th."""
    repo = args.repo or current_repo()
    try:
        due = decide(repo, args)
        if due is None:
            return 0
        start, end, outcome = due
        if args.dry_run:
            body, keep_open = build_body(
                repo, start, end, WINDOW, outcome["measured"], outcome
            )
            print(f"{'open' if keep_open else 'closed'} proposal\n{body}")
            return 0
        number, still_open = open_proposal(repo, start, end, outcome)
    except (OSError, ValueError, KeyError, RuntimeError, SystemExit) as error:
        print(f"lookback: {error}", file=sys.stderr)
        return 1
    print(f"#{number}: מבט לאחור על הטבלה, {'פתוח' if still_open else 'נסגר'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Runs `check`; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("check", help="open the look when WINDOW merges passed")
    one.add_argument("--repo")
    one.add_argument("--dry-run", action="store_true")
    one.add_argument("--baseline", default=str(usage.BASELINE))
    return check(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
