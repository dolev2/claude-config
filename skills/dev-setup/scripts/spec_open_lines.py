"""Writes the "פתוח" status lines of a spec file from its open issues (S-1.97, #717).

A spec PR that is about to merge carries the numbers of the tasks its breakdown
opened, so no second PR writes them. `spec_check.py --open-lines` reads the open
issues and calls `write` on each spec file:
- an open part (no status line, or a "פתוח" line) that open issues point at gets
  `**מצב:** פתוח (#a, #b)` as its first line, the numbers in rising order; the line
  is rewritten, not added to, so once a new task points at the part, the number of
  one that closed (a merge that did not happen) leaves the line;
- a part that is Done or out of scope, and an open part that no open issue points
  at, stay as they are.
Reading the parts is spec_parse.py's, so an example inside a ``` block is no part.
"""

from spec_parse import Part, lines_outside_fences, parse_spec


def open_line(numbers: list[int]) -> str:
    """The status line of an open part built by these issues."""
    listed = ", ".join(f"#{number}" for number in sorted(set(numbers)))
    return f"**מצב:** פתוח ({listed})"


def status_number(text: str, part: Part) -> int:
    """The line number of an open part's status line, read as parse_spec reads it.

    It is the first non-empty line under the heading outside a ``` block.
    """
    return next(
        number
        for number, line in lines_outside_fences(text)
        if number > part.line and line.strip()
    )


def write(text: str, pointed: dict[str, list[int]]) -> str:
    """`text` with the open line of each open part that open issues point at.

    `pointed` maps a part id to the numbers of the open issues whose spec line names
    it in this file.
    """
    parts, _ = parse_spec(text)
    # The same split as parse_spec's, so its line numbers index this list.
    lines = text.splitlines(keepends=True)
    # From the bottom up, so an inserted line does not move the parts above it.
    for part in sorted(parts, key=lambda found: found.line, reverse=True):
        numbers = pointed.get(part.id)
        if part.status not in (None, "open") or not numbers:
            continue
        line = open_line(numbers)
        if part.status == "open":
            index = status_number(text, part) - 1
            ending = lines[index][len(lines[index].rstrip("\r\n")) :]
            lines[index] = line + ending
        else:
            heading = lines[part.line - 1]
            if not heading.endswith(("\n", "\r")):
                lines[part.line - 1] = heading + "\n"
            lines.insert(part.line, line + "\n")
    return "".join(lines)
