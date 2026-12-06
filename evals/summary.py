"""The lines run.py prints from a `claude plugin eval --json` result.

One line per skill ("dev-ship: 2 מתוך 2 עברו, עלות 1.20 דולר"; with ", 1 לא רצו" when a
chosen case did not run), and under it one line per case that ran, the costliest first:
its cost, model, runs, turns and tokens. Then each failed case with the rule its
failing grader stands for: the first line of the grader file's body. Under the rule of
a failing `tool_used` grader come the tool calls that failed it, read from the run's
trace, so the report says which command it was without a second run (S-1.88). A run
that did not run every chosen case ends with a stop line per reason that names them.
A run that stopped on the account's usage limit did nothing, so it is not judged: a
case all of whose runs stopped so did not run, and one with a run that ran is judged
by those runs alone (S-1.96). The report ends with the total and the costliest case.
A figure the result does not hold is "לא ידוע", not zero.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

MAX_CALLS = 3
BEFORE_MATCH = 60
AFTER_MATCH = 100
FRONT_MATTER_LINE = re.compile(r"^(\w+):\s*(.*?)\s*$")


def skill_of(case: str, skills: tuple[str, ...]) -> str:
    """The skill a case belongs to: its name starts with the skill's name."""
    found = [s for s in skills if case == s or case.startswith(f"{s}-")]
    return max(found, key=len) if found else "other"


def rule_text(case_dir: Path, grader: str) -> str | None:
    """The rule a grader checks: the first non-empty body line of its file."""
    path = case_dir / "graders" / f"{grader}.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    body = text.split("---", 2)[2] if text.startswith("---") else text
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    return lines[0] if lines else None


def tool_grader(case_dir: Path, grader: str) -> tuple[str, str] | None:
    """The tool and the input pattern of a `tool_used` grader; None for any other."""
    path = case_dir / "graders" / f"{grader}.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    fields = {}
    for line in text.split("---", 2)[1].splitlines():
        found = FRONT_MATTER_LINE.match(line)
        if found:
            fields[found.group(1)] = found.group(2)
    pattern = fields.get("input_match", "")
    if len(pattern) > 1 and pattern[0] == pattern[-1] and pattern[0] in "'\"":
        quote = pattern[0]
        pattern = pattern[1:-1]
        pattern = pattern.replace("''", "'") if quote == "'" else pattern
    if fields.get("type") != "tool_used" or not fields.get("tool") or not pattern:
        return None
    return fields["tool"], pattern


def around(text: str, start: int, end: int) -> str:
    """The match on one line, with a little of what is before and after it."""
    first = max(0, start - BEFORE_MATCH)
    last = min(len(text), end + AFTER_MATCH)
    shown = " ".join(text[first:last].split())
    return f"{'…' if first else ''}{shown}{'…' if last < len(text) else ''}"


def failing_calls(run: dict, tool: str, pattern: str) -> list[str]:
    """The calls of tool in a run's trace whose input matches pattern, shortened.

    Empty when the trace cannot be read, or when Python cannot read the pattern: the
    engine matches in JavaScript, and the report then stays as it was.
    """
    try:
        matcher = re.compile(pattern)
    except re.error:
        return []
    calls = []
    for event in trace_events(run):
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            if block.get("name") != tool:
                continue
            for value in (block.get("input") or {}).values():
                found = matcher.search(value) if isinstance(value, str) else None
                if found:
                    calls.append(around(value, found.start(), found.end()))
                    break
    return calls


def runs_of(case: dict) -> list[dict]:
    """The case's runs with the plugin loaded, a run stopped at the usage limit too."""
    return case.get("arms", {}).get("with", []) or []


# The error Claude Code writes on the message it makes up when the limit stops it.
LIMIT_ERROR = "rate_limit"
SYNTHETIC_MODEL = "<synthetic>"
LIMIT_STOP = "נעצר על מגבלת השימוש"


