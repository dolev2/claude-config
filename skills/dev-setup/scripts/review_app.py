"""Keeps one review-app record per branch, and stops only that branch's app (S-4.24).

Run from inside the repo with Python 3.11+ (stdlib only), on Windows, Linux or macOS:

    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/review_app.py" clean            # drop the records of apps that are gone
    python "$S/review_app.py" register --worktree <path> --url <url> \
        --ports <port>... --pids <pid>... [--env-files <path>...]
    python "$S/review_app.py" stop <branch>    # stop that branch's app, and only it

The records are `<git common dir>/review-apps/<branch>.json`, so every worktree sees
them and two sessions never write the same file. A record is live while one of its
processes is still the one that was registered: the same PID and the same start time.
`review-app.json`, the single file of older installs, is read as one more record.
The script never starts an app, and never prints what a secret file holds.

Exit codes: 0 done (also `stop` with no record), 1 a process or a record could not be
cleared, 2 bad input, 3 `register` got a PID of another branch's live app.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import port_check
import review_env

RECORDS_DIR = "review-apps"
LEGACY_FILE = "review-app.json"
TERM_WAIT_SECONDS = 5.0
KILL_WAIT_SECONDS = 2.0
POLL_SECONDS = 0.1
EXIT_FAILED = 1
EXIT_BAD_INPUT = 2
EXIT_PID_TAKEN = 3

InputError = review_env.InputError


class PidTakenError(Exception):
    """A PID given to `register` belongs to the live app of another branch."""


def run(*command: str) -> str:
    """The stdout of command, or an empty string when it fails."""
    # `ps` prints dates by locale and time zone, and two sessions must read the same.
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        env={**os.environ, "LC_ALL": "C", "TZ": "UTC"},
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def start_time(pid: int) -> str | None:
    """When the process with this PID started; None when no such process runs."""
    if sys.platform == "win32":
        script = f"(Get-Process -Id {pid}).StartTime.Ticks"
        return run("powershell", "-NoProfile", "-Command", script) or None
    if sys.platform.startswith("linux"):
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(errors="replace")
        except OSError:
            return None
        # The name field may hold spaces and ")": the fixed fields follow the last ")".
        fields = stat.rpartition(")")[2].split()
        return None if fields[0] == "Z" else fields[19]
    state = run("ps", "-o", "stat=", "-p", str(pid))
    if not state or state.startswith("Z"):
        return None
    return run("ps", "-o", "lstart=", "-p", str(pid)) or None


def common_dir() -> Path:
    """The git folder all the worktrees of the current repo share."""
    result = review_env.git(Path.cwd(), "rev-parse", "--git-common-dir")
    if result.returncode != 0:
        raise InputError(f"not a git checkout: {Path.cwd()}")
    return Path(result.stdout.strip()).resolve()


def record_path(branch: str) -> Path:
    """The record file of a branch, its name encoded so "/" makes no folder."""
    return common_dir() / RECORDS_DIR / f"{quote(branch, safe='')}.json"


def is_pid(value: object) -> bool:
    """True for a PID this script may signal: never 0, 1 or a group."""
    return type(value) is int and 1 < value < 2**31


def is_record(record: object, legacy: bool) -> bool:
    """True when every field has the shape the script acts on."""
    if not isinstance(record, dict) or not isinstance(record.get("branch"), str):
        return False
    ports = record.get("ports", [])
    pids = record.get("pids", [])
    names = record.get("env_files", [])
    if not all(isinstance(value, list) for value in (ports, pids, names)):
        return False
    if not all(type(port) is int and 0 < port <= 65535 for port in ports):
        return False
    if not all(isinstance(name, str) for name in names):
        return False
    if names and not isinstance(record.get("worktree"), str):
        return False
    if legacy:
        return all(is_pid(pid) for pid in pids)
    return all(
        isinstance(entry, dict) and is_pid(entry.get("pid")) and "started" in entry
        for entry in pids
    )


def read_record(path: Path) -> dict | None:
    """The record in path; None when the file is gone or is not a record."""
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if is_record(record, path.name == LEGACY_FILE) else None


def all_records() -> list[tuple[Path, dict | None]]:
    """Every record file of the repo, the old single file included."""
    shared = common_dir()
    paths = sorted((shared / RECORDS_DIR).glob("*.json"))
    if (shared / LEGACY_FILE).exists():
        paths.append(shared / LEGACY_FILE)
    return [(path, read_record(path)) for path in paths]


def running_pids(path: Path, record: dict) -> list[int]:
    """The record's PIDs that are still the processes it registered."""
    if path.name != LEGACY_FILE:
        return [
            entry["pid"]
            for entry in record.get("pids", [])
            if start_time(entry["pid"]) == entry["started"]
        ]
    # The old file has no start times, so a PID counts only while a port answers.
    if not any(port_check.is_busy(port) for port in record.get("ports", [])):
        return []
    return [pid for pid in record.get("pids", []) if start_time(pid) is not None]


