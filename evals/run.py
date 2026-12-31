"""Run the skill evals: fixed scenarios that catch a SKILL.md change breaking a rule.

Builds a temporary plugin (a copy of skills/, a plugin.json and the cases), puts the
fake gh first on PATH, and runs `claude plugin eval` on it, one run per case and
one per model group (S-1.106). Which cases run follows the files changed against
origin/main (S-1.81): a covered skill runs
its own tag, a changed case runs itself, a change in skills/dev-setup/reference/ or in
the runner (anything in evals/ but the cases, the guide and the runner's tests, and
doc_map.json too) runs them all. A change in skills/dev-setup/reference/ runs the skills
doc_map.json lists for that document; a document it does not list runs them all
(S-1.93). --case runs the named cases whatever the diff. Only the chosen cases are
copied into the plugin. Linux and cloud only: Bash in a case needs the sandbox
(bubblewrap and socat).
The decision: docs/decisions/183-skill-evals.md.

Exit codes: 0 every chosen case ran and passed (or nothing to run), 1 a case failed,
2 not run (missing tools, a work folder the sandbox cannot reach), or a chosen case did
not run (the cost ceiling stopped the run, or skipped a paid grader in it).
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "skills/dev-setup/scripts")
)

import models  # noqa: E402  (the table of reference/models.md, S-1.104)
import params  # noqa: E402  (reference/params.md, S-1.112)
from summary import (  # noqa: E402
    any_stopped_at_limit,
    skill_of,
    summarize,
)

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
SKILLS = (
    "dev-ship",
    "dev-code",
    "dev-plan",
    "dev-issue",
    "dev-next",
    "dev-merge-review",
    "dev-setup",
    "dev-spec",
    "dev-sprint-plan",
    "dev-orchestrate",
)
# What in skills/ selects a skill's cases when it is not the whole skills/<skill>/
# folder: dev-setup's folder is also the pipeline's shared home (scripts, actions,
# templates), so only its SKILL.md, the text the cases test, selects them (S-1.125).
SKILL_PATHS = {"dev-setup": ("skills/dev-setup/SKILL.md",)}
REFERENCE_DIR = "skills/dev-setup/reference/"
# Pipeline document -> the covered skills that read it (S-1.93). An empty list: no skill
# reads it, so a change in it runs nothing. A document not in it runs every skill.
DOC_MAP = EVALS / "doc_map.json"
# How many cases `claude plugin eval` runs at once in one run (-j, 1 to 8). 1 until the
# end-of-sprint measurement of S-1.93 sets it (reference/tests.md).
CONCURRENCY = 1
CASES_DIR = "evals/cases/"
HOLDOUT_DIR = "evals/holdout/"
# What in evals/ no case reads: the guide, the runner's tests and what only they use.
NO_RUN = ("evals/README.md", "evals/conftest.py", "evals/graders.py")
TOOLS = ("claude", "bwrap", "socat", "jq", "git")
HOME_COPY = ("CLAUDE.md", "rules", "skills", "docs")
PLUGIN_NAME = "skill-evals"
# The cases of this skill run against the fake session tools (S-2.32), served by an MCP
# server the plugin carries; no other case gets it, so their tools stay as they were.
SESSIONS_SERVER = "claude-code-remote"
SESSIONS_CASE_PREFIX = "dev-orchestrate"
# The tools carry the plugin's name; a bare `mcp__*` is refused as a grant.
SESSIONS_TOOLS = f"mcp__plugin_{PLUGIN_NAME}_{SESSIONS_SERVER}__*"
DEFAULT_CEILING_USD = params.require("evals-ceiling")
RUNS = 1
# The row of reference/models.md a skill's cases run on (S-1.106). A skill with no
# entry has no row and runs on the session's model. dev-code's review agent runs on
# CODE_REVIEW_ROW inside the case, as it does in a real session.
SKILL_ROWS = {
    "dev-ship": "merge",
    "dev-code": "code",
    "dev-plan": "plan",
    "dev-next": "next",
    "dev-merge-review": "merge-review",
    "dev-spec": "spec",
    "dev-orchestrate": "orchestrate",
}
CODE_REVIEW_ROW = "code-review"
# A case runs in $HOME/cwd, so the worktree that git-flow.md puts in
# "<parent of repo>/worktrees" lands in $HOME/worktrees, outside the folder the file
# tools may write in. The skill is not changed for the evals (S-1.68): this grant
# opens that one folder to the file tools, and nothing else.
WORKTREE_GRANTS = tuple(f"{tool}(~/worktrees/**)" for tool in ("Read", "Write", "Edit"))


class BaseMissingError(Exception):
    """The base to diff against does not exist here (no fetch, or a shallow clone)."""


def changed_files(base: str) -> list[str]:
    """Files changed against base, committed or not; raises when base is unknown.

    Both sides of a rename count, and a path may hold spaces (-z, as size_check.py).
    """
    diff = subprocess.run(
        ["git", "-C", str(ROOT), "diff", "--name-status", "-M", "-z", f"{base}...HEAD"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if diff.returncode:
        raise BaseMissingError(base)
    status = subprocess.run(
        ["git", "-C", str(ROOT), "status", "--porcelain", "-z"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    ).stdout
    return sorted(set(diff_paths(diff.stdout)) | set(status_paths(status)))


def diff_paths(output: str) -> list[str]:
    """The paths of `git diff --name-status -z`: one per entry, two for a rename."""
    fields = output.split("\0")
    paths, index = [], 0
    while index < len(fields) and fields[index]:
        width = 2 if fields[index][0] in "RC" else 1
        paths += fields[index + 1 : index + 1 + width]
        index += 1 + width
    return paths


def status_paths(output: str) -> list[str]:
    """The paths of `git status --porcelain -z`: a rename's source follows it alone."""
    entries = output.split("\0")
    paths, index = [], 0
    while index < len(entries) and entries[index]:
        entry = entries[index]
        paths.append(entry[3:])
        index += 1
        if "R" in entry[:2] or "C" in entry[:2]:
            paths.append(entries[index])
            index += 1
    return paths