def stopped_at_limit(run: dict) -> bool:
    """Whether the run ended on the usage limit: its trace's last assistant message
    is the error Claude Code writes then. No trace: judged as before."""
    for event in reversed(trace_events(run)):
        if event.get("type") == "assistant":
            return event.get("error") == LIMIT_ERROR
    return False


def any_stopped_at_limit(result: dict) -> bool:
    """Whether a run of the result stopped at the usage limit. The tool then failed
    a case the report may judge passed, so its exit code says nothing."""
    cases = result.get("cases", [])
    return any(stopped_at_limit(run) for case in cases for run in runs_of(case))


def judged_runs(case: dict) -> list[dict]:
    """The case's runs that did not stop at the usage limit: it is judged by them."""
    return [run for run in runs_of(case) if not stopped_at_limit(run)]


def case_passed(case: dict, threshold: float) -> bool:
    """Whether the case passed: the tool's score, or, when a run of it stopped at the
    limit, the mean score of the runs that ran."""
    runs = judged_runs(case)
    if len(runs) == len(runs_of(case)):
        return case.get("aggregates", {}).get("score", 0) >= threshold
    return sum(run.get("score") or 0 for run in runs) / len(runs) >= threshold


def case_cost(case: dict) -> float:
    """What the case's runs cost; a run's costUsd already holds its paid graders."""
    return sum(r.get("costUsd") or 0 for r in judged_runs(case))


CEILING_SKIP = "skipped: cost ceiling"


def ceiling_skipped(grader: dict) -> bool:
    """A paid grader the cost ceiling skipped: it did not run, it did not fail."""
    return str(grader.get("explanation", "")).startswith(CEILING_SKIP)


def failures(case: dict, plugin: Path) -> list[str]:
    """Why a case failed: each failing grader's rule, and each run error, once.

    Under the rule of a `tool_used` grader: up to MAX_CALLS of the calls that failed
    it, over all the runs. The result's `dir` is relative to the plugin folder.
    """
    case_dir = plugin / case.get("dir", "")
    # Each reason keeps its own calls, so a later run's calls land under their rule.
    reasons: dict[str, list[str]] = {}
    for run in judged_runs(case):
        if run.get("error"):
            reasons.setdefault(f"הריצה נגמרה בשגיאה: {run['error']}", [])
        for grader in run.get("graders", []):
            if grader.get("passed") or not grader.get("scored", True):
                continue
            if ceiling_skipped(grader):
                continue
            rule = rule_text(case_dir, grader["name"])
            reason = rule or f"{grader['name']}: {grader.get('explanation', '')}"
            calls = reasons.setdefault(reason, [])
            tool = tool_grader(case_dir, grader["name"])
            if tool:
                calls += failing_calls(run, *tool)
    lines = []
    for reason, calls in reasons.items():
        lines.append(reason)
        shown = list(dict.fromkeys(calls))[:MAX_CALLS]
        lines += [f"  הפקודה: {call}" for call in shown]
    return lines


def trace_events(run: dict) -> list[dict]:
    """The events of a run's trace; none when it is missing. A cut line is skipped."""
    path = Path(run.get("tracePath") or "")
    if not path.is_file():
        return []
    events = []
    # errors="replace": a trace cut mid-character must not stop the report.
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def model_of(case: dict) -> str | None:
    """The model that served the case's first run that ran, read from its trace."""
    for run in judged_runs(case):
        for event in trace_events(run):
            message = event.get("message")
            model = message.get("model") if isinstance(message, dict) else None
            if model and model != SYNTHETIC_MODEL:
                return model
    return None


