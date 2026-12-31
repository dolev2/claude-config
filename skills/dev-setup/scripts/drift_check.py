"""Finds what an installed repo lacks of today's pipeline, and fixes what it can.

Run from anywhere inside the repo (stdlib only, and a logged-in `gh` for the labels):

    python "$HOME/.claude/skills/dev-setup/scripts/drift_check.py"
    python "$HOME/.claude/skills/dev-setup/scripts/drift_check.py" --fix
    python "$HOME/.claude/skills/dev-setup/scripts/drift_check.py" --create-labels

A repo installed months ago keeps the labels and the copies of that day; the pipeline
moves on (S-1.87). Each gap line starts with what happens to it:

- `label <name>`      - a pipeline label the repo lacks; --fix creates it, never
                        touching a label that exists
- `file <path> ...`   - a file the pipeline puts in the repo, missing or differing
                        from its template above the "--- local ---" line; --fix
                        writes it from the template and keeps the local part, so the
                        change goes into one alignment PR
- `file .github/file_guide_check.py old copy (S-4.21)` - the repo still runs its own
                        copy of the file guide check; --fix moves it to the shared one:
                        its exceptions to .github/file_guide_patterns.txt, its step in
                        tests.yml and its command in CLAUDE.md to the shared check
- `report <what>`     - a gap no copy fixes (the spec-first order, a review app command
                        that runs on Windows only, S-4.22): said, not fixed

This file owns the pipeline's label table. dev-setup creates them with --create-labels,
and pipeline_info.py reads CORE_LABELS: the labels whose absence means "not installed".
"""

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

import spec_exempt
from gh_rest import api_list, current_repo
from gh_rest import run as gh_run
from lint_check import LOCAL_MARKERS, TEMPLATES, shared_part

# name -> (color, description). The order is the order dev-setup creates them in.
LABELS = {
    "status:explore": ("c5def5", "Claude חוקר וכותב תוכנית"),
    "status:plan-questions": ("f9d0c4", "שאלה פתוחה על התוכנית"),
    "status:ready-to-execute": ("0e8a16", 'מוכן לביצוע ע"י Claude'),
    "status:needs-repair": ("d93f0b", "חזר ל-Claude לתיקון"),
    "status:in-review": ("bfd4f2", "Claude סיים, בבדיקת דולב עד בקשת מיזוג"),
    "status:done": ("5319e7", "מוזג"),
    "status:backlog": ("ededed", "רעיון/backlog, לא בצינור"),
    "task": ("0052cc", "משימה"),
    "bug": ("d73a4a", "באג"),
    "process": ("c2e0c6", "ניהול עבודה, נהלים ויישור קו עם claude-config"),
    "costs-money": ("fbca04", "דורש הוצאה כספית; מושהה עד שדולב מאשר"),
    "paused": ("cfd3d7", "מושהה בהחלטת דולב; הסיבה בתגובה 'סיבת השהיה:'"),
    "priority:high": (
        "b60205",
        "עדיפות גבוהה: עולה לראש הסדר בספרינט, אחרי תיקון ובאג",
    ),
    "has-open-questions": ("d93f0b", "עבר לסקירה עם שאלה שלא נסגרה"),
    "needs:sprint-goal": ("fef2c0", "ה-issue בספרינט בלי שורת מטרה תקינה (S-6.2)"),
}
# A repo with these is installed; the rest were added to the pipeline later.
CORE_LABELS = list(LABELS)[:11]

