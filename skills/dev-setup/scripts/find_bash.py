"""Finds a bash that runs this repo's shell scripts, for the tests (S-4.25).

On Windows "bash" is often WSL's, which fails with no distribution installed, and with
one does not understand Windows paths. So a candidate counts only when it answers as
Git Bash, MSYS or Cygwin.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

NO_BASH = "needs a working bash (Git for Windows)"
WINDOWS_BASHES = ("MINGW", "MSYS", "CYGWIN")


def candidates(path: str, git: str | None) -> list[str]:
    """Every bash.exe on PATH, then the one of the Git that git.exe belongs to."""
    found = [Path(folder) / "bash.exe" for folder in path.split(os.pathsep) if folder]
    if git:
        # git.exe sits in <Git>/cmd, <Git>/bin or <Git>/mingw64/bin.
        found += [up / "bin" / "bash.exe" for up in list(Path(git).parents)[1:3]]
    return list(dict.fromkeys(str(bash) for bash in found if bash.is_file()))


def is_windows_bash(bash: str) -> bool:
    """Whether bash runs, and takes Windows paths."""
    try:
        done = subprocess.run(
            [bash, "-c", "uname -s"],
            stdin=subprocess.DEVNULL,  # a WSL not installed may wait for a key
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    name = done.stdout.decode("utf-8", errors="replace")
    return done.returncode == 0 and name.startswith(WINDOWS_BASHES)


def working_bash() -> str | None:
    """The full path of a usable bash, or None."""
    if sys.platform != "win32":
        return shutil.which("bash")
    found = candidates(os.environ.get("PATH", ""), shutil.which("git"))
    return next((bash for bash in found if is_windows_bash(bash)), None)
