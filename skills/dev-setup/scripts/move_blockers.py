"""Moves what a proposal blocks onto the tasks its breakdown opened (S-1.94).

Usage:
    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/move_blockers.py" 698 712 713         # the proposal, then its tasks
    python "$S/move_blockers.py" 698                 # no task: says what is released
    python "$S/move_blockers.py" --back 698 712 713  # the spec did not merge (S-1.97)
    python "$S/move_blockers.py" 698 712 --dry-run   # prints, writes nothing
    python "$S/move_blockers.py" 698 712 --repo owner/name

For each open issue of the same repo that the sources block (the proposal; with
`--back`, the tasks), in this order, so it is never unblocked for a moment:
1. a Blocked by link to each target (the tasks; with `--back`, the proposal) it lacks;
2. on its "תלוי ב:" line, the sources' numbers become the targets' numbers, with no
   number twice; the rest of the line and of the body stays as it was. No such line:
   the links move, and no line is added;
3. the links to the sources are deleted, so the line and the links list the same
   issues (audit_sprint.py, LINE-MISMATCH).
A closed issue, and one of another repo, are not touched. With no task, nothing is
written: each issue the proposal blocks is printed as released.

Prints one line per issue: `#X: #698 -> #712, #713`, with `(no "תלוי ב:" line)` when
it had none and a note when its line names none of the sources, or `#X: released`;
`nothing blocked` when the sources block no issue.
"""

import argparse
import re
import sys

from gh_rest import api, api_list, current_repo, gh_api, other_repo
from issue_body import DEPENDENCY_LINE


def issue_number(text: str) -> int:
    """The issue number from `42` or `#42`; argparse turns a ValueError into exit 2."""
    number = int(text.lstrip("#"))
    if number <= 0:
        raise ValueError(text)
    return number


def ref(number: int) -> re.Pattern:
    """`#<number>` as a whole reference: not `#7` inside `#71`, not `o/r#7`."""
    return re.compile(rf"(?<![\w/])#{number}(?!\d)")


def drop_ref(text: str, number: int) -> str:
    """`text` without `#<number>` and the comma that joined it to its neighbour."""
    pattern = ref(number)
    for joined in (rf",\s*{pattern.pattern}", rf"{pattern.pattern}\s*,\s*"):
        text, count = re.subn(joined, "", text, count=1)
        if count:
            return text
    return pattern.sub("", text, count=1)


def moved_line(line: str, sources: list[int], targets: list[int]) -> str:
    """The "תלוי ב:" line with the sources' numbers replaced by the targets'.

    The first source on the line takes the targets that are not on it yet; every other
    source is dropped. A line with no source on it comes back unchanged.
    """
    head, _, rest = line.partition(":")
    present = [n for n in sources if ref(n).search(rest)]
    if not present:
        return line
    for number in present[1:]:
        rest = drop_ref(rest, number)
    missing = [n for n in targets if not ref(n).search(rest)]
    if missing:
        new = ", ".join(f"#{n}" for n in missing)
        rest = ref(present[0]).sub(new, rest, count=1)
    else:
        rest = drop_ref(rest, present[0])
    return f"{head}:{rest}"


def moved_body(body: str, sources: list[int], targets: list[int]) -> str | None:
    """The body with its first "תלוי ב:" line moved, or None when it has no such line.

    Only that line changes; every other line, and the line endings, stay as they were.
    """
    lines = body.splitlines(keepends=True)
    for index, line in enumerate(lines):
        text = line.rstrip("\r\n")
        if DEPENDENCY_LINE.match(text):
            lines[index] = moved_line(text, sources, targets) + line[len(text) :]
            return "".join(lines)
    return None


def dependents(repo: str, sources: list[int], targets: list[int]) -> list[dict]:
    """The open issues of `repo` that a source blocks, each once, by number.

    The sources and targets themselves are left out: a task the spec says waits for
    another task keeps that link (S-1.66). Each carries `sources`, the ones blocking it.
    """
    found: dict[int, dict] = {}
    for source in sources:
        for issue in api_list(
            f"repos/{repo}/issues/{source}/dependencies/blocking?per_page=100"
        ):
            number = issue["number"]
            if (
                issue.get("state") != "open"
                or other_repo(repo, issue.get("repository_url"))
                or number in sources
                or number in targets
            ):
                continue
            found.setdefault(number, {"number": number, "sources": []})
            found[number]["sources"].append(source)
    return [found[n] for n in sorted(found)]


