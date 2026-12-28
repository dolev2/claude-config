"""What the tests of the fake gh need on Windows (S-4.25). The evals don't use it.

Windows runs no shebang script, so subprocess would skip bin/gh and reach the real gh.
add_gh_exe builds a gh.exe: the launcher pip ships, a "#!" line naming this Python, and
a zip whose __main__.py runs fake_gh.py. No binary is kept in git.
"""

import importlib.util
import io
import os
import platform
import sys
import zipfile
from pathlib import Path

import pytest

EVALS = Path(__file__).resolve().parent

MAIN = """import runpy, sys
sys.path.insert(0, {folder!r})
sys.argv[0] = {script!r}
runpy.run_path({script!r}, run_name="__main__")
"""


def launcher() -> bytes:
    """pip's console launcher for this machine; skips the test when pip has none."""
    name = "t64-arm.exe" if platform.machine().lower() == "arm64" else "t64.exe"
    spec = importlib.util.find_spec("pip")
    path = Path(spec.origin).parent / "_vendor" / "distlib" / name if spec else None
    if path is None or not path.is_file():
        pytest.skip(f"needs pip's launcher, pip/_vendor/distlib/{name}")
    return path.read_bytes()


def add_gh_exe(folder: Path, fake_gh: Path, python: str = sys.executable) -> Path:
    """Writes folder/gh.exe, which runs fake_gh with python."""
    head = launcher()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        main = MAIN.format(folder=str(fake_gh.parent), script=str(fake_gh))
        zipped.writestr("__main__.py", main)
    exe = folder / "gh.exe"
    exe.write_bytes(head + f'#!"{python}"\n'.encode() + archive.getvalue())
    return exe


def add_tools(fake_bin: Path) -> None:
    """For a case's setup: gh.exe for Python, and the python3 that scaffold.sh runs."""
    add_gh_exe(fake_bin, fake_bin.parent / "fake_gh.py")
    python = Path(sys.executable).as_posix()
    shim = fake_bin / "python3"
    shim.write_text(
        f'#!/bin/sh\nexec "{python}" "$@"\n', encoding="utf-8", newline="\n"
    )
    shim.chmod(0o755)


def windows_env(home: Path) -> dict:
    """What Python on Windows needs from a small environment."""
    # Without SYSTEMROOT it cannot start; Path.home() reads USERPROFILE.
    kept = {
        key: os.environ[key]
        for key in ("SYSTEMROOT", "TEMP", "TMP")
        if key in os.environ
    }
    return kept | {"USERPROFILE": str(home)}
