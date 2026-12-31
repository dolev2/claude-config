"""Reads the sections of a pipeline issue body: the one line, the goal, the context,
the sprint goal, the Plan's files.

The headings are the ones of the task form (dolev2/.github, task.yml), at ## or ###, the
level the repo's issues use. Used by audit_sprint.py, sprint_state.py and spec_check.py,
by goal_line.py, and by dolev-hub, which shows the one line of each issue (S-1.84).
"""

import re
from typing import NamedTuple

ONE_LINE_HEADINGS = ("בשורה אחת", "in one line")
GOAL_HEADINGS = ("מה רוצים", "goal")
CONTEXT_HEADINGS = ("הקשר / קישורים", "context")
FILES_HEADING = re.compile(r"^#{4,6}\s+(קבצים שצפויים להשתנות|files)", re.IGNORECASE)
SECTION = re.compile(r"^#{2,3}\s+(.+?)\s*$")
SUBHEADING = re.compile(r"^#{4,6}\s")
DEPENDENCY_LINE = re.compile(r"^\s*(תלוי ב|depends on)\s*:(.*)$", re.IGNORECASE)
ISSUE_REF = re.compile(r"(?<![\w/])#(\d+)\b")
# An innermost pair of parentheses: the reason next to a blocker (S-1.134).
REASON = re.compile(r"\(([^()]*)\)")
FIRST_CODE = re.compile(r"`([^`]+)`")
# The Plan writes the line bold, "- **אפיון:** ..." (#227); the context, plain.
SPEC_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*)?(אפיון|spec)\s*:(?:\*\*)?(.*)$", re.IGNORECASE
)
SPEC_PATH = re.compile(r"[^\s`\[\]()<>]+\.md\b")
SPECS_DIR = "docs/specs/"
SPEC_ID = re.compile(r"\bS-\d+\.\d+\b")
# "מטרה בספרינט: <sprint> · <n>. <goal>" (S-1.85).
SPRINT_GOAL_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*)?(מטרה בספרינט|sprint goal)\s*:(?:\*\*)?(.*)$",
    re.IGNORECASE,
)
GOAL_SEPARATOR = re.compile(r"\s*·\s*")
NUMBERED = re.compile(r"^(\d+)\.\s+(.*\S)\s*$")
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
    """The issues on the "תלוי ב:" line, outside the reasons in parentheses, or None
    when the body has no such line."""
    parts = dependency_parts(context)
    return None if parts is None else issue_numbers(parts[0])


def reason_refs(context: str) -> list[int]:
    """The issues named inside the reasons of the "תלוי ב:" line, which are not counted
    as blockers (S-1.134)."""
    parts = dependency_parts(context)
    return [] if parts is None else issue_numbers(parts[1])


def dependency_parts(context: str) -> tuple[str, str] | None:
    """(outside, inside) of the parentheses of the first "תלוי ב:" line, nested pairs
    included. A "(" that is never closed opens no reason, so a blocker after it is
    still counted."""
    for line in context.splitlines():
        match = DEPENDENCY_LINE.match(line)
        if match:
            outside, inside = match.group(2), []
            while reasons := REASON.findall(outside):
                inside += reasons
                outside = REASON.sub(" ", outside)
            return outside, " ".join(inside)
    return None


def issue_numbers(text: str) -> list[int]:
    return sorted({int(n) for n in ISSUE_REF.findall(text)})


def spec_line(context: str) -> tuple[str, list[str]] | None:
    """(spec file, section ids) from the "אפיון:" line, or None without such a line.

    A broken line keeps what it has: "" for a missing file, [] for missing ids, so that
    spec_check.py reports it instead of passing over it (claude-config #226). The line
    "אפיון: פטורה: <why>" of an exempt task's Plan names no spec, so it is none (#645).
    """
    for line in context.splitlines():
        match = SPEC_LINE.match(line)
        if match:
            rest = match.group(2)
            if rest.strip().startswith(("פטורה", "exempt")):
                continue
            path = SPEC_PATH.search(rest)
            ids = list(dict.fromkeys(SPEC_ID.findall(rest)))
            return (repo_path(path.group(0)) if path else "", ids)
    return None


class GoalLine(NamedTuple):
    """One "מטרה בספרינט" line: the sprint name, the goal's number, and its wording.
    number is None when the line names no numbered goal."""

    sprint: str
    number: int | None
    wording: str


def goal_lines(body: str | None) -> list[GoalLine]:
    """Every "מטרה בספרינט" line in the issue's context section (S-1.85), as written.

    Reading only: whether a line is valid is goal_line.check's (S-6.1).
    """
    found = []
    context = section(sections(body or ""), CONTEXT_HEADINGS)
    for line in context.splitlines():
        match = SPRINT_GOAL_LINE.match(line.strip())
        if not match:
            continue
        name, goal = (*GOAL_SEPARATOR.split(match.group(2), maxsplit=1), "")[:2]
        goal = goal.strip()
        number = NUMBERED.match(goal)
        if number:
            found.append(GoalLine(name.strip(), int(number[1]), number[2]))
        else:
            found.append(GoalLine(name.strip(), None, goal))
    return found


def without_goal_lines(body: str) -> str:
    """The body without the "מטרה בספרינט" lines of its context section, every other
    character as it was: the guard deletes a superfluous line this way (S-6.2)."""
    kept = []
    current = ""
    for line in body.splitlines(keepends=True):
        match = SECTION.match(line.rstrip("\r\n"))
        if match:
            current = match.group(1).lower()
        elif current in CONTEXT_HEADINGS and SPRINT_GOAL_LINE.match(line.strip()):
            continue
        kept.append(line)
    return "".join(kept)


def with_goal_line(body: str, line: str) -> str | None:
    """The body with exactly one "מטרה בספרינט" line, `line`, every other character as
    it was (S-6.4); None when the body has no context section to put it in.

    The first goal line of the context section is replaced and the others dropped; with
    none, the line goes under the "אפיון:" line, else at the end of the section.
    """
    lines = body.splitlines(keepends=True)
    start = end = None
    for index, text in enumerate(lines):
        match = SECTION.match(text.rstrip("\r\n"))
        if match and start is None and match.group(1).lower() in CONTEXT_HEADINGS:
            start = index + 1
        elif match and start is not None:
            end = index
            break
    if start is None:
        return None
    end = len(lines) if end is None else end
    ending = "\r\n" if lines[start - 1].endswith("\r\n") else "\n"
    written = line + ending
    inside = range(start, end)
    goal_at = [i for i in inside if SPRINT_GOAL_LINE.match(lines[i].strip())]
    if goal_at:
        lines[goal_at[0]] = written
        for i in reversed(goal_at[1:]):
            del lines[i]
        return "".join(lines)
    spec_at = [i for i in inside if SPEC_LINE.match(lines[i].strip())]
    # A `---` rule closes the visible context: the line goes above it.
    filled = [i for i in inside if lines[i].strip() and lines[i].strip() != "---"]
    after = spec_at[-1] if spec_at else (filled[-1] if filled else start - 1)
    if not lines[after].endswith("\n"):
        lines[after] += ending
    lines.insert(after + 1, written)
    return "".join(lines)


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
