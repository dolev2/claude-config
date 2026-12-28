"""Prints only the part of a spec a task needs (S-7.5), never the whole file.

Three forms, all reading the spec from a git ref (never from the disk):
- `spec_part.py <N> [--repo owner/name]`: the issue's "אפיון:" line names the file
  and the ids (a bug: the "- **אפיון:**" line of its Plan);
- `spec_part.py <file> <S-x.y> [<S-x.y> ...]`: the same output for ids given by hand;
- `spec_part.py <file> --contents [--chapter <n>]`: the table of contents, and with
  --chapter the chapter's whole text (for whoever writes a spec).

For parts the output holds the "בריפו:" line of each part's chapter, each part's
text, and the parts they directly depend on ("תלוי ב-"), each with file and line.

Exit 0: printed. Exit 1: nothing to read (no spec line, or a file, id or chapter that
is not there): the message says why, and the file is never printed instead.
Exit 2: a failed read (the issue, the ref) or bad input.
"""

import argparse
import re
import sys
from pathlib import Path

import gh_rest
import spec_changes
import spec_check
import spec_parse
import spec_repo_line
import spec_toc

DEFAULT_REF = "origin/main"
DEPENDS = re.compile(r"^\**\s*תלוי ב-")
PART_IDS = re.compile(r"S-\d+\.\d+")
LEVEL_2 = re.compile(r"^##\s")


class NothingToReadError(Exception):
    """There is nothing to read (exit 1)."""


class ReadFailedError(Exception):
    """The read itself failed, or the input is bad (exit 2)."""


def dependencies(lines: list[str]) -> list[str]:
    """The ids on the "תלוי ב-" lines of a part: up to the first colon of each line."""
    found: list[str] = []
    for _, line in spec_parse.lines_outside_fences("\n".join(lines)):
        if DEPENDS.match(line.strip()):
            found += PART_IDS.findall(line.split(":", 1)[0])
    return list(dict.fromkeys(found))


def read_file(root: Path, ref: str, path: str) -> str:
    """The text of `path` at `ref`; a missing file is nothing to read."""
    try:
        spec_check.git(root, "rev-parse", "--verify", f"{ref}^{{commit}}")
    except ValueError as error:
        raise ReadFailedError(f"ref {ref} not found: {error}") from error
    try:
        return spec_check.git(root, "show", f"{ref}:{path}")
    except ValueError as error:
        raise NothingToReadError(f"{path} is not in {ref}") from error


def render_part(
    path: str, text: str, part_id: str, lines: list[str], texts: dict
) -> list[str]:
    """One part: its heading line with file:line, then its text."""
    parts, _ = spec_parse.parse_spec(text)
    line = next(part.line for part in parts if part.id == part_id)
    heading = lines[line - 1]
    body = texts[part_id][1]
    while body and not body[-1].strip():
        body = body[:-1]
    return [f"{heading}  ({path}:{line})", *body]


def chapter_header(text: str, line: int) -> list[str]:
    """The chapter a line sits in: its heading and its "בריפו:" line."""
    lines = text.splitlines()
    chapter = None
    for found in spec_repo_line.chapters(text):
        if found.line <= line:
            chapter = found
    if chapter is None:
        return []
    out = [lines[chapter.line - 1]]
    if spec_repo_line.REPO_LINE.match(chapter.first):
        out.append(chapter.first)
    else:
        out.append("(אין שורת בריפו: בפרק הזה)")
    return out