def live_records() -> list[dict]:
    """The records whose app still runs."""
    return [
        record
        for path, record in all_records()
        if record and running_pids(path, record)
    ]


def is_own_checkout(folder: str) -> bool:
    """True when folder is still the top of the git checkout it was registered as."""
    path = Path(folder)
    if not path.is_dir():
        return False
    try:
        # A leftover folder inside the main one resolves to the main folder, whose
        # `.env` files are the originals: they must never be deleted.
        return review_env.worktree_root(path) == path.resolve()
    except InputError:
        return False


def remove_record(path: Path, record: dict) -> list[str] | None:
    """Deletes the record's secret copies, then its file; returns the secrets.

    None when another session replaced the record since it was read: nothing is done.
    """
    if read_record(path) != record:
        return None
    # A live app in the same folder keeps the secrets its own record lists.
    shared = {
        name
        for other in live_records()
        if other["branch"] != record["branch"]
        and other.get("worktree") == record.get("worktree")
        for name in other.get("env_files", [])
    }
    names = [name for name in record.get("env_files", []) if name not in shared]
    removed = []
    if names and is_own_checkout(record["worktree"]):
        removed = review_env.remove_secrets(Path(record["worktree"]), names)
    path.unlink(missing_ok=True)
    return removed


def clean() -> dict:
    """Removes every stale record; returns what was removed and what still runs."""
    report = {"removed": [], "live": [], "errors": []}
    for path, record in all_records():
        if record is None:
            report["errors"].append({"file": path.name, "reason": "not a record"})
            continue
        try:
            if not running_pids(path, record):
                if remove_record(path, record) is not None:
                    report["removed"].append(record["branch"])
                    continue
                record = read_record(path)
                if not record or not running_pids(path, record):
                    continue
            keys = ("branch", "worktree", "ports", "url")
            report["live"].append({key: record.get(key) for key in keys})
        except (InputError, OSError) as error:
            report["errors"].append({"file": path.name, "reason": str(error)})
    return report


def register(
    worktree: Path, ports: list[int], pids: list[int], url: str, env_files: list[str]
) -> dict:
    """Writes the record of the branch checked out in worktree."""
    worktree = review_env.worktree_root(worktree)
    branch = review_env.git(worktree, "branch", "--show-current").stdout.strip()
    if not branch:
        raise InputError(f"no branch is checked out in {worktree}")
    for name in env_files:
        target = (worktree / name).resolve()
        inside = target.is_relative_to(worktree)
        if not inside or not review_env.is_secret_name(target.name):
            raise InputError(f"not a secret file inside the worktree: {name}")
    for path, record in all_records():
        if record and record["branch"] != branch:
            taken = sorted(set(pids) & set(running_pids(path, record)))
            if taken:
                raise PidTakenError(f"PID {taken[0]} is the app of {record['branch']}")
    entries = []
    for pid in pids:
        started = start_time(pid)
        if started is None:
            raise InputError(f"no process runs with PID {pid}")
        entries.append({"pid": pid, "started": started})
    record = {
        "branch": branch,
        "worktree": str(worktree),
        "ports": ports,
        "pids": entries,
        "url": url,
        "env_files": env_files,
    }
    target = record_path(branch)
    target.parent.mkdir(exist_ok=True)
    # Written aside and moved in, so a reader never sees half a record.
    handle, temporary = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False)
    os.replace(temporary, target)
    return {"registered": branch}


