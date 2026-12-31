"""The values the pipeline works by, from the table in reference/params.md (S-1.112).

Run with any Python 3.11+ (stdlib only):

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/params.py" value children      # one value
    python "$S/params.py" show                # the whole table, as JSON
    python "$S/params.py" check               # the values, and the copies of them

`check` exits 1 with one line per invalid value, per copy that holds another number,
and per copy whose anchor is gone. An unknown key exits 2.
"""

import argparse
import json
import re
import sys
from functools import cache
from pathlib import Path

TABLE_FILE = Path(__file__).resolve().parents[1] / "reference" / "params.md"
REPO = Path(__file__).resolve().parents[3]
COLUMNS = ("key", "group", "param", "value", "unit")
# The longest `overlap-wait` allowed: the wait runs in the background under a 40-minute
# timeout (dev-plan, step 8) and a last check can come 5 minutes (WAIT_INTERVAL of
# sprint_state.py) after the end.
OVERLAP_WAIT_MAX = 35


class ParamError(ValueError):
    """A value that is missing from the table or not valid."""


class UnknownKeyError(KeyError):
    """A key the table does not have."""


# key -> (the type of the value, the lowest, the highest, a hint for the error)
RULES = {
    "children": (int, 1, None, "מספר שלם חיובי"),
    "wip-limit": (int, 1, None, "מספר שלם חיובי"),
    "plan-batch": (int, 1, None, "מספר שלם חיובי"),
    "overlap-wait": (int, 1, OVERLAP_WAIT_MAX, f"שלם בין 1 ל-{OVERLAP_WAIT_MAX} דקות"),
    "evals-ceiling": (float, 0.01, None, "מספר חיובי"),
    "lookback-window": (int, 1, None, "מספר שלם חיובי"),
    "escalation-share": (int, 1, 100, "אחוז שלם בין 1 ל-100"),
    "baseline-tasks": (int, 1, None, "מספר שלם חיובי"),
    "min-after": (int, 1, None, "מספר שלם חיובי"),
}

# Where a number is shown to a person, per key: (file, a regex with one group that
# captures the number, offset). The copy must read value + offset. A copy is written in
# digits, so that this reads it; `check` fails when the anchor is no longer in the file.
SKILLS = "skills/dev-setup/reference"
SPEC = "docs/specs/claude-config.md"
COPIES: dict[str, list[tuple[str, str, int]]] = {
    "children": [
        ("skills/dev-orchestrate/SKILL.md", r"up to (\d+) at a time", 0),
        (f"{SKILLS}/diagram.md", r"עד (\d+) במקביל, לכל ריפו", 0),
        (f"{SKILLS}/orchestrate-local.md", r"ועד (\d+) בנים רצים עליו במקביל", 0),
        (SPEC, r"עד (\d+) בנים פעילים לכל ריפו: בן שמתכנן", 0),
        (SPEC, r"ועד (\d+) בנים רצים עליו במקביל", 0),
        (SPEC, r"ועד (\d+) בנים פעילים לכל ריפו \(S-2\.1\)", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"מריץ לבד, עד (\d+) משימות", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"ספרינט שלם: עד (\d+) משימות", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"לא חסומה, עד (\d+) במקביל", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"עד (\d+) סשנים במקביל", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"by itself, up to (\d+) tasks", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"Whole sprint: up to (\d+) tasks", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"not blocked, up to (\d+) at once", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"Up to (\d+) sessions in parallel", 0),
    ],
    "wip-limit": [
        (f"{SKILLS}/diagram.md", r"(\d+) או יותר ממתינים", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"במגבלה של (\d+) PR", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"שכבר (\d+) PR-ים מחכים", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"<dd>(\d+) PR-ים מחכים", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"the limit of (\d+) PRs", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"or (\d+) PRs already wait", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"<dd>(\d+) PRs wait", 0),
    ],
    "plan-batch": [
        (f"{SKILLS}/diagram.md", r"עד (\d+) פריטים בכל ריצה", 0),
        (f"{SKILLS}/issue-lifecycle.html", r"עד (\d+) משימות בכל ריצה", 0),
        (f"{SKILLS}/issue-lifecycle-en.html", r"Up to (\d+) tasks per run", 0),
    ],
    "overlap-wait": [
        (SPEC, r"עד (\d+) דקות, ואז ממשיך לקוד", 0),
    ],
    "escalation-share": [
        (f"{SKILLS}/usage.md", r"הסלים ב-(\d+)% מהמשימות או יותר", 0),
    ],
    "baseline-tasks": [],
    "min-after": [
        (f"{SKILLS}/usage.md", r"פחות מ-(\d+) משימות אחרי", 0),
    ],
    "lookback-window": [
        (f"{SKILLS}/usage.md", r"עד המיזוג ה-(\d+) הוא לא מדפיס", -1),
        (f"{SKILLS}/usage.md", r"ועד המיזוג ה-(\d+), כדי", 0),
        (f"{SKILLS}/usage.md", r"פחות מ-(\d+) משימות עם מדידה", 0),
        (f"{SKILLS}/usage.md", r"כל (\d+) מיזוגים", 0),
        ("skills/dev-setup/README.md", r"כל (\d+) מיזוגים", 0),
        (SPEC, r"\*\*המיזוג ה-(\d+)\*\* פותח הצעה", 0),
        (SPEC, r"והמיזוג ה-(\d+) לא פותח אחת נוספת", 1),
    ],
}