class Selection(NamedTuple):
    """What a diff runs: every case of these skills, plus these case folders."""

    tags: list[str]
    cases: list[str]
    reason: str  # why nothing runs, when both are empty
    why: dict[str, str] = {}  # the file that chose each skill (S-1.93)


def is_tool_side(path: str) -> bool:
    """A file in evals/ that no case reads: the guide and the runner's own tests."""
    if path.startswith(NO_RUN):
        return True
    return "/" not in path[len("evals/") :] and Path(path).name.startswith("test_")


def case_folder(path: str) -> str | None:
    """The case folder a path in evals/cases/ belongs to; None for a file at its top."""
    rest = path[len(CASES_DIR) :]
    return rest.split("/")[0] if "/" in rest else None


def load_doc_map() -> dict[str, list[str]]:
    """The pipeline documents and the skills that read each (evals/doc_map.json)."""
    return json.loads(DOC_MAP.read_text(encoding="utf-8"))


def selection_for(files: list[str]) -> Selection:
    """The cases these changed files run (S-1.81, S-1.93), and why none when empty."""
    evals_files = [f for f in files if f.startswith("evals/")]
    holdout = [f for f in evals_files if f.startswith(HOLDOUT_DIR)]
    in_cases = [f for f in evals_files if f.startswith(CASES_DIR)]
    # A file at the top of cases/ is no case's own: it may be shared, so all run.
    runner = [
        f
        for f in evals_files
        if f not in holdout
        and not is_tool_side(f)
        and not (f in in_cases and case_folder(f))
    ]
    if runner:
        return Selection(list(SKILLS), [], "", {s: runner[0] for s in SKILLS})
    docs = [f for f in files if f.startswith(REFERENCE_DIR)]
    doc_map = load_doc_map() if docs else {}
    unmapped = [f for f in docs if f[len(REFERENCE_DIR) :] not in doc_map]
    if unmapped:
        return Selection(list(SKILLS), [], "", {s: unmapped[0] for s in SKILLS})
    why: dict[str, str] = {}
    for doc in docs:
        for skill in doc_map[doc[len(REFERENCE_DIR) :]]:
            why.setdefault(skill, doc)
    for skill in SKILLS:
        own = SKILL_PATHS.get(skill, (f"skills/{skill}/",))
        changed = [f for f in files if f.startswith(own)]
        if changed:
            why[skill] = changed[0]
    tags = [s for s in SKILLS if s in why]
    cases = sorted({case_folder(f) for f in in_cases})
    if tags or cases:
        return Selection(tags, cases, "", why)
    if docs:
        reason = "השינוי נוגע רק במסמכי צינור שאף סקיל מכוסה לא קורא"
    elif holdout and len(holdout) == len(evals_files):
        reason = "השינוי נוגע רק בסט השמור, שרץ ב---holdout"
    elif holdout:
        reason = "השינוי נוגע רק במדריך, בבדיקות של כלי ההרצה ובסט השמור"
    elif evals_files:
        reason = "השינוי נוגע רק במדריך ובבדיקות של כלי ההרצה"
    else:
        reason = "אין סקיל מכוסה בשינוי"
    return Selection([], [], reason)


