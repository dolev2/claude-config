"""The helper of the end-of-sprint instructions audit (S-7.7, #867).

Once a sprint, agents read all the pipeline's instructions and return contradictions
and duplicates; this script does what needs no agent and joins the rest into one
list. The procedure: reference/sprint-end-audit.md. Five commands, JSON lines on
stdout (`report` prints Markdown):

    stale                            references to a file, section or part that is gone
    groups                           the file groups, one per agent
    report <files...> [--skip F] [--json OUT]
                                     the agents' findings and `stale`, as one list
    skip <findings> --chosen 1,3|none [--previous F]
                                     the skip list: what was not chosen, and the old one
    previous                         the skip list of the last audit, from GitHub

A finding is one JSON object: {"kind": "contradiction"|"duplicate"|"stale",
"places": [{"file", "line"}, ...], "what": "<one sentence>"}. Exit 0, or 2 when an
input is not valid (the file and line on stderr) or GitHub cannot be read.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

import gh_rest
import load_budget
from load_budget import Reader
from spec_parse import lines_outside_fences, parse_spec

ROOT = Path(__file__).resolve().parents[3]
HOME_PREFIXES = ("$HOME/.claude/", "~/.claude/")
REPO_DIRS = ("skills", "rules", "hooks", "docs", "evals", "env", ".github")
SKILL_DIRS = ("reference", "scripts", "templates")
NOT_AUDITED = ("skills/dev-setup/reference/diagram.md",)
EXTENSIONS = re.compile(r"\.(md|py|json|yml|html)$")
BACKTICKED = re.compile(r"`([^`\s]+)`")
BOLD_LEAD = re.compile(r"^\s*(?:[-*]|\d+\.)?\s*\*\*(.+?)\*\*")
SECTION_REF = re.compile(r'`([^`\s]+\.md)`\s*(?:,\s*|\()["“״]([^"”״)]+)["”״]')
PART_REF = re.compile(r"\bS-\d+\.\d+\b")
SKIPPED_DIRS = {".git", ".pytest_cache", ".ruff_cache", "__pycache__", "node_modules"}
GROUP_CAP = 150_000
KINDS = ("contradiction", "duplicate", "stale")
KIND_LABELS = {"contradiction": "סתירה", "duplicate": "כפילות", "stale": "ישן"}
AUDIT_LINE = "בדיקת סתירות: כן"
NOT_CHOSEN = "לא נבחרו"
SKIP_BLOCK = re.compile(r"```jsonl\r?\n(.*?)```", re.S)


class Tree:
    """The files of the repo, for checking that a reference points at something."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.paths: set[str] = set()
        for folder, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIPPED_DIRS]
            for name in names:
                self.paths.add((Path(folder) / name).relative_to(root).as_posix())
        self.names = {file_name(p) for p in self.paths}

    def exists(self, token: str) -> bool | None:
        """Whether the file `token` names exists; None when it cannot be checked."""
        for prefix in HOME_PREFIXES:
            if token.startswith(prefix):
                return token[len(prefix) :] in self.paths
        if any(char in token for char in "<{*$"):
            return None
        if "/" not in token:
            return token in self.names
        first = token.split("/")[0]
        if first in REPO_DIRS:
            return token in self.paths
        if first in SKILL_DIRS:
            return any(p == token or p.endswith("/" + token) for p in self.paths)
        return None


def file_name(path: str) -> str:
    """The file name of a repo-relative path."""
    return path.rsplit("/", 1)[-1]


def normalized(text: str) -> str:
    """A heading or a section name without backticks and quotes, for comparing."""
    return re.sub(r"\s+", " ", re.sub(r"[`\"'“”״]", "", text)).strip()


def headings(text: str) -> list[str]:
    """The normalized section names of a Markdown file: headings and bold lead-ins."""
    names = []
    for _, line in lines_outside_fences(text):
        lead = BOLD_LEAD.match(line)
        if line.startswith("#"):
            names.append(normalized(line.lstrip("#")))
        elif lead:
            names.append(normalized(lead[1]))
    return names


def audited_files(root: Path) -> dict[str, list[str]]:
    """The audited files by area: the base, the skills, and the pipeline docs."""
    read = load_budget.disk_reader(root)
    rules = load_budget.git_files(root, None, "rules/*.md")
    envs = load_budget.git_files(root, None, "env/*.md")
    docs = load_budget.git_files(root, None, "skills/dev-setup/reference/*.md")
    return {
        "base": load_budget.base_files(read, rules, envs),
        "skills": load_budget.git_files(root, None, "skills/dev-*/SKILL.md"),
        "docs": [d for d in docs if d not in NOT_AUDITED],
    }