def blocker_numbers(repo: str, number: int) -> set[int]:
    """The numbers of the issues of `repo` that block `number`, open or closed."""
    links = api_list(
        f"repos/{repo}/issues/{number}/dependencies/blocked_by?per_page=100"
    )
    return {i["number"] for i in links if not other_repo(repo, i.get("repository_url"))}


def issue_id(repo: str, number: int) -> int:
    """The REST id of an issue: the dependency API takes it, not the number."""
    return api(f"repos/{repo}/issues/{number}")["id"]


def move_one(
    repo: str, number: int, sources: list[int], targets: list[int], dry_run: bool
) -> str:
    """Moves one issue's blockers from `sources` to `targets`; returns a line note.

    The note is "" when the "תלוי ב:" line moved, and says why otherwise: the body has
    no such line, or the line names none of the sources.

    The order is the guarantee of S-1.94: the new links exist before the old ones go.
    With `dry_run`, only reads.
    """
    body = api(f"repos/{repo}/issues/{number}").get("body") or ""
    new_body = moved_body(body, sources, targets)
    note = line_note(body, new_body, sources)
    if dry_run:
        return note
    linked = blocker_numbers(repo, number)
    links = f"repos/{repo}/issues/{number}/dependencies/blocked_by"
    for target in targets:
        if target not in linked:
            target_id = issue_id(repo, target)
            gh_api(links, "-X", "POST", "-F", f"issue_id={target_id}")
    if new_body is not None and new_body != body:
        gh_api(f"repos/{repo}/issues/{number}", "-X", "PATCH", "-f", f"body={new_body}")
    for source in sources:
        gh_api(f"{links}/{issue_id(repo, source)}", "-X", "DELETE")
    return note


def line_note(body: str, new_body: str | None, sources: list[int]) -> str:
    """What the output adds about the line: "" when it moved."""
    if new_body is None:
        return ' (no "תלוי ב:" line)'
    if new_body == body:
        return f' ("תלוי ב:" line does not name {refs_text(sources)})'
    return ""


def refs_text(numbers: list[int]) -> str:
    return ", ".join(f"#{n}" for n in numbers)


def run(repo: str, sources: list[int], targets: list[int], dry_run: bool) -> list[str]:
    """Moves every dependent of `sources` onto `targets`; returns the lines to print."""
    found = dependents(repo, sources, targets)
    if not found:
        return ["nothing blocked"]
    lines = []
    for issue in found:
        number, own = issue["number"], issue["sources"]
        if not targets:
            lines.append(f"#{number}: released")
            continue
        note = move_one(repo, number, own, targets, dry_run)
        lines.append(f"#{number}: {refs_text(own)} -> {refs_text(targets)}{note}")
    return lines


def main(argv: list[str]) -> int:
    """Moves the blockers named in argv and prints the result; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("proposal", type=issue_number, help="the proposal's number")
    parser.add_argument(
        "tasks", type=issue_number, nargs="*", help="the tasks opened from it"
    )
    parser.add_argument(
        "--back",
        action="store_true",
        help="move back from the tasks to the proposal (the spec did not merge)",
    )
    parser.add_argument("--dry-run", action="store_true", help="print, write nothing")
    parser.add_argument(
        "--repo", help="owner/name; defaults to the repo of the current directory"
    )
    args = parser.parse_args(argv)
    if args.back and not args.tasks:
        parser.error("--back needs the tasks to move back from")
    if args.proposal in args.tasks:
        parser.error("the proposal cannot be one of its own tasks")
    repo = args.repo or current_repo()
    tasks = list(dict.fromkeys(args.tasks))
    if args.back:
        sources, targets = tasks, [args.proposal]
    else:
        sources, targets = [args.proposal], tasks
    print("\n".join(run(repo, sources, targets, args.dry_run)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
