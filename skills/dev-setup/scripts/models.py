"""The model and effort of each pipeline stage, from the table in reference/models.md.

Run with any Python 3.11+ (stdlib only):

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/models.py" row code               # one row, as JSON
    python "$S/models.py" child explore          # the row a child opens on, by status
    python "$S/models.py" child explore --escalated   # the same on the strong model
    python "$S/models.py" session task --configured <id> --current <id> --served <id>
    python "$S/models.py" check                  # each skill's frontmatter vs the table

`session` compares the three model fields of `get_session` with the rows of a
session's kind (SESSION_ROWS): exit 0 and {"match": true} when they agree, exit 1 and
the reason when not. `check` exits 1 with one line per skill whose `model` or `effort`
differs from its row, saying what to change. An unknown key, status or kind exits 2.

The table, and where each row applies: ../reference/models.md (S-1.104).
"""

import argparse
import json
import re
import sys
from functools import cache
from pathlib import Path

TABLE_FILE = Path(__file__).resolve().parents[1] / "reference" / "models.md"
SKILLS_DIR = Path(__file__).resolve().parents[2]
COLUMNS = ("key", "work", "skill", "model", "effort")
FAMILY_RE = re.compile(r"(opus|sonnet|haiku|fable)", re.IGNORECASE)
# The rows a child of the orchestrator may run on, by the status it opens on; the
# first is the one it opens with. A child that plans and codes (S-2.17) opens on
# `code`, and its first turn runs dev-plan on `plan` (models.md).
CHILD_ROWS = {
    "spec": ("spec",),
    "explore": ("code", "plan"),
    "ready-to-execute": ("code",),
    "needs-repair": ("escalated",),
}
# The label Dolev puts on a task that runs whole on the strong model (S-1.105), and the
# marker a child writes in an issue comment when a stage got stuck: `<!-- escalation:
# <stage> <reason> -->`. Either one moves every later child of the issue to `escalated`.
STRONG_LABEL = "strong-model"
# At the start of a line, so a marker quoted in a sentence or a code span is not one;
# the stage starts with a letter, so `<!-- escalation: -->` has none.
ESCALATION_RE = re.compile(
    r"^<!--[ \t]*escalation:[ \t]*([A-Za-z][\w-]*)[ \t]*(.*?)-->", re.M
)
# The rows a session may run on, by its kind, for `session`: the status an issue is in
# moves while its child works, so the check reads the kind of the session instead. A
# `task` child is every child of an issue, one that plans and codes included; a
# `spec` child writes a spec (its branch is claude/spec-*). The first row is the one
# it opens with.
SESSION_ROWS = {
    "spec": ("spec",),
    "task": ("code", "plan"),
    "orchestrate": ("orchestrate",),
}


class UnknownKeyError(KeyError):
    """A stage key or a child status that the table does not have."""


def cell(text: str) -> str:
    """A table cell without its backticks and spaces."""
    return text.strip().strip("`").strip()


def parse_table(text: str) -> dict[str, dict]:
    """The rows of the table in models.md, by key.

    A row is a Markdown table line whose first cell is a backticked key; the header and
    the separator line have none, and other tables in the file are not read.
    """
    rows = {}
    for line in text.splitlines():
        cells = line.strip().strip("|").split("|")
        if len(cells) != len(COLUMNS) or not cells[0].strip().startswith("`"):
            continue
        row = dict(zip(COLUMNS, (cell(c) for c in cells), strict=True))
        rows[row["key"]] = row
    return rows


@cache
def table() -> dict[str, dict]:
    """The table of reference/models.md, read once."""
    return parse_table(TABLE_FILE.read_text(encoding="utf-8"))


def row(key: str, rows: dict[str, dict] | None = None) -> dict:
    """The row of stage `key`; UnknownKeyError when the table has none."""
    rows = table() if rows is None else rows
    if key not in rows:
        raise UnknownKeyError(key)
    return rows[key]


def escalation_marks(comments: list[str]) -> list[dict]:
    """The escalation markers in issue comment bodies: [{"stage", "reason"}].

    A marker that does not parse (no stage) is skipped, so a broken one never moves a
    task to the strong model by accident.
    """
    found = []
    for body in comments:
        for stage, reason in ESCALATION_RE.findall(body or ""):
            found.append({"stage": stage, "reason": reason.strip()})
    return found


def stage_row(labels: list[str], comments: list[str]) -> str:
    """The row key a task's stages run on: `escalated` or `code` (S-1.105).

    `escalated` when the issue carries the strong-model label, or when a comment holds
    an escalation marker. The marker stays after the label is removed, so a task that
    escalated never goes back to the cheap model.
    """
    if STRONG_LABEL in labels or escalation_marks(comments):
        return "escalated"
    return "code"