def finding(kind: str, file: str, line: int, what: str) -> dict:
    """A one-place finding."""
    return {"kind": kind, "places": [{"file": file, "line": line}], "what": what}


def stale(root: Path = ROOT) -> list[dict]:
    """References in the audited files to a file, section or spec part that is gone."""
    tree = Tree(root)
    read = load_budget.disk_reader(root)
    spec_ids = set()
    for spec in load_budget.git_files(root, None, "docs/specs/*.md"):
        parts, _ = parse_spec(read(spec) or "")
        spec_ids |= {part.id for part in parts}
    found = []
    for files in audited_files(root).values():
        for file in files:
            text = read(file) or ""
            found += stale_in(file, text, tree, read, spec_ids)
    return found


def stale_in(
    file: str, text: str, tree: Tree, read: Reader, spec_ids: set[str]
) -> list[dict]:
    """The stale references of one file."""
    found = []
    for number, line in lines_outside_fences(text):
        for token in BACKTICKED.findall(line):
            bare_extension = token.startswith(".") and "/" not in token
            if (
                EXTENSIONS.search(token)
                and not bare_extension
                and tree.exists(token) is False
            ):
                found.append(
                    finding(
                        "stale", file, number, f"ההפניה לקובץ `{token}`: אין קובץ כזה"
                    )
                )
        for token, section in SECTION_REF.findall(line):
            target = target_path(tree, token)
            if target and normalized(section) not in " | ".join(
                headings(read(target) or "")
            ):
                what = f'ההפניה לסעיף "{section}" ב-`{token}`: אין כותרת כזו'
                found.append(finding("stale", file, number, what))
        if spec_ids:
            for part in sorted(set(PART_REF.findall(line)) - spec_ids):
                found.append(
                    finding("stale", file, number, f"החלק {part} לא נמצא באפיון")
                )
    return found


def target_path(tree: Tree, token: str) -> str | None:
    """The repo path of the file a reference names; None when unclear."""
    for prefix in HOME_PREFIXES:
        if token.startswith(prefix):
            token = token[len(prefix) :]
    matches = [p for p in tree.paths if p == token or p.endswith("/" + token)]
    return matches[0] if len(matches) == 1 else None


def size_of(root: Path, files: list[str]) -> int:
    """The bytes of these files."""
    return sum(len((root / f).read_bytes()) for f in files)


def groups(root: Path = ROOT) -> list[dict]:
    """The file groups, one per skill: its SKILL.md, the docs it names, and the base."""
    audited = audited_files(root)
    read = load_budget.disk_reader(root)
    docs = set(audited["docs"])
    by_name = {file_name(d): d for d in docs}
    result: dict[str, list[str]] = {}
    covered: set[str] = set()
    for skill in audited["skills"]:
        named = [
            by_name[n]
            for n in dict.fromkeys(
                re.findall(r"`(?:[^`\s]*/)?([^`\s/]+\.md)`", read(skill) or "")
            )
            if n in by_name
        ]
        result[skill.split("/")[1]] = [skill, *named]
        covered |= set(named)
    for doc in sorted(docs - covered):
        owners = [
            name
            for name, files in result.items()
            if any(file_name(doc) in (read(f) or "") for f in files[1:])
        ]
        result.setdefault(owners[0] if owners else "other", [])
        result[owners[0] if owners else "other"].append(doc)
    return [
        g
        for name, files in result.items()
        for g in split(root, name, files, audited["base"])
    ]


def split(root: Path, name: str, files: list[str], base: list[str]) -> list[dict]:
    """One group, or several over the cap; each keeps the SKILL.md and base."""
    fixed = [f for f in files if f.endswith("/SKILL.md")] + base
    chunks: list[list[str]] = [[]]
    for file in (f for f in files if f not in fixed):
        if chunks[-1] and size_of(root, chunks[-1] + fixed + [file]) > GROUP_CAP:
            chunks.append([])
        chunks[-1].append(file)
    labels = (
        [name]
        if len(chunks) == 1
        else [f"{name} ({i}/{len(chunks)})" for i in range(1, len(chunks) + 1)]
    )
    return [
        {"name": label, "files": fixed + chunk, "bytes": size_of(root, fixed + chunk)}
        for label, chunk in zip(labels, chunks, strict=True)
    ]


def fail(message: str) -> None:
    """Prints the reason to stderr and exits 2."""
    print(message, file=sys.stderr)
    sys.exit(2)