# Published path in the repo -> template under ../templates.
WORKFLOW_COPIES = {
    ".github/workflows/close-out.yml": ".github/workflows/close-out.yml",
    ".github/workflows/open-questions-gate.yml": (
        ".github/workflows/open-questions-gate.yml"
    ),
    ".github/workflows/sprint-goal-guard.yml": (
        ".github/workflows/sprint-goal-guard.yml"
    ),
}
LINT_COPIES = {"ruff.toml": "ruff.toml"}
HOME_OF_TEMPLATES = "skills/dev-setup/templates"
GITATTRIBUTES = ".gitattributes"
UNION_LINE = "README.md merge=union"
TESTS_WORKFLOW = ".github/workflows/tests.yml"
SPECS = "docs/specs"
# Where a repo writes its review app section (S-4.22), and the shells only Windows has.
REVIEW_APP_DOCS = ("CLAUDE.md", ".claude/CLAUDE.md")
REVIEW_APP_HEADING = re.compile(r"^(#+)[ \t]+הרמה לסקירה[ \t]*$")
WINDOWS_ONLY_FILE = re.compile(r"\.(ps1|cmd|bat)$", re.IGNORECASE)
WINDOWS_ONLY_SHELLS = {"powershell", "powershell.exe", "cmd", "cmd.exe"}
# The file guide check is shared since S-4.21; a repo's own copy is moved to it.
OLD_GUIDE_COPY = ".github/file_guide_check.py"
GUIDE_PATTERNS = ".github/file_guide_patterns.txt"
GUIDE_ACTION = "dolev2/claude-config/skills/dev-setup/actions/file-guide-check@main"
GUIDE_COMMAND = 'python "$HOME/.claude/skills/dev-setup/scripts/file_guide_check.py"'
OLD_GUIDE_COMMAND = "python .github/file_guide_check.py"
# Where a repo writes its test commands (.claude/CLAUDE.md as in claude-config).
GUIDE_COMMAND_DOCS = ("CLAUDE.md", ".claude/CLAUDE.md", "README.md")
OLD_GUIDE_STEP = re.compile(
    r"^(?P<indent>[ \t]*)- run: python \.github/file_guide_check\.py[ \t]*$",
    re.MULTILINE,
)


def missing_labels(names: set[str]) -> list[str]:
    """The pipeline labels not in `names`, in the table's order."""
    return [name for name in LABELS if name not in names]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")


def copy_state(root: Path, path: str, template: str) -> str | None:
    """ "missing" or "differs" for a template copy; None when it matches.

    A template with a local marker is compared above it; one without is compared whole.
    """
    copy = root / path
    if not copy.exists():
        return "missing"
    expected = read_text(TEMPLATES / template)
    actual = read_text(copy)
    shared = shared_part(expected)
    if shared is not None:
        return None if shared_part(actual) == shared else "differs"
    return None if actual == expected else "differs"


def eslint_copies(root: Path) -> dict[str, str]:
    """Every eslint.config.js the repo has (lint_check.py says where one is due)."""
    return {
        str(p.relative_to(root)).replace("\\", "/"): "eslint.config.js"
        for p in root.rglob("eslint.config.js")
        if "node_modules" not in p.parts
    }


def copies(root: Path) -> dict[str, str]:
    """The template copies compared: the workflows always, lint ones when present."""
    present = {p: t for p, t in LINT_COPIES.items() if (root / p).exists()}
    # The repo that holds the templates runs its actions from itself, and its workflows
    # differ from the template on purpose (contents: read); its lint copies do not.
    workflows = {} if (root / HOME_OF_TEMPLATES).is_dir() else WORKFLOW_COPIES
    return {**workflows, **present, **eslint_copies(root)}


def file_gaps(root: Path) -> list[str]:
    """The `file` lines: template copies missing or old, and the union line."""
    gaps = []
    for path, template in copies(root).items():
        state = copy_state(root, path, template)
        if state:
            gaps.append(f"file {path} {state}")
    if (root / OLD_GUIDE_COPY).exists():
        gaps.append(f"file {OLD_GUIDE_COPY} old copy (S-4.21)")
    attributes = root / GITATTRIBUTES
    lines = read_text(attributes).split("\n") if attributes.exists() else []
    if UNION_LINE not in (line.strip() for line in lines):
        gaps.append(f"file {GITATTRIBUTES} without '{UNION_LINE}'")
    return gaps


def order_gaps(root: Path) -> list[str]:
    """The `report` lines: signs of a repo from before the spec-first order (S-1.34).

    A repo marked exempt from specs (S-1.136) lacks none; size-check is still asked.
    """
    gaps = []
    exempt = spec_exempt.repo_marked(spec_exempt.read_docs(root))
    if not exempt and not list((root / SPECS).glob("*.md")):
        gaps.append(f"report no spec in {SPECS}/ (dev-setup step 8)")
    workflow = root / TESTS_WORKFLOW
    text = read_text(workflow) if workflow.exists() else ""
    steps = ("size-check",) if exempt else ("spec-check", "size-check")
    for step in steps:
        if step not in text:
            gaps.append(f"report no {step} step in {TESTS_WORKFLOW} (dev-setup step 8)")
    return gaps