def child(
    status: str, rows: dict[str, dict] | None = None, escalated: bool = False
) -> dict:
    """{"model", "effort"} a child opens with, by the status it is dispatched on.

    `escalated` (a marker or the label on the issue) opens a code child on the
    `escalated` row; a repair round always does (S-1.105, case 3).
    """
    if status not in CHILD_ROWS:
        raise UnknownKeyError(status)
    key = CHILD_ROWS[status][0]
    if escalated and key == "code":
        key = "escalated"
    opening = row(key, rows)
    return {"model": opening["model"], "effort": opening["effort"]}


def family(model_id: str | None) -> str:
    """The family of a model id (claude-sonnet-5-5 -> sonnet), or the id itself."""
    match = FAMILY_RE.search(model_id or "")
    return match[1].lower() if match else (model_id or "")


def session_mismatch(
    keys: tuple[str, ...],
    configured: str | None,
    current: str | None,
    served: str | None,
    rows: dict[str, dict] | None = None,
) -> str | None:
    """Why a session's models differ from the rows `keys`, or None when they agree.

    `configured` is what the session was opened with (`configured_model`), `current`
    what it runs on now (`session_context.model`), and `served` what ran its last
    turn (`external_metadata.last_served_model`). The first key is the row it was
    opened on; the others are rows its own skills may switch to in a turn.
    """
    opening = row(keys[0], rows)["model"]
    allowed = {row(key, rows)["model"] for key in keys}
    if configured and family(configured) != opening:
        return f"נפתח על {family(configured)}, ובטבלה {opening}"
    for name, value in (("עכשיו", current), ("בתור האחרון", served)):
        if value and family(value) not in allowed:
            return f"השירות החליף מודל: {name} {family(value)}, ובטבלה {opening}"
    return None


def frontmatter(text: str) -> dict[str, str]:
    """The `key: value` lines of a SKILL.md's frontmatter."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        key, sep, value = line.partition(":")
        if sep and not key.startswith(" "):
            found[key.strip()] = value.strip()
    return found


def skill_gaps(rows: dict[str, dict], skills_dir: Path) -> list[str]:
    """One line per skill whose frontmatter differs from its row in the table."""
    gaps = []
    for entry in rows.values():
        if not entry["skill"]:
            continue
        path = skills_dir / entry["skill"] / "SKILL.md"
        if not path.is_file():
            gaps.append(f"{entry['skill']}: no SKILL.md at {path}")
            continue
        head = frontmatter(path.read_text(encoding="utf-8"))
        for field in ("model", "effort"):
            if head.get(field) != entry[field]:
                gaps.append(
                    f"{entry['skill']}/SKILL.md: set `{field}: {entry[field]}` in the "
                    f"frontmatter (row `{entry['key']}` of reference/models.md), "
                    f"found {head.get(field) or 'nothing'}"
                )
    return gaps


def main(argv: list[str] | None = None) -> int:
    """Runs one command; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("row").add_argument("key")
    child_parser = commands.add_parser("child")
    child_parser.add_argument("status")
    child_parser.add_argument("--escalated", action="store_true")
    session = commands.add_parser("session")
    session.add_argument("kind", help="spec, task or orchestrate")
    session.add_argument(
        "--escalation",
        choices=("escalation", "override"),
        help="the child opened on the escalated row (S-1.105)",
    )
    session.add_argument("--configured")
    session.add_argument("--current")
    session.add_argument("--served")
    commands.add_parser("check")
    args = parser.parse_args(argv)
    try:
        if args.command == "row":
            print(json.dumps(row(args.key), ensure_ascii=False))
        elif args.command == "child":
            print(json.dumps(child(args.status, escalated=args.escalated)))
        elif args.command == "session":
            if args.kind not in SESSION_ROWS:
                raise UnknownKeyError(args.kind)
            keys = SESSION_ROWS[args.kind]
            if args.escalation:
                keys = ("escalated", *keys)
            reason = session_mismatch(keys, args.configured, args.current, args.served)
            out = {"match": reason is None, "reason": reason}
            if args.escalation and reason is None:
                out["note"] = "הסלמה" if args.escalation == "escalation" else "עקיפה"
            print(json.dumps(out, ensure_ascii=False))
            return 0 if reason is None else 1
        else:
            gaps = skill_gaps(table(), SKILLS_DIR)
            for gap in gaps:
                print(gap)
            return 1 if gaps else 0
    except UnknownKeyError as error:
        print(f"unknown stage or status: {error.args[0]}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