UNKNOWN = "לא ידוע"
# The keys of one model's entry in "modelUsage", in the order the line prints them.
TOKEN_KINDS = (
    ("cacheReadInputTokens", "מהמטמון"),
    ("cacheCreationInputTokens", "למטמון"),
    ("inputTokens", "קלט חדש"),
    ("outputTokens", "פלט"),
)


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def run_tokens(run: dict) -> dict | None:
    """A run's token counts by kind, over every model that served it.

    Read from "modelUsage" of the trace's last "result" event: it adds up the whole
    run, subagents and earlier results included, as the run's cost does. The event's
    "usage" holds the main session's last result only.
    """
    for event in reversed(trace_events(run)):
        if event.get("type") != "result":
            continue
        models = event.get("modelUsage")
        if not isinstance(models, dict) or not models:
            return None
        entries = list(models.values())
        if not all(
            isinstance(entry, dict) and is_number(entry.get(key))
            for entry in entries
            for key, _ in TOKEN_KINDS
        ):
            return None
        return {key: sum(entry[key] for entry in entries) for key, _ in TOKEN_KINDS}
    return None


def case_tokens(case: dict) -> dict | None:
    """The case's tokens over all its runs; unknown when one run's are."""
    per_run = [run_tokens(run) for run in judged_runs(case)]
    if not per_run or any(tokens is None for tokens in per_run):
        return None
    return {key: sum(tokens[key] for tokens in per_run) for key, _ in TOKEN_KINDS}


def short_count(count: int) -> str:
    """A token count in a short form: 950, 80K, 1.2M."""
    if count >= 999_500:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1000:
        return f"{(count + 500) // 1000}K"
    return str(count)


def run_turns(run: dict) -> int | None:
    """A run's turns: the sum of "num_turns" over every "result" event of its trace.

    Each result counts only its own turns, from 1, and the tool's "turns" is the last
    one's, so a run with several results read short (#712). A trace with no count
    falls back to the tool's figure. Unknown, never a part: a result without a
    count among others, or a last count that is not the tool's, as when the trace
    was cut in its last result.
    """
    results = [e for e in trace_events(run) if e.get("type") == "result"]
    counts = [event.get("num_turns") for event in results]
    tool_turns = run.get("turns") if is_number(run.get("turns")) else None
    if not any(is_number(count) for count in counts):
        return tool_turns
    if not all(is_number(count) for count in counts):
        return None
    if tool_turns is not None and counts[-1] != tool_turns:
        return None
    return int(sum(counts))


def known_cost(case: dict) -> float | None:
    """The case's cost, or None when a run of it has no cost in the result."""
    costs = [run.get("costUsd") for run in judged_runs(case)]
    if not costs or not all(is_number(cost) for cost in costs):
        return None
    return sum(costs)


def case_line(case: dict) -> str:
    """The line of a case that ran: cost, model, runs, turns and tokens.

    Of the runs that ran only, and how many stopped at the usage limit, if any.
    """
    runs = judged_runs(case)
    stops = len(runs_of(case)) - len(runs)
    cost = known_cost(case)
    costs = ", ".join(
        f"{r['costUsd']:.2f}" if is_number(r.get("costUsd")) else UNKNOWN for r in runs
    )
    turns = ", ".join(
        str(count) if (count := run_turns(r)) is not None else UNKNOWN for r in runs
    )
    tokens = case_tokens(case)
    count = "ריצה אחת" if len(runs) == 1 else f"{len(runs)} ריצות"
    split = (
        ", ".join(f"{label} {short_count(tokens[key])}" for key, label in TOKEN_KINDS)
        if tokens
        else UNKNOWN
    )
    return (
        f"  תרחיש {case['name']}: "
        f"עלות {f'{cost:.2f} דולר' if cost is not None else UNKNOWN}, "
        f"מודל {model_of(case) or UNKNOWN}, "
        f"{count} (עלות כל ריצה בדולר: {costs}; תורות: {turns}), "
        f"טוקנים: {split}"
        f"{f', {limit_count(stops)}' if stops else ''}"
    )