def review_app_section(root: Path) -> list[str]:
    """The lines of the "הרמה לסקירה" section of the repo's CLAUDE.md; [] when none."""
    for name in REVIEW_APP_DOCS:
        path = root / name
        if not path.exists():
            continue
        lines = read_text(path).split("\n")
        for start, line in enumerate(lines):
            match = REVIEW_APP_HEADING.match(line)
            if not match:
                continue
            level = len(match.group(1))
            section = []
            for after in lines[start + 1 :]:
                heading = re.match(r"^(#+)[ \t]", after)
                if heading and len(heading.group(1)) <= level:
                    break
                section.append(after)
            return section
    return []


def is_windows_only(command: str) -> bool:
    """True when a review app command runs only on Windows (.ps1, .cmd, powershell)."""
    words = command.split()
    if not words:
        return False
    first = words[0].lower()
    return first in WINDOWS_ONLY_SHELLS or any(
        WINDOWS_ONLY_FILE.search(word.strip("\"'")) for word in words
    )


def review_app_gaps(root: Path) -> list[str]:
    """The `report` line for a repo whose review app commands are all Windows-only.

    The commands are the lines "- פקודה...: `<command>`" of the section; one that runs
    on Linux, the one a cloud session runs, means no gap.
    """
    commands = []
    for line in review_app_section(root):
        match = re.match(r"^[-*][ \t]+פקודה[^:`]*:[ \t]*`([^`]+)`", line.strip())
        if match:
            commands.append(match.group(1).strip())
    if commands and all(is_windows_only(command) for command in commands):
        return [
            f"report review app command is Windows-only: {commands[0]} "
            "(S-4.22: open a task in the repo)"
        ]
    return []


def gaps(root: Path | None, label_names: set[str] | None) -> list[str]:
    """Every drift line; label lines only when the labels were read."""
    lines = []
    if label_names is not None:
        lines += [f"label {name}" for name in missing_labels(label_names)]
    if root:
        lines += file_gaps(root) + order_gaps(root) + review_app_gaps(root)
    return lines


def refreshed(root: Path, path: str, template: str) -> str:
    """The copy rewritten from its template, its own part below the marker kept."""
    expected = read_text(TEMPLATES / template)
    copy = root / path
    if shared_part(expected) is None or not copy.exists():
        return expected
    actual = read_text(copy).split("\n")
    for index, line in enumerate(actual):
        if line.strip() in LOCAL_MARKERS:
            return shared_part(expected) + "\n" + "\n".join(actual[index:])
    return expected


def fix_files(root: Path) -> list[str]:
    """Writes every `file` gap from its template; returns the paths written."""
    written = []
    for path, template in copies(root).items():
        if copy_state(root, path, template):
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                refreshed(root, path, template), encoding="utf-8", newline="\n"
            )
            written.append(path)
    attributes = root / GITATTRIBUTES
    text = read_text(attributes) if attributes.exists() else ""
    if UNION_LINE not in (line.strip() for line in text.split("\n")):
        prefix = text if not text or text.endswith("\n") else text + "\n"
        attributes.write_text(
            prefix + UNION_LINE + "\n", encoding="utf-8", newline="\n"
        )
        written.append(GITATTRIBUTES)
    return written


def old_guide_patterns(text: str) -> list[str] | None:
    """COVERED_BY_PATTERN below an old copy's local marker; None when not readable."""
    lines = text.split("\n")
    marker = next(
        (i for i, line in enumerate(lines) if line.strip() in LOCAL_MARKERS), None
    )
    if marker is None:
        return None
    try:
        tree = ast.parse("\n".join(lines[marker:]))
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        if any(getattr(t, "id", None) == "COVERED_BY_PATTERN" for t in targets):
            try:
                value = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError, RecursionError):
                return None
            is_list = isinstance(value, list)
            return value if is_list and all(isinstance(v, str) for v in value) else None
    return None


