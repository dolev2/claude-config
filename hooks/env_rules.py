"""SessionStart hook: prints the environment rules of this session, and only them.

A rule file cannot say "only in the cloud" (`paths:` matches files, not environments),
so the two environment files live in env/, outside rules/, and this hook prints the one
that fits: env/cloud.md when CLAUDE_CODE_REMOTE=true, otherwise env/windows.md.
A SessionStart hook's stdout reaches Claude as context, and it runs again after /compact
(S-7.3, claude-config#863).

No decision to make: always exit 0, and print nothing when the file is missing.
"""

import os
import sys
from pathlib import Path

ENV_DIR = Path(__file__).resolve().parent.parent / "env"


def env_file() -> str:
    """The name of the environment file for this session."""
    return (
        "cloud.md" if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else "windows.md"
    )


def main(env_dir: Path = ENV_DIR) -> int:
    """Print the file for this environment; silent when it cannot be read."""
    try:
        text = (env_dir / env_file()).read_text(encoding="utf-8")
    except OSError:
        return 0
    sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