def limit_count(stops: int) -> str:
    """How many runs stopped at the usage limit, in words."""
    if stops == 1:
        return "ריצה אחת נעצרה על מגבלת השימוש"
    return f"{stops} ריצות נעצרו על מגבלת השימוש"


def skipped_at_ceiling(case: dict) -> bool:
    """Whether any run of the case had a grader skipped at the cost ceiling."""
    return any(
        ceiling_skipped(grader)
        for run in judged_runs(case)
        for grader in run.get("graders", [])
    )


def stop_reason(result: dict, skipped: bool) -> str:
    """Why the run stopped, in the words of the stop line."""
    reason = result.get("partialReason")
    if reason == "cost_ceiling" or (skipped and not reason):
        return "נעצר בתקרת העלות"
    return f"נעצר: {reason or 'סיבה לא ידועה'}"


def summarize(
    result: dict,
    skills: tuple[str, ...],
    plugin: Path = Path(),
    selected: list[str] | None = None,
) -> tuple[list[str], bool, bool]:
    """Printed lines, whether a case that ran failed, and whether a case did not run.

    plugin: the built plugin. selected: the names of the cases chosen for the run; one
    missing from the result did not run. A case whose paid grader the cost ceiling
    skipped, with no real failure, did not finish running: it is not a failure. Nor is
    a case all of whose runs stopped at the usage limit.
    """
    threshold = result.get("suite", {}).get("threshold", 1)
    cases = list(result.get("cases", []))
    present = {c["name"] for c in cases}
    cases += [{"name": name} for name in selected or [] if name not in present]
    by_skill: dict[str, list[dict]] = {}
    for case in cases:
        by_skill.setdefault(skill_of(case["name"], skills), []).append(case)
    lines, failed_lines, not_run, all_ran = [], [], [], []
    for skill, skill_cases in by_skill.items():
        passed, failed, unfinished = [], [], []
        for case in skill_cases:
            if not judged_runs(case):
                unfinished.append(case)
            elif skipped_at_ceiling(case) and not failures(case, plugin):
                unfinished.append(case)
            elif case_passed(case, threshold):
                passed.append(case)
            else:
                failed.append(case)
        cost = sum(case_cost(c) for c in skill_cases)
        ran = len(passed) + len(failed)
        missing = f", {len(unfinished)} לא רצו" if unfinished else ""
        lines.append(
            f"{skill}: {len(passed)} מתוך {ran} עברו{missing}, עלות {cost:.2f} דולר"
        )
        ran_cases = sorted(passed + failed, key=case_cost, reverse=True)
        lines += [case_line(c) for c in ran_cases]
        all_ran += ran_cases
        not_run += unfinished
        for case in failed:
            failed_lines.append(f"נכשל: {case['name']}")
            failed_lines += [f"  {reason}" for reason in failures(case, plugin)]
    lines += failed_lines
    skipped = any(skipped_at_ceiling(c) for c in cases)
    by_reason: dict[str, list[str]] = {}
    for case in not_run:
        at_limit = runs_of(case) and not judged_runs(case)
        reason = LIMIT_STOP if at_limit else stop_reason(result, skipped)
        by_reason.setdefault(reason, []).append(case["name"])
    for reason, names in by_reason.items():
        lines.append(f"{reason}. לא הספיקו לרוץ: {', '.join(names)}.")
    models = {m for c in cases if (m := model_of(c))}
    total = result.get("costUsd") or 0
    lines.append(
        f"סך הכל: {total:.2f} דולר (שווי נומינלי), "
        f"{result.get('durationSeconds', 0):.0f} שניות, "
        f"מודל: {', '.join(sorted(models)) or 'לא ידוע'}"
    )
    priced = [c for c in all_ran if known_cost(c) is not None]
    costly = max(priced, key=case_cost, default=None)
    if costly:
        lines.append(
            f"התרחיש היקר ביותר: {costly['name']}, {case_cost(costly):.2f} דולר"
        )
    return lines, bool(failed_lines), bool(not_run)