def move_old_guide_copy(root: Path) -> list[str]:
    """Moves a repo's own file guide check to the shared one (S-4.21).

    Returns the lines to print: what was written or removed, or a `report` line when
    the copy's exceptions cannot be read or its CI step has a shape this cannot
    rewrite; then nothing is touched, so no exception is lost and CI never runs a
    deleted file.
    """
    copy = root / OLD_GUIDE_COPY
    if not copy.exists():
        return []
    patterns = old_guide_patterns(read_text(copy))
    if patterns is None:
        return [f"report {OLD_GUIDE_COPY}: exceptions not read"]
    workflow = root / TESTS_WORKFLOW
    old_step = read_text(workflow) if workflow.exists() else ""
    new_step = OLD_GUIDE_STEP.sub(rf"\g<indent>- uses: {GUIDE_ACTION}", old_step)
    if "file_guide_check.py" in new_step:
        return [f"report {TESTS_WORKFLOW}: file guide step not moved, copy kept"]
    lines = []
    if patterns:
        lines.append(write_guide_patterns(root, patterns))
    copy.unlink()
    lines.append(f"removed {OLD_GUIDE_COPY}")
    if new_step != old_step:
        workflow.write_text(new_step, encoding="utf-8", newline="\n")
        lines.append(f"wrote {TESTS_WORKFLOW}")
    for doc in GUIDE_COMMAND_DOCS:
        path = root / doc
        if path.exists() and OLD_GUIDE_COMMAND in read_text(path):
            text = read_text(path).replace(OLD_GUIDE_COMMAND, GUIDE_COMMAND)
            path.write_text(text, encoding="utf-8", newline="\n")
            lines.append(f"wrote {doc}")
    return lines


def write_guide_patterns(root: Path, patterns: list[str]) -> str:
    """Writes the patterns file, keeping a file already there and adding to it."""
    path = root / GUIDE_PATTERNS
    text = (
        read_text(path)
        if path.exists()
        else (
            "# Files the file guides cover by a sentence, not by name.\n"
            "# Read by the shared file guide check, one glob pattern per line.\n"
        )
    )
    if text and not text.endswith("\n"):
        text += "\n"
    have = {line.strip() for line in text.split("\n")}
    text += "".join(f"{pattern}\n" for pattern in patterns if pattern not in have)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return f"wrote {GUIDE_PATTERNS}"


def create_labels(repo: str, names: list[str]) -> list[str]:
    """Creates each label from the table; returns the lines of those that failed."""
    failed = []
    for name in names:
        color, description = LABELS[name]
        code, _, err = gh_run(
            "gh", "api", "-X", "POST", f"repos/{repo}/labels",
            "-f", f"name={name}", "-f", f"color={color}",
            "-f", f"description={description}",
        )  # fmt: skip
        if code != 0:
            failed.append(f"FAILED {name}: {err.strip()}")
    return failed


def label_names(repo: str) -> set[str] | None:
    try:
        return {label["name"] for label in api_list(f"repos/{repo}/labels")}
    except SystemExit:
        return None


def repo_root() -> Path | None:
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return Path(top.stdout.strip()) if top.returncode == 0 else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", help="owner/name; defaults to the current repo")
    parser.add_argument(
        "--fix", action="store_true", help="create the labels and write the files"
    )
    parser.add_argument(
        "--create-labels",
        action="store_true",
        help="create only the missing labels (dev-setup, step 2)",
    )
    args = parser.parse_args(argv)
    repo = args.repo or current_repo()
    root = repo_root()
    names = label_names(repo)
    if names is None:
        print("report labels not read")

    if args.fix or args.create_labels:
        missing = missing_labels(names) if names is not None else []
        for line in create_labels(repo, missing):
            print(line)
        for name in missing:
            print(f"created label {name}")
        if args.fix and root:
            for path in fix_files(root):
                print(f"wrote {path}")
            for line in move_old_guide_copy(root):
                print(line)
        if args.create_labels:
            return 0
        names = label_names(repo)

    for line in gaps(root, names):
        print(line)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