def cell(text: str) -> str:
    """A table cell without its backticks and spaces."""
    return text.strip().strip("`").strip()


def parse_table(text: str) -> dict[str, dict]:
    """The rows of the table in params.md, by key.

    A row is a Markdown table line whose first cell is a backticked key; the header and
    the separator line have none.
    """
    rows = {}
    for line in text.splitlines():
        cells = line.strip().strip("|").split("|")
        if len(cells) != len(COLUMNS) or not cells[0].strip().startswith("`"):
            continue
        row = dict(zip(COLUMNS, (cell(c) for c in cells), strict=True))
        rows[row["key"]] = row
    return rows


def parse_value(key: str, raw: str) -> int | float:
    """The value of `key` in its type; ParamError (key, reason) when not valid."""
    kind, low, high, hint = RULES[key]
    try:
        value = kind(raw)
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(raw)
    except ValueError:
        raise ParamError(f"{key}: '{raw}' אינו מספר ({hint})") from None
    if value < low or (high is not None and value > high):
        raise ParamError(f"{key}: {raw} לא תקין ({hint})")
    return value


def values(rows: dict[str, dict]) -> dict:
    """Every value of the table, typed; ParamError for a missing or invalid one."""
    out = {}
    for key in RULES:
        if key not in rows:
            raise ParamError(f"{key}: חסר בטבלה של params.md")
        out[key] = parse_value(key, rows[key]["value"])
    return out


@cache
def table() -> dict:
    """The typed values of reference/params.md, read once."""
    return values(parse_table(TABLE_FILE.read_text(encoding="utf-8")))


def value(key: str) -> int | float:
    """The value of `key`; UnknownKeyError for a key the rules do not know."""
    if key not in RULES:
        raise UnknownKeyError(key)
    return table()[key]


def require(key: str) -> int | float:
    """value(key) for a script: a broken table exits with the message, no traceback."""
    try:
        return value(key)
    except ParamError as error:
        print(f"params.md: {error}", file=sys.stderr)
        sys.exit(2)


def check_copies(
    rows: dict, root: Path = REPO, copies: dict | None = None
) -> list[str]:
    """One line per copy that holds another number, or whose anchor is not found."""
    problems = []
    for key, places in (COPIES if copies is None else copies).items():
        if key not in rows:
            continue
        for path, pattern, offset in places:
            file = root / path
            text = file.read_text(encoding="utf-8") if file.exists() else ""
            match = re.search(pattern, text)
            if not match:
                problems.append(
                    f"{path}: {key}: ההעתק לא נמצא: עדכן את הטקסט או את COPIES"
                )
                continue
            line = text.count("\n", 0, match.start()) + 1
            want = rows[key] + offset
            wrote = float(match.group(1))
            if wrote != want:
                problems.append(
                    f"{path}:{line}: {key}: כתוב {match.group(1)}, צריך {want:g}"
                )
    return problems


def check() -> list[str]:
    """The problems of the table and of its copies, one line each."""
    rows = parse_table(TABLE_FILE.read_text(encoding="utf-8"))
    problems = []
    good = {}
    for key in RULES:
        if key not in rows:
            problems.append(f"{key}: חסר בטבלה של params.md")
            continue
        try:
            good[key] = parse_value(key, rows[key]["value"])
        except ParamError as error:
            problems.append(str(error))
    return problems + check_copies(good)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("value", help="print one value")
    one.add_argument("key")
    sub.add_parser("show", help="print the whole table as JSON")
    sub.add_parser("check", help="check the values and their copies")
    args = parser.parse_args(argv)
    try:
        if args.command == "value":
            print(value(args.key))
        elif args.command == "show":
            print(json.dumps(table(), ensure_ascii=False, indent=2))
        else:
            problems = check()
            for line in problems:
                print(line)
            return 1 if problems else 0
    except UnknownKeyError:
        print(f"מפתח לא מוכר: {args.key}", file=sys.stderr)
        return 2
    except ParamError as error:
        print(f"params.md: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
