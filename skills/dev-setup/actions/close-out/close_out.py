"""Give a pipeline issue closed as completed the status:done label (S-1.60).

A PR merged with `Closes #N` closes the issue as COMPLETED and leaves its
status:in-review label, so the label would say "in review" for good (claude-config #97).
This replaces every status:* label with status:done. Closed as not planned (or as a
duplicate), the issue keeps the label it had.

Until #401 this ran inside the board sync; with the board gone it has an action of its
own, and needs only the default GITHUB_TOKEN with issues:write.

Settings come from the environment: GITHUB_REPOSITORY and ISSUE_NUMBER (empty: nothing
to do, as when an old repo's sync-project.yml is run by hand). Exit 0 whether or not a
label changed; 1 when GitHub could not be read or written.
"""

import json
import os
import subprocess
import sys


def is_pipeline_issue(labels: list[str]) -> bool:
    """Whether the labels mark a pipeline issue: a status:* label, or a decision."""
    return "decision" in labels or any(label.startswith("status:") for label in labels)


def needs_done_label(labels: list[str], state: str, state_reason: str | None) -> bool:
    """Whether a closed pipeline issue was completed but keeps an earlier status."""
    return (
        state.upper() == "CLOSED"
        and (state_reason or "").upper() == "COMPLETED"
        and "status:done" not in labels
        and is_pipeline_issue(labels)
    )


def gh(*args: str, stdin: str | None = None) -> str:
    """Run the gh CLI and return its stdout; raise RuntimeError when it fails."""
    p = subprocess.run(
        ["gh", *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])} failed: {p.stderr.strip()}")
    return p.stdout


def close_out(repo: str, number: str) -> str | None:
    """Set status:done on the issue when needed; return the line to print, or None."""
    issue = json.loads(gh("api", f"repos/{repo}/issues/{number}"))
    labels = [label["name"] for label in issue["labels"]]
    if not needs_done_label(labels, issue["state"], issue.get("state_reason")):
        return None
    # Only the status labels change: a label put on the issue between the read and
    # the write (the gate's warning, say) must survive, so no whole-list rewrite.
    for label in labels:
        if label.startswith("status:"):
            gh("api", "-X", "DELETE", f"repos/{repo}/issues/{number}/labels/{label}")
    body = json.dumps({"labels": ["status:done"]})
    gh(
        "api",
        "-X",
        "POST",
        f"repos/{repo}/issues/{number}/labels",
        "--input",
        "-",
        stdin=body,
    )
    return f"#{number} closed as completed -> status:done"


def main() -> int:
    """Run close_out on ISSUE_NUMBER and print what it did."""
    number = os.environ.get("ISSUE_NUMBER", "").strip()
    if not number:
        print("No issue given: nothing to close out.")
        return 0
    try:
        line = close_out(os.environ["GITHUB_REPOSITORY"], number)
    except RuntimeError as err:
        print(err, file=sys.stderr)
        return 1
    print(line or f"#{number}: no label to change.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