def descendants(roots: list[int]) -> list[int]:
    """The roots and every process under them (Linux and macOS)."""
    children: dict[int, list[int]] = {}
    for line in run("ps", "-A", "-o", "pid=,ppid=").splitlines():
        pid, parent = (int(value) for value in line.split())
        children.setdefault(parent, []).append(pid)
    found = list(roots)
    for pid in found:
        found += [child for child in children.get(pid, []) if child not in found]
    return [pid for pid in found if pid != os.getpid()]


def still_running(processes: dict[int, str], seconds: float) -> dict[int, str]:
    """Waits up to seconds, and returns the processes that did not end."""
    deadline = time.monotonic() + seconds
    while True:
        left = {pid: at for pid, at in processes.items() if start_time(pid) == at}
        if not left or time.monotonic() >= deadline:
            return left
        time.sleep(POLL_SECONDS)


def stop_processes(pids: list[int]) -> list[int]:
    """Ends the processes and their children; returns the PIDs that survived."""
    windows = sys.platform == "win32"
    targets = pids if windows else descendants(pids)
    started = {pid: start_time(pid) for pid in targets}
    processes = {pid: at for pid, at in started.items() if at is not None}
    if windows:
        for pid in processes:
            run("taskkill", "/PID", str(pid), "/T", "/F")
        return sorted(still_running(processes, KILL_WAIT_SECONDS))
    waits = ((signal.SIGTERM, TERM_WAIT_SECONDS), (signal.SIGKILL, KILL_WAIT_SECONDS))
    for number, seconds in waits:
        for pid in processes:
            try:
                os.kill(pid, number)
            except (ProcessLookupError, PermissionError):
                # Gone already, or not ours: still_running tells the two apart.
                pass
        processes = still_running(processes, seconds)
    return sorted(processes)


def stop(branch: str) -> tuple[int, dict]:
    """Stops the app of one branch; returns the exit code and the report."""
    report = {"stopped": None, "removed_env_files": [], "errors": []}
    for path, record in all_records():
        if record is None and path == record_path(branch):
            report["errors"].append(f"{path.name} is not a record")
        if record is None or record["branch"] != branch:
            continue
        survivors = stop_processes(running_pids(path, record))
        if survivors:
            report["errors"].append(f"still running: {survivors}")
            continue
        removed = remove_record(path, record)
        if removed is None:
            report["errors"].append(f"{path.name} changed while stopping: run again")
            continue
        report["removed_env_files"] += removed
        report["stopped"] = branch
    return (EXIT_FAILED if report["errors"] else 0), report


def positive(limit: int):  # noqa: ANN201 - an argparse type, returns its own checker
    """An argparse type: a whole number from 2 to limit."""

    def check(text: str) -> int:
        value = int(text)
        if not 1 < value <= limit:
            raise argparse.ArgumentTypeError(f"out of range: {text}")
        return value

    return check


def parse(argv: list[str]) -> argparse.Namespace:
    """Reads the command line; bad input exits with code 2."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("clean")
    add = commands.add_parser("register")
    add.add_argument("--worktree", type=Path, required=True)
    add.add_argument("--url", required=True)
    add.add_argument("--ports", type=positive(65535), nargs="+", required=True)
    add.add_argument("--pids", type=positive(2**31), nargs="+", required=True)
    add.add_argument("--env-files", nargs="*", default=[])
    commands.add_parser("stop").add_argument("branch")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """Runs one command and prints its JSON report."""
    args = parse(argv)
    try:
        code = 0
        if args.command == "clean":
            result = clean()
        elif args.command == "stop":
            code, result = stop(args.branch)
        else:
            result = register(
                args.worktree, args.ports, args.pids, args.url, args.env_files
            )
    except PidTakenError as error:
        print(error, file=sys.stderr)
        return EXIT_PID_TAKEN
    except InputError as error:
        print(error, file=sys.stderr)
        return EXIT_BAD_INPUT
    except OSError as error:
        print(error, file=sys.stderr)
        return EXIT_FAILED
    print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
