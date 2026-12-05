"""Finishes a rebase whose only conflicts are in a spec's table of contents (S-4.23).

Runs in the repo after `git rebase` stopped on a conflict. The table of contents of a
spec file is never written by hand: `spec_check.py --toc` writes it from the headings
(spec_toc.py). So a conflict only inside it holds no decision, and rewriting it from the
merged file is right for both sides.

At each stop: the rule holds only when every unmerged file is a spec file
(docs/specs/*.md but README.md) and every conflict block in it lies wholly between
`<!-- toc -->` and `<!-- /toc -->`. Then each block takes the default branch's side
(in a rebase, the first one, "ours"), `spec_check.py --toc` rewrites the table, and
`spec_check.py --no-issues` must pass before `git rebase --continue`. A rebase of
several commits repeats this at each stop.

Exit codes:
    0  the rebase finished; one line says how many commits were resolved this way.
    1  the rule does not hold (a conflict outside the table, another file, or no
       rebase stopped on a conflict): the whole rebase is aborted, and the
       conflicting files are printed. The usual stop of a conflict follows.
    2  the spec check failed after the rewrite: the rebase is aborted, and the
       check's output is printed.

Usage:
    toc_rebase.py [--root DIR] [--repo owner/name]
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from spec_check import SPECS_DIR, is_spec
from spec_toc import END, START

SPEC_CHECK = Path(__file__).resolve().parent / "spec_check.py"
OURS, BASE, SPLIT, THEIRS = "<<<<<<< ", "|||||||", "=======", ">>>>>>> "


class BlocksError(ValueError):
    """The conflict blocks of a file cannot be read as whole blocks."""


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Run git in `root`, never opening an editor; `check` raises on a failure."""
    env = {**os.environ, "GIT_EDITOR": "true"}
    done = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, encoding="utf-8", env=env
    )
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done


def is_spec_path(path: str) -> bool:
    """A spec file: directly in docs/specs/, a .md that is not README.md."""
    folder, _, name = path.rpartition("/")
    return folder == SPECS_DIR and is_spec(name)


def conflict_blocks(lines: list[str]) -> list[tuple[int, int]]:
    """(first, last) line indexes of each conflict block, markers included."""
    blocks, start = [], None
    for index, line in enumerate(lines):
        if line.startswith(OURS):
            if start is not None:
                raise BlocksError("a conflict block opens inside another")
            start = index
        elif line.startswith(THEIRS):
            if start is None:
                raise BlocksError("a conflict block closes without opening")
            blocks.append((start, index))
            start = None
    if start is not None:
        raise BlocksError("a conflict block never closes")
    return blocks


def only_in_toc(text: str) -> bool:
    """Every conflict block of `text` lies wholly inside its table of contents.

    The markers themselves must stand outside every block, once each: a block that
    crosses a marker is a conflict outside the table too.
    """
    lines = text.splitlines()
    try:
        blocks = conflict_blocks(lines)
    except BlocksError:
        return False
    if not blocks:
        return False
    inside = {i for first, last in blocks for i in range(first, last + 1)}
    starts = [i for i, line in enumerate(lines) if line.strip() == START]
    ends = [i for i, line in enumerate(lines) if line.strip() == END]
    if len(starts) != 1 or len(ends) != 1 or starts[0] in inside or ends[0] in inside:
        return False
    return all(starts[0] < first and last < ends[0] for first, last in blocks)


def take_ours(text: str) -> str:
    """`text` with each conflict block replaced by its first side ("ours")."""
    kept, side = [], None
    for line in text.splitlines(keepends=True):
        if line.startswith(OURS):
            side = "ours"
        elif side and (line.startswith(BASE) or line.startswith(SPLIT)):
            side = "other"
        elif side and line.startswith(THEIRS):
            side = None
        elif side != "other":
            kept.append(line)
    return "".join(kept)


def unmerged(root: Path) -> list[str]:
    """The paths git still marks unmerged."""
    listed = git(root, "diff", "--name-only", "--diff-filter=U", "-z").stdout
    return [path for path in listed.split("\0") if path]


def in_rebase(root: Path) -> bool:
    """A rebase is stopped in `root`."""
    git_dir = Path(git(root, "rev-parse", "--absolute-git-dir").stdout.strip())
    return (git_dir / "rebase-merge").is_dir() or (git_dir / "rebase-apply").is_dir()


def applies(root: Path, paths: list[str]) -> bool:
    """The rule holds: every path is a spec file whose conflicts are all in its TOC."""
    return bool(paths) and all(
        is_spec_path(path) and only_in_toc((root / path).read_text(encoding="utf-8"))
        for path in paths
    )


def spec_check(root: Path, repo: str | None, *args: str) -> subprocess.CompletedProcess:
    """Run the spec_check.py next to this script on `root`."""
    extra = ["--repo", repo] if repo else []
    return subprocess.run(
        [sys.executable, str(SPEC_CHECK), "--root", str(root), *extra, *args],
        capture_output=True,
        encoding="utf-8",
    )


def abort(root: Path, message: str, code: int) -> int:
    """Abort the whole rebase, print why, and return `code`."""
    git(root, "rebase", "--abort", check=False)
    print(message)
    return code


def resolve(root: Path, repo: str | None) -> int:
    """Resolve each stop of the rebase in `root`; the exit code of the module."""
    resolved = 0
    while in_rebase(root):
        paths = unmerged(root)
        if not applies(root, paths):
            listed = "\n".join(paths) or "(no unmerged file)"
            return abort(
                root, f"conflict outside a spec's table of contents:\n{listed}", 1
            )
        for path in paths:
            file = root / path
            file.write_text(take_ours(file.read_text(encoding="utf-8")), "utf-8")
        written = spec_check(root, repo, "--toc")
        checked = spec_check(root, repo, "--no-issues")
        if written.returncode or checked.returncode:
            output = "\n".join(
                part.strip()
                for part in (
                    written.stdout,
                    written.stderr,
                    checked.stdout,
                    checked.stderr,
                )
                if part.strip()
            )
            return abort(root, f"spec check failed after the rewrite:\n{output}", 2)
        git(root, "add", "--", *paths)
        # --toc may rewrite another spec file's TOC too; an unstaged change would stop
        # `rebase --continue`.
        git(root, "add", "-u", "--", SPECS_DIR)
        resolved += 1
        done = git(root, "rebase", "--continue", check=False)
        if done.returncode and not unmerged(root):
            return abort(root, f"rebase --continue failed:\n{done.stderr.strip()}", 1)
    commits = "1 commit" if resolved == 1 else f"{resolved} commits"
    print(
        f"rebase finished: {commits} had a conflict only in a spec's "
        "table of contents, rewritten from the headings"
    )
    return 0


def top_level(given: str) -> Path | None:
    """The root of the repo that holds `given`; git prints paths relative to it."""
    done = git(Path(given), "rev-parse", "--show-toplevel", check=False)
    return Path(done.stdout.strip()) if done.returncode == 0 else None


def main(argv: list[str] | None = None) -> int:
    """Parse the arguments and resolve the rebase in --root."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="the repo root (default: .)")
    parser.add_argument("--repo", help="owner/name (default: the origin remote)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = top_level(args.root)
    if root is None or not in_rebase(root):
        print("no rebase is stopped here")
        return 1
    try:
        return resolve(root, args.repo)
    except (RuntimeError, OSError) as err:
        # A git step or a missing file (a rename or a delete in the conflict) must not
        # leave the rebase stopped: exit 1 promises it was aborted.
        return abort(root, f"conflict not resolved: {err}", 1)


if __name__ == "__main__":
    sys.exit(main())
