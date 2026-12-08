"""Who runs the skill evals now, for the sprint orchestrator (S-2.28, #708).

The usage limit is the account's, and a full evals run is expensive (S-1.80), so at most
one child runs them at a time. Only a child that really runs them counts (S-1.101):

1. Dolev asked for a run in the PR: the line `הרצת תרחישים: כן` alone on a line, in the
   issue's body or in a comment.
2. A bug opened from the end-of-sprint run (S-2.30) carries the same line.
3. A task whose spec part says it is done at the end of the sprint (`**מתי היא נעשית:**
   בסוף הספרינט`, like S-1.100 and S-1.93).

A child that only touches a skill is no evals child. Stdlib only.
"""

import re
from collections.abc import Iterable

from spec_parse import parse_spec

MARKER = re.compile(r"^[ \t]*הרצת תרחישים:[ \t]*כן[ \t]*$", re.MULTILINE)
END_OF_SPRINT = re.compile(r"\*\*מתי \S+ נעש\S*:\*\*\s*בסוף הספרינט")
HEADING = re.compile(r"^#{1,4} ")


def marked(text: str) -> bool:
    """Whether `text` holds the evals line, alone on a line."""
    return bool(MARKER.search(text or ""))


def end_of_sprint_issues(files: dict[str, str]) -> set[int]:
    """The issues named by an open spec part that is done at the end of the sprint."""
    found: set[int] = set()
    for text in files.values():
        lines = text.splitlines()
        for part in parse_spec(text)[0]:
            if part.status != "open" or not part.open_issues:
                continue
            body = []
            for line in lines[part.line :]:
                if HEADING.match(line):
                    break
                body.append(line)
            if END_OF_SPRINT.search("\n".join(body)):
                found.update(part.open_issues)
    return found


def eval_issues(
    nodes: Iterable[dict],
    comments: Iterable[tuple[int, str]],
    by_spec: set[int],
) -> set[int]:
    """The open issues that run the evals: the spec's, or marked in body or comment.

    `comments` is (issue number, text).
    """
    found = set(by_spec)
    found |= {n["number"] for n in nodes if marked(n.get("body") or "")}
    found |= {number for number, text in comments if marked(text)}
    return found & {n["number"] for n in nodes}


def hold_by_evals(number: int, evals: set[int], running: list[int]) -> dict | None:
    """{number, by} when #number runs evals and another evals child is running."""
    if number not in evals:
        return None
    others = sorted(set(running) & evals - {number})
    return {"number": number, "by": others} if others else None