def read_findings(path: str) -> list[dict]:
    """The findings of a JSON-lines file; exits 2 on a bad line, naming it."""
    if not Path(path).is_file():
        fail(f"{path}: no such file")
    found = []
    if not Path(path).is_file():
        fail(f"{path}: no such file")
    for number, line in enumerate(
        Path(path).read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            ok = (
                item["kind"] in KINDS
                and item["places"]
                and isinstance(item["what"], str)
            )
            ok = ok and all("file" in p and "line" in p for p in item["places"])
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            fail(f"{path}:{number}: not a valid finding: {line[:80]}")
        found.append(item)
    return found


def identity(item: dict) -> tuple:
    """What makes two findings the same: kind and places."""
    return item["kind"], frozenset((p["file"], p["line"]) for p in item["places"])


def skip_identity(item: dict) -> tuple:
    """What a skipped finding matches: kind, files and text (lines move)."""
    return item["kind"], frozenset(p["file"] for p in item["places"]), item["what"]


def report(
    files: list[str], skip: str | None = None, root: Path = ROOT, run_stale: bool = True
) -> list[dict]:
    """The one list: agents' findings and `stale`, without repeats or skipped."""
    skipped = {skip_identity(i) for i in read_findings(skip)} if skip else set()
    merged: dict[tuple, dict] = {}
    for item in [i for f in files for i in read_findings(f)] + (
        stale(root) if run_stale else []
    ):
        merged.setdefault(identity(item), item)
    kept = [i for i in merged.values() if skip_identity(i) not in skipped]
    kept.sort(
        key=lambda i: (
            KINDS.index(i["kind"]),
            i["places"][0]["file"],
            i["places"][0]["line"],
        )
    )
    return [{"n": n, **item} for n, item in enumerate(kept, 1)]


def render(findings: list[dict]) -> str:
    """The numbered Markdown list: kind, each place as file:line, one sentence."""
    lines = []
    for item in findings:
        places = ", ".join(f"`{p['file']}:{p['line']}`" for p in item["places"])
        lines.append(
            f"{item['n']}. **{KIND_LABELS[item['kind']]}** ({places}): {item['what']}"
        )
    return "\n".join(lines)


def skip_list(findings: list[dict], chosen: str, previous: str | None) -> list[dict]:
    """The findings not chosen, then the older skip list, without repeats."""
    try:
        numbers = set() if chosen == "none" else {int(n) for n in chosen.split(",")}
    except ValueError:
        fail(f"--chosen: not numbers or none: {chosen}")
    unknown = numbers - {i["n"] for i in findings}
    if unknown:
        fail(f"--chosen: no such finding: {sorted(unknown)}")
    rows = [i for i in findings if i["n"] not in numbers]
    rows += read_findings(previous) if previous else []
    unique: dict[tuple, dict] = {}
    for item in rows:
        unique.setdefault(
            skip_identity(item), {k: v for k, v in item.items() if k != "n"}
        )
    return list(unique.values())


def previous_skip(repo: str) -> str:
    """The jsonl block under "לא נבחרו" of the newest audit issue; "" if none."""
    issues = gh_rest.api_list(f"repos/{repo}/issues?state=all&labels=bug")
    audits = [
        i
        for i in issues
        if "pull_request" not in i and AUDIT_LINE in (i.get("body") or "").splitlines()
    ]
    if not audits:
        return ""
    body = max(audits, key=lambda i: i["number"])["body"]
    heading = re.search(rf"^#+\s*{NOT_CHOSEN}", body, re.M)
    section = body[heading.end() :] if heading else ""
    block = SKIP_BLOCK.search(section)
    return block.group(1) if block else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="the repo (for tests)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("stale")
    sub.add_parser("groups")
    rep = sub.add_parser("report")
    rep.add_argument("files", nargs="*")
    rep.add_argument("--skip")
    rep.add_argument("--json", dest="json_out")
    skp = sub.add_parser("skip")
    skp.add_argument("findings")
    skp.add_argument("--chosen", required=True)
    skp.add_argument("--previous")
    sub.add_parser("previous")
    args = parser.parse_args(argv)
    if args.command == "stale":
        rows = stale(args.root)
    elif args.command == "groups":
        rows = groups(args.root)
    elif args.command == "report":
        rows = report(args.files, args.skip, args.root)
        if args.json_out:
            Path(args.json_out).write_text(to_lines(rows), encoding="utf-8")
        print(render(rows))
        return 0
    elif args.command == "skip":
        rows = skip_list(read_findings(args.findings), args.chosen, args.previous)
    else:
        try:
            print(previous_skip(gh_rest.current_repo()), end="")
        except SystemExit as error:
            fail(str(error.code))
        return 0
    print(to_lines(rows), end="")
    return 0


def to_lines(rows: list[dict]) -> str:
    """JSON lines, one object per line."""
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
