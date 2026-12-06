"""Writes the missing "פתוח" status lines of a spec file from its open issues (S-1.102).

A spec PR writes the line of each part it adds, with the number of the proposal (or
the parent) that builds it, so no PR of its own writes the lines. The one part left
without a line is one an issue was opened for with no spec PR (a breakdown Dolev asked
for, of a part written with no number): the next spec PR gives it its line.
`spec_check.py --open-lines` reads the open issues and calls `write` on each spec file:
- an open part with no status line that open issues point at gets
  `**מצב:** פתוח (#a, #b)` as its first line, the numbers in rising order;
- a part that already has a status line ("פתוח", Done or out of scope), and a part
  that no open issue points at, stay as they are: the number of a proposal that became
  a parent stays on its parts while its children are built (S-1.102).
Reading the parts is spec_parse.py's, so an example inside a ``` block is no part.
"""

from spec_parse import parse_spec


def open_line(numbers: list[int]) -> str:
    """The status line of an open part built by these issues."""
    listed = ", ".join(f"#{number}" for number in sorted(set(numbers)))
    return f"**מצב:** פתוח ({listed})"


def write(text: str, pointed: dict[str, list[int]]) -> str:
    """`text` with the open line of each part with no status line that open issues name.

    `pointed` maps a part id to the numbers of the open issues whose spec line names
    it in this file.
    """
    parts, _ = parse_spec(text)
    # The same split as parse_spec's, so its line numbers index this list.
    lines = text.splitlines(keepends=True)
    # From the bottom up, so an inserted line does not move the parts above it.
    for part in sorted(parts, key=lambda found: found.line, reverse=True):
        numbers = pointed.get(part.id)
        if part.status is not None or not numbers:
            continue
        heading = lines[part.line - 1]
        if not heading.endswith(("\n", "\r")):
            lines[part.line - 1] = heading + "\n"
        lines.insert(part.line, open_line(numbers) + "\n")
    return "".join(lines)
