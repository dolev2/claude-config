"""Reads the sections of a pipeline issue body: the one line, the goal, the context,
the sprint goal, the Plan's files.

The headings are the ones of the task form (dolev2/.github, task.yml), at ## or ###, the
level the repo's issues use. Used by audit_sprint.py, sprint_state.py and spec_check.py,
and by dolev-hub, which shows the one line and the sprint goal of each issue (S-1.84,
S-1.85).
"""

import re

ONE_LINE_HEADINGS = ("בשורה אחת", "in one line")
GOAL_HEADINGS = ("מה רוצים", "goal")
CONTEXT_HEADINGS = ("הקשר / קישורים", "context")
FILES_HEADING = re.compile(r"^#{4,6}\s+(קבצים שצפויים להשתנות|files)", re.IGNORECASE)
SECTION = re.compile(r"^#{2,3}\s+(.+?)\s*$")
SUBHEADING = re.compile(r"^#{4,6}\s")
DEPENDENCY_LINE = re.compile(r"^\s*(תלוי ב|depends on)\s*:(.*)$", re.IGNORECASE)
ISSUE_REF = re.compile(r"(?<![\w/])#(\d+)\b")
FIRST_CODE = re.compile(r"`([^`]+)`")
# The Plan writes the line bold, "- **אפיון:** ..." (#227); the context, plain.
SPEC_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*)?(אפיון|spec)\s*:(?:\*\*)?(.*)$", re.IGNORECASE
)
SPEC_PATH = re.compile(r"[^\s`\[\]()<>]+\.md\b")
SPECS_DIR = "docs/specs/"
SPEC_ID = re.compile(r"\bS-\d+\.\d+\b")
# "מטרה בספרינט: <sprint> · <n>. <goal>", or "... · לא מתאימה למטרות הספרינט" (S-1.85).
SPRINT_GOAL_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*)?(מטרה בספרינט|sprint goal)\s*:(?:\*\*)?(.*)$",
    re.IGNORECASE,
)
GOAL_SEPARATOR = re.compile(r"\s*·\s*")
NOT_FITTING = "לא מתאימה למטרות הספרינט"
NUMBERED = re.compile(r"^(\d+)\.\s+(.*\S)\s*$")
SPRINT_NUMBER = re.compile(r"\d+")
BRANCH_LINE = re.compile(r"^\s*\*\*Branch:\*\*\s*`([^`]+)`", re.MULTILINE)


def sections(body: str) -> dict[str, str]:
    """Splits an issue body by its ## / ### headings; keys are lower-cased headings."""
    found: dict[str, list[str]] = {}
    current = ""
    for line in body.splitlines():
        match = SECTION.match(line)
        if match:
            current = match.group(1).lower()
            found[current] = []
        elif current:
            found[current].append(line)
    return {name: "\n".join(lines) for name, lines in found.items()}


def section(parts: dict[str, str], headings: tuple[str, ...]) -> str:
    return next((parts[h] for h in headings if h in parts), "")


# Markdown marks the one line drops: bold and code anywhere in it, and at its ends also
# italics, a list bullet and a quote.
INLINE_MARKS = re.compile(r"\*\*|__|`")
EDGE_MARKS = "*_-> "


def one_line(body: str | None) -> str:
    """The issue's "בשורה אחת" section (S-1.84): its first non-empty line, without
    Markdown marks; "" when the body has no such section, or it is empty.
    A form left blank writes "_No response_", which reads as empty too."""
    text = section(sections(body or ""), ONE_LINE_HEADINGS)
    for line in text.splitlines():
        line = INLINE_MARKS.sub("", line).strip().strip(EDGE_MARKS).strip()
        if line and line.lower() != "no response":
            return line
    return ""


def dependency_line(context: str) -> list[int] | None:
    """The issues on the "תלוי ב:" line, or None when the body has no such line."""
    for line in context.splitlines():
        match = DEPENDENCY_LINE.match(line)
        if match:
            return sorted({int(n) for n in ISSUE_REF.findall(match.group(2))})
    return None


def spec_line(context: str) -> tuple[str, list[str]] | None:
    """(spec file, section ids) from the "אפיון:" line, or None without such a line.

    A broken line keeps what it has: "" for a missing file, [] for missing ids, so that
    spec_check.py reports it instead of passing over it (claude-config #226).
    """
    for line in context.splitlines():
        match = SPEC_LINE.match(line)
        if match:
            rest = match.group(2)
            path = SPEC_PATH.search(rest)
            ids = list(dict.fromkeys(SPEC_ID.findall(rest)))
            return (repo_path(path.group(0)) if path else "", ids)
    return None


def sprint_goal(body: str | None, sprint: str) -> int | None:
    """The goal of `sprint` the issue serves, from its "מטרה בספרינט" line (S-1.85).

    The goal's number; 0 when the line says the issue fits none of the sprint's goals;
    None without such a line, or when the line names another sprint or no number.
    The line's sprint is `sprint` when the names match, or when both carry the same
    first number: renaming a milestone ("Sprint 1 - x" to "ספרינט 1 - y") keeps it.
    """
    context = section(sections(body or ""), CONTEXT_HEADINGS)
    for line in context.splitlines():
        match = SPRINT_GOAL_LINE.match(line.strip())
        if not match:
            continue
        name, goal = (*GOAL_SEPARATOR.split(match.group(2), maxsplit=1), "")[:2]
        if not same_sprint(name.strip(), sprint):
            return None
        goal = goal.strip()
        if goal.startswith(NOT_FITTING):
            return 0
        number = NUMBERED.match(goal)
        return int(number.group(1)) if number else None
    return None


def same_sprint(line_name: str, sprint: str) -> bool:
    """Whether a goal line's sprint name is `sprint`: the same name, or the same first
    number when both names have one (a renamed milestone keeps its number)."""
    if line_name == sprint:
        return True
    line_number, sprint_number = (
        SPRINT_NUMBER.search(line_name),
        SPRINT_NUMBER.search(sprint),
    )
    return bool(line_number and sprint_number) and line_number[0] == sprint_number[0]


def milestone_goals(description: str | None) -> dict[int, str]:
    """The numbered goals of a milestone's description (S-1.85): number to goal.

    Any line before the list (an opening sentence) is skipped; an empty description
    gives {}.
    """
    goals: dict[int, str] = {}
    for line in (description or "").splitlines():
        match = NUMBERED.match(line)
        if match:
            goals.setdefault(int(match.group(1)), match.group(2))
    return goals


def repo_path(path: str) -> str:
    """A spec path from the repo root: a link to the file on GitHub becomes its path."""
    return path[path.index(SPECS_DIR) :] if SPECS_DIR in path else path


def plan_files(plan: str) -> set[str]:
    """The first `path` of each bullet under the Plan's "files expected to change"."""
    files: set[str] = set()
    inside = False
    for line in plan.splitlines():
        if FILES_HEADING.match(line):
            inside = True
        elif SUBHEADING.match(line):
            inside = False
        elif inside and line.lstrip().startswith("- "):
            match = FIRST_CODE.search(line)
            if match:
                files.add(match.group(1))
    return files


def plan_branch(plan: str) -> str | None:
    """The branch on the Plan's `**Branch:**` line, or None when it has none."""
    match = BRANCH_LINE.search(plan)
    return match.group(1) if match else None


def mentioned(text: str) -> set[int]:
    """The issue numbers named in `text`, outside its dependency line."""
    lines = (line for line in text.splitlines() if not DEPENDENCY_LINE.match(line))
    return {int(n) for n in ISSUE_REF.findall("\n".join(lines))}