def missing_tools() -> list[str]:
    """What the run needs that is not on PATH."""
    return [tool for tool in TOOLS if not shutil.which(tool)]


def unreachable(folder: Path) -> str | None:
    """Why the sandbox cannot use a work folder here, or None.

    The sandbox denies writes under /tmp and every read under the real HOME, and the
    run's temporary home lives under TMPDIR, so the work folder must be outside both.
    """
    resolved = folder.resolve()
    home = Path.home().resolve()
    for blocked in (Path("/tmp"), Path("/var/tmp"), home):
        if resolved == blocked or blocked in resolved.parents:
            return f"{resolved} is under {blocked}, which the eval sandbox blocks"
    return None


def new_run_dir(work_dir: Path) -> Path:
    """A results folder of this run's own under work_dir, named by the start time.

    The mkdir without exist_ok is the lock: two runs that start in the same second
    cannot both get one name, so the second takes the next free suffix (-2, -3, ...).
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    name = time.strftime("run-%Y%m%d-%H%M%S")
    suffix = 1
    while True:
        folder = work_dir / (name if suffix == 1 else f"{name}-{suffix}")
        try:
            folder.mkdir()
        except FileExistsError:
            suffix += 1
        else:
            return folder


def copy_repo_folder(
    root: Path, name: str, target: Path, skip: tuple[str, ...] = ()
) -> None:
    """Copy root/name to target, only the files git does not ignore, and not skip.

    A local folder git ignores (like skills/synced/ on Dolev's computer) has no place
    in the plugin, and its long paths break the copy on Windows. skip names files to
    leave out wherever they are, by file name.
    """
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others"]
        + ["--exclude-standard", "--", name],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    for relative in filter(None, listed.stdout.split("\0")):
        source = root / relative
        # Tracked but deleted in the working tree, or not a regular file (a submodule).
        if not source.is_file() or source.name in skip:
            continue
        destination = target / Path(relative).relative_to(name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def build_plugin(work: Path, holdout: bool, folders: list[str] | None = None) -> Path:
    """The temporary plugin: skills, plugin.json, the cases, and a ~/.claude copy.

    One level below work: the sandbox denies reads in the plugin's parent folder, and
    the fake gh in work/fake must stay readable. folders: the case folders to copy
    (None: all of them), so only the chosen cases are in the plugin.
    """
    plugin = work / "plugin" / PLUGIN_NAME
    copy_repo_folder(ROOT, "skills", plugin / "skills")
    manifest = plugin / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps({"name": PLUGIN_NAME, "version": "0.0.0", "description": "evals"}),
        encoding="utf-8",
    )
    cases = EVALS / ("holdout" if holdout else "cases")
    chosen = None if folders is None else set(folders)
    shutil.copytree(
        cases,
        plugin / "evals",
        ignore=lambda folder, names: (
            [n for n in names if n not in chosen]
            if chosen is not None and Path(folder) == cases
            else []
        ),
    )
    if folders is None or any(f.startswith(SESSIONS_CASE_PREFIX) for f in folders):
        install_fake_sessions(plugin)
    shutil.copy(EVALS / "scaffold.sh", plugin / "evals" / "scaffold.sh")
    shutil.copytree(EVALS / "fixture", plugin / "evals" / "fixture")
    for name in HOME_COPY:
        source = ROOT / name
        target = plugin / "claude-home" / name
        if source.is_dir():
            # The skills are the plugin's: a SKILL.md here too would register each
            # skill a second time, as a user skill, which a real session never loads
            # (S-1.81). The rest stays for the $HOME/.claude/skills/... paths.
            skip = ("SKILL.md",) if name == "skills" else ()
            copy_repo_folder(ROOT, name, target, skip)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
    return plugin


def install_fake_sessions(plugin: Path) -> None:
    """The fake session tools as an MCP server of the plugin (fake_sessions.py).

    A plugin's server gets the plugin's name as a prefix, so its tools are
    `mcp__plugin_skill-evals_claude-code-remote__*`, and each case says so (S-2.32).
    """
    (plugin / "mcp").mkdir()
    shutil.copy(EVALS / "fake_sessions.py", plugin / "mcp" / "fake_sessions.py")
    server = {
        "command": sys.executable,
        "args": ["${CLAUDE_PLUGIN_ROOT}/mcp/fake_sessions.py"],
    }
    (plugin / ".mcp.json").write_text(
        json.dumps({"mcpServers": {SESSIONS_SERVER: server}}), encoding="utf-8"
    )


def install_fake_gh(work: Path) -> Path:
    """The fake gh and its modules in work/fake; returns the folder to put on PATH."""
    fake = work / "fake"
    (fake / "bin").mkdir(parents=True)
    for name in (
        "fake_gh.py",
        "fake_gh_rest.py",
        "fake_gh_state.py",
        "fake_gh_graphql.py",
    ):
        shutil.copy(EVALS / name, fake / name)
    gh = fake / "bin" / "gh"
    shutil.copy(EVALS / "bin" / "gh", gh)
    gh.chmod(0o755)
    return fake / "bin"


def case_header(case_yaml: Path) -> tuple[str, list[str]]:
    """A case's name and tags, read from the top level of its case.yaml.

    Tags in either YAML list form: inline ([a, b]) or one "- a" line each.
    """
    text = case_yaml.read_text(encoding="utf-8")
    name = re.search(r"^name:\s*(\S+)", text, re.M)
    inline = re.search(r"^tags:\s*\[([^\]]*)\]", text, re.M)
    block = re.search(r"^tags:\s*\n((?:\s+-\s*\S.*\n?)+)", text, re.M)
    if inline:
        raw = inline.group(1).split(",")
    elif block:
        raw = [line.strip()[1:] for line in block.group(1).splitlines()]
    else:
        raw = []
    tags = [t.strip().strip("\"'") for t in raw]
    case_name = name.group(1).strip("\"'") if name else case_yaml.parent.name
    return case_name, [t for t in tags if t]


def case_folders(cases: Path, selection: Selection) -> list[str]:
    """The case folders a selection runs: those of its skills, and its own cases."""
    folders = []
    for case_yaml in sorted(cases.glob("*/case.yaml")):
        _, case_tags = case_header(case_yaml)
        folder = case_yaml.parent.name
        if folder in selection.cases or set(selection.tags) & set(case_tags):
            folders.append(folder)
    return folders


def selected_cases(cases: Path, tags: list[str], case_glob: str | None) -> list[str]:
    """The names of the cases the run asked for: by tag (none: all) and by glob."""
    names = []
    for case_yaml in sorted(cases.glob("*/case.yaml")):
        name, case_tags = case_header(case_yaml)
        if tags and not set(tags) & set(case_tags):
            continue
        # The same * and ? glob `claude plugin eval --case` takes (reference/tests.md).
        if case_glob and not fnmatch.fnmatchcase(name, case_glob):
            continue
        names.append(name)
    return names


class Group(NamedTuple):
    """The cases that run on one model and effort: one `claude plugin eval` run."""

    model: str | None  # None: the session's model
    effort: str | None
    folders: list[str]
    skills: list[str]
    table_model: str | None  # what the table gives these cases, when overridden


def chosen_reasons(
    names: list[str], selection: Selection, cases_dir: Path
) -> list[str]:
    """One line per skill that runs: how many cases, and what chose it (S-1.93)."""
    by_folder = {
        case_header(y)[0]: y.parent.name for y in cases_dir.glob("*/case.yaml")
    }
    lines: dict[str, list[str]] = {}
    for name in names:
        lines.setdefault(skill_of(name, SKILLS), []).append(name)
    out = []
    for skill, skill_names in lines.items():
        why = selection.why.get(skill)
        if not why:
            own = [by_folder.get(n, n) for n in skill_names]
            why = "התרחיש שהשתנה: " + ", ".join(f for f in own if f in selection.cases)
        out.append(f"נבחר {skill}: {len(skill_names)} תרחישים, לפי {why}")
    return out


def table_row(skill: str) -> dict | None:
    """The row of the models table a skill's cases run on, or None for no row."""
    key = SKILL_ROWS.get(skill)
    return models.row(key) if key else None


def group_cases(
    cases_dir: Path, folders: list[str] | None, override: str | None
) -> list[Group]:
    """Group the case folders by the model and effort they run on (S-1.106).

    The table decides per skill; override (--model) takes every case to that model and
    keeps the table's model in the group, so the report can say it is not the table's.
    """
    groups: dict[tuple, Group] = {}
    for case_yaml in sorted(cases_dir.glob("*/case.yaml")):
        folder = case_yaml.parent.name
        if folders is not None and folder not in folders:
            continue
        name, _ = case_header(case_yaml)
        skill = skill_of(name, SKILLS)
        row = table_row(skill)
        table_model = row["model"] if row else None
        model = override or table_model
        key = (model, row["effort"] if row else None, table_model)
        group = groups.get(key) or Group(key[0], key[1], [], [], table_model)
        group.folders.append(folder)
        if skill not in group.skills:
            group.skills.append(skill)
        groups[key] = group
    return list(groups.values())


def group_note(group: Group, override: str | None) -> str:
    """The report line that names a group's model, and whether it is the table's."""
    where = group.model or "המודל של הסשן"
    effort = f", מאמץ {group.effort}" if group.effort else ""
    note = f"מודל התרחישים ({', '.join(group.skills)}): {where}{effort}"
    if override and group.table_model and override != group.table_model:
        note += f". לא המודל של הטבלה: הטבלה נותנת {group.table_model}"
    elif override and not group.table_model:
        note += " (בקשה מפורשת)"
    if "dev-code" in group.skills:
        review = models.row(CODE_REVIEW_ROW)
        note += f". הסוקר שבתוכו: {review['model']}, מאמץ {review['effort']}"
    return note


def eval_command(
    plugin: Path,
    args: argparse.Namespace,
    model: str | None = None,
    ceiling: float | None = None,
) -> list[str]:
    """The `claude plugin eval` command line; the plugin holds only the chosen cases."""
    command = [
        "claude",
        "plugin",
        "eval",
        str(plugin),
        "--ablation",
        "none",
        "--scaffold",
        "--trust-plugin",
        "--runs",
        str(RUNS),
        "--no-publish",
        "--keep-temp",
        "--max-cost-usd",
        str(args.max_cost_usd if ceiling is None else ceiling),
        "--json",
        str(plugin.parent.parent / "result.json"),
    ]
    if model:
        command += ["--model", model]
    command += ["--allow-tools", "Bash", "Write", "Edit", *WORKTREE_GRANTS]
    if (plugin / ".mcp.json").exists():
        command += ["--allow-real-servers", "--allow-tools", SESSIONS_TOOLS]
    command += ["--concurrency", str(args.concurrency)]
    if args.case:
        command += ["--case", args.case]
    return command


def eval_env(
    fake_bin: Path, work: Path, effort: str | None = None, cloud: bool = False
) -> dict[str, str]:
    """The environment: fake gh first, TMPDIR outside /tmp, and not a cloud session.

    effort: the table's effort, given as CLAUDE_CODE_EFFORT_LEVEL, since `claude plugin
    eval` has no effort flag (S-1.106).

    Without CLAUDE_CODE_REMOTE the skills use the plain gh forms, as on Dolev's machine.
    cloud: the orchestrator's cases (S-2.32) run as a cloud session, the one place it
    runs with session tools it opens children with; on the desktop it takes its local
    mode, which is another skill path.
    """
    env = dict(os.environ)
    env.pop("CLAUDE_CODE_REMOTE", None)
    if cloud:
        env["CLAUDE_CODE_REMOTE"] = "true"
    env["PATH"] = f"{fake_bin}{os.pathsep}{env.get('PATH', '')}"
    # Short: the sandbox's sockets live under TMPDIR, and a socket path is capped at
    # about 100 characters.
    tmp = work.parent / "tmp"
    tmp.mkdir(exist_ok=True)
    env["TMPDIR"] = str(tmp)
    if effort:
        env["CLAUDE_CODE_EFFORT_LEVEL"] = effort
    return env


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="every case, any diff")
    parser.add_argument("--holdout", action="store_true", help="the held-out set")
    parser.add_argument("--dry-run", action="store_true", help="print, do not run")
    parser.add_argument(
        "--model", help="one model for every case, instead of the table's (S-1.106)"
    )
    parser.add_argument("--case", help="only the cases whose name matches this glob")
    parser.add_argument(
        "--concurrency",
        type=int,
        choices=range(1, 9),
        default=CONCURRENCY,
        help="cases run at once in each run, 1 to 8 (S-1.93)",
    )
    parser.add_argument(
        "--max-cost-usd", type=float, default=DEFAULT_CEILING_USD, help="cost ceiling"
    )
    parser.add_argument(
        "--base", default="origin/main", help="what the diff is against"
    )
    parser.add_argument(
        "--work-dir", type=Path, default=EVALS / "results", help="where runs go"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Pick the cases, run them, and print one line per skill."""
    args = parse_args(argv)
    try:
        # --case names its cases, so the diff does not choose them (S-1.93).
        if args.all or args.holdout or args.case:
            why = "--all" if args.all else "--holdout" if args.holdout else "הבקשה בשמו"
            selection = Selection(list(SKILLS), [], "", {s: why for s in SKILLS})
        else:
            selection = selection_for(changed_files(args.base))
    except BaseMissingError:
        print(f"לא הורץ: אין {args.base} להשוואה. הריצו git fetch, או --all.")
        return 2
    folders = None if args.holdout else case_folders(EVALS / "cases", selection)
    if folders == []:
        reason = selection.reason or "התרחישים שהשינוי נוגע בהם נמחקו"
        print(f"{reason}: התרחישים לא הורצו.")
        return 0
    missing = missing_tools()
    if missing:
        print(
            f"לא הורץ: חסר {', '.join(missing)} (apt-get install -y bubblewrap socat)."
        )
        return 2
    blocked = unreachable(args.work_dir)
    if blocked:
        print(f"לא הורץ: {blocked}. הריצו מ-clone מחוץ ל-HOME ול-/tmp.")
        return 2
    work = new_run_dir(args.work_dir)
    cases_dir = EVALS / ("holdout" if args.holdout else "cases")
    groups = group_cases(cases_dir, folders, args.model)
    fake_bin = install_fake_gh(work)
    plans = []  # (group, plugin, the cases it runs)
    for index, group in enumerate(groups):
        plugin = build_plugin(work / f"g{index}", args.holdout, group.folders)
        names = selected_cases(plugin / "evals", [], args.case)
        if names:
            plans.append((group, plugin, names))
    if not plans:
        print(f"אין תרחיש שנבחר ומתאים ל---case {args.case}: התרחישים לא הורצו.")
        shutil.rmtree(work)
        return 0
    chosen = [name for _, _, names in plans for name in names]
    why_lines = chosen_reasons(chosen, selection, cases_dir)
    if args.dry_run:
        for group, plugin, _ in plans:
            print(" ".join(eval_command(plugin, args, group.model)))
            print(group_note(group, args.model))
        print("\n".join(why_lines))
        print(f"תרחישים: {', '.join(chosen)}")
        shutil.rmtree(work)
        return 0
    print("\n".join(why_lines))
    print(
        f"מריץ: {', '.join(chosen)}{' (הסט השמור)' if args.holdout else ''}",
        flush=True,
    )
    codes, spent, skipped = [], 0.0, []
    for group, plugin, names in plans:
        left = args.max_cost_usd - spent
        if left <= 0:
            skipped += names  # the ceiling is used up: no group runs on "0 left"
            continue
        print(group_note(group, args.model), flush=True)
        command = eval_command(plugin, args, group.model, left)
        run_dir = plugin.parent.parent
        env = eval_env(fake_bin, work, group.effort, (plugin / ".mcp.json").exists())
        code = subprocess.run(command, env=env, check=False).returncode
        result = run_dir / "result.json"
        if not result.exists():
            print(f"לא הורץ: claude plugin eval יצא ב-{code} בלי תוצאה.")
            codes.append(2)
            skipped += names
            continue
        report = json.loads(result.read_text(encoding="utf-8"))
        spent += report.get("costUsd") or 0
        lines, failed, incomplete = summarize(report, SKILLS, plugin, names)
        print("\n".join(lines))
        print(f"הדוח המלא: {result}")
        codes.append(group_exit(code, report, failed, incomplete))
    if skipped:
        print(f"לא רצו (תקרת העלות או אין תוצאה): {', '.join(skipped)}.")
        codes.append(2)
    return 1 if 1 in codes else (2 if 2 in codes else 0)


def group_exit(code: int, report: dict, failed: bool, incomplete: bool) -> int:
    """The exit code of one model group's run: the rules of this module's docstring."""
    if failed:
        return 1
    if incomplete:
        return 2
    if any_stopped_at_limit(report):
        return 0
    return 2 if code == 2 else (1 if code else 0)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
