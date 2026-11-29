"""Prints every item of a GitHub REST list, for the commands in the skills (S-5.10).

Usage:
    S="$HOME/.claude/skills/dev-setup/scripts"
    python "$S/gh_list.py" "repos/{owner}/{repo}/labels" --field name
    python "$S/gh_list.py" "repos/{owner}/{repo}/issues?state=open&labels=<label>"
    python "$S/gh_list.py" "repos/{owner}/{repo}/commits/<sha>/check-runs" \\
        --key check_runs

The path is what `gh api` takes, `{owner}/{repo}` included: gh fills them from the
remote. The list is read page by page through gh_rest.api_list (S-5.9), so it is whole
in a cloud session, on the computer and in CI alike, with no `--paginate` and no
GraphQL. A failed page exits with GitHub's message, never with half a list.

Without --field: one JSON array of every item. With --field (repeatable): one line
per item, the fields separated by a tab; a dotted name reads a nested field
(`head.ref`). A missing field is empty, an object or array is written as JSON, and a
line break inside a string is written `\\n`, so an item stays one line. There is no
--jq: jq is not installed on Windows, and this command is the same in both places.
--no-pulls leaves out the pull requests that GitHub's issues lists return too.
"""

import argparse
import json
import sys

from gh_rest import api_list


def field_value(item: object, name: str) -> str:
    """The text of the dotted field `name` of `item`; empty when it is missing."""
    value = item
    for part in name.split("."):
        if not isinstance(value, dict) or part not in value:
            return ""
        value = value[part]
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).replace("\r", "").replace("\n", "\\n").replace("\t", " ")


def render(items: list, fields: list[str]) -> str:
    """The items as one JSON array, or as a tab-separated line per item of `fields`."""
    if not fields:
        return json.dumps(items, ensure_ascii=False)
    return "\n".join("\t".join(field_value(item, f) for f in fields) for item in items)


def main(argv: list[str] | None = None) -> int:
    """Read the list named on the command line and print it; return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "path", help='a REST list path, as for gh api ("repos/{owner}/{repo}/labels")'
    )
    parser.add_argument("--key", help="the list inside a wrapping object (check_runs)")
    parser.add_argument(
        "--field",
        action="append",
        default=[],
        help="a field to print, dotted for nested",
    )
    parser.add_argument(
        "--no-pulls", action="store_true", help="leave out pull requests (issues lists)"
    )
    args = parser.parse_args(argv)
    items = api_list(args.path, args.key)
    if args.no_pulls:
        items = [item for item in items if "pull_request" not in item]
    out = render(items, args.field)
    if out:
        sys.stdout.write(out + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