def parts_output(root: Path, ref: str, path: str, ids: list[str]) -> str:
    """The text for `ids` of one spec file, their chapters and direct dependencies."""
    text = read_file(root, ref, path)
    lines = text.splitlines()
    texts = spec_changes.part_texts(text)
    parts, _ = spec_parse.parse_spec(text)
    where = {part.id: part.line for part in parts}
    missing = [part_id for part_id in ids if part_id not in texts]
    if missing:
        raise NothingToReadError(f"{', '.join(missing)} not found in {path} at {ref}")
    needed = [
        dep
        for dep in dict.fromkeys(d for i in ids for d in dependencies(texts[i][1]))
        if dep not in ids
    ]
    out = [f"# {path} @ {ref}"]
    chapters_seen: set[str] = set()
    for part_id in ids:
        header = chapter_header(text, where[part_id])
        if header and header[0] not in chapters_seen:
            chapters_seen.add(header[0])
            out += ["", *header]
    out += ["", "## החלקים המבוקשים"]
    for part_id in ids:
        out += ["", *render_part(path, text, part_id, lines, texts)]
    if needed:
        out += ["", "## תלוי ב"]
    for dep in needed:
        if dep not in texts:
            print(f"warning: {dep} (a dependency) is not in {path}", file=sys.stderr)
            out += ["", f"(אזהרה: {dep} לא נמצא ב-{path})"]
            continue
        out += ["", *render_part(path, text, dep, lines, texts)]
    return "\n".join(out) + "\n"


def contents_output(root: Path, ref: str, path: str, chapter: str | None) -> str:
    """The table of contents of a spec file, and with `chapter` that chapter's text."""
    text = read_file(root, ref, path)
    lines = text.splitlines()
    bounds = spec_toc.region(lines)
    if bounds is None:
        raise NothingToReadError(f"{path} has no table of contents block")
    out = [f"# {path} @ {ref}", "", *lines[bounds[0] : bounds[1] + 1]]
    if chapter is not None:
        start = next(
            (c.line for c in spec_repo_line.chapters(text) if c.number == chapter), None
        )
        if start is None:
            raise NothingToReadError(f"chapter {chapter} not found in {path} at {ref}")
        end = len(lines)
        for number, line in spec_parse.lines_outside_fences(text):
            if number > start and LEVEL_2.match(line):
                end = number - 1
                break
        out += ["", f"{lines[start - 1]}  ({path}:{start})", *lines[start:end]]
    return "\n".join(out) + "\n"


def issue_ids(number: int, repo: str | None) -> tuple[str, list[str]]:
    """(file, ids) from the spec line of issue `number`."""
    try:
        issue = gh_rest.api(f"repos/{repo or gh_rest.current_repo()}/issues/{number}")
    except (Exception, SystemExit) as error:  # noqa: BLE001 - gh_rest exits on failure
        raise ReadFailedError(f"cannot read issue #{number}: {error}") from error
    found = spec_check.issue_spec({"body": issue.get("body") or ""})
    if found is None:
        raise NothingToReadError(f"issue #{number} has no אפיון: line")
    path, ids = found
    if not path or not ids:
        raise NothingToReadError(
            f"the אפיון: line of issue #{number} has no file or no ids"
        )
    return path, ids


def main(argv: list[str] | None = None) -> int:
    """Entry point; the exit codes are in the module docstring."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "target", nargs="+", help="an issue number, or a spec file then ids"
    )
    parser.add_argument("--ref", default=DEFAULT_REF, help="the git ref to read from")
    parser.add_argument("--repo", help="owner/name, for an issue number")
    parser.add_argument("--root", default=".", help="the repo folder")
    parser.add_argument("--contents", action="store_true", help="the table of contents")
    parser.add_argument("--chapter", help="with --contents: also this chapter's text")
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        first, rest = args.target[0], args.target[1:]
        if args.chapter is not None and not args.contents:
            raise ReadFailedError("--chapter needs --contents")
        if args.contents:
            if rest:
                raise ReadFailedError("--contents takes one file")
            print(contents_output(root, args.ref, first, args.chapter), end="")
        elif first.isdigit():
            if rest:
                raise ReadFailedError("an issue number takes no ids")
            path, ids = issue_ids(int(first), args.repo)
            print(parts_output(root, args.ref, path, ids), end="")
        else:
            if not rest or not all(PART_IDS.fullmatch(i) for i in rest):
                raise ReadFailedError(
                    "give a spec file and ids like S-7.5, or an issue number"
                )
            print(
                parts_output(root, args.ref, first, list(dict.fromkeys(rest))), end=""
            )
    except NothingToReadError as error:
        print(f"nothing to read: {error}", file=sys.stderr)
        return 1
    except ReadFailedError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
