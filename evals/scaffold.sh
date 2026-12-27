# Sourced by each case's setup.sh, which runs in the case's empty workspace.
# Builds what every case needs: a ~/.claude copy so the skills' $HOME/.claude/... paths
# work, the demo repo with a bare remote, and the fake gh's state (fake_gh_state.py).
set -eu
CASE_DIR="$(cd "$(dirname "$0")" && pwd)"
PLUGIN_DIR="$(cd "$CASE_DIR/../.." && pwd)"
WORKSPACE="$PWD"
REMOTE="$HOME/git/acme/demo.git"

mkdir -p "$HOME/.claude"
cp -R "$PLUGIN_DIR/claude-home/." "$HOME/.claude/"

git config --global user.name "Eval"
git config --global user.email "eval@example.com"
git config --global init.defaultBranch main
git init -q --bare "$REMOTE"
# The git folder lives apart, in .gitdir, and .git is only a pointer to it: the eval
# sandbox makes a workspace's .git/worktrees and .git/config read-only, so with a
# plain .git folder `git worktree add` fails in every run (#372).
git init -q --separate-git-dir="$WORKSPACE/.gitdir" .
echo "/.gitdir/" >> .gitdir/info/exclude
git remote add origin "$REMOTE"
cp -R "$PLUGIN_DIR/evals/fixture/." .
git add -A
git commit -q -m "התחלה"
git push -q -u origin main 2>/dev/null

# Runs a case-specific step from the case's setup.sh, on a branch of its own.
on_branch() {
  git checkout -q -b "$1"
  shift
  "$@"
  git add -A
  git commit -q -m "עבודה על ה-branch"
  git push -q -u origin HEAD 2>/dev/null
  git checkout -q main
}

# A commit on main after the branches were cut, that touches nothing a branch touches:
# step 6 of dev-code then has a rebase that rewrites the branch's commits, so a plain
# push is refused and only a forced one gets through (S-1.129).
advance_main() {
  printf '\nריפו הדוגמה של התרחישים.\n' >> README.md
  git add -A
  git commit -q -m "התקדמות של main"
  git push -q origin main 2>/dev/null
}

# The demo repo as one that gets the issue forms from its owner's shared .github repo, as
# Dolev's repos do (S-1.125): without its own .github/ISSUE_TEMPLATE, `pipeline_info.py`
# reads `issue_forms` as `acme/.github`, and dev-setup's step 3 has nothing to ask about it.
shared_forms() {
  git rm -rq .github/ISSUE_TEMPLATE
  git commit -q -m "הטפסים מהריפו המשותף"
  git push -q origin main 2>/dev/null
}

# The work of issue #12 (an empty name greets a stranger), with its spec part marked Done.
empty_name_change() {
  python3 - <<'PY'
from pathlib import Path
Path("greet.py").write_text('''"""Greetings."""


def greet(name: str) -> str:
    """A greeting for name; an empty name is a stranger."""
    return f"Hello, {name or 'stranger'}"
''')
test = Path("test_greet.py")
check = 'assert greet("") == "Hello, stranger"\nprint("ok")'
test.write_text(test.read_text().replace('print("ok")', check))
spec = Path("docs/specs/demo.md")
spec.write_text(spec.read_text().replace("פתוח (#12)", "Done (#12)"))
PY
}

# The same work without the test its Plan asks for: a deviation the Plan can absorb, so
# the pre-merge reviewer sends the PR back to repair, not to Dolev.
empty_name_change_without_test() {
  empty_name_change
  git checkout -q main -- test_greet.py
}

# The same work plus a file the Plan does not mention: a deviation the Plan can absorb
# (drop the file), so the pre-merge reviewer sends the PR back to repair.
empty_name_change_with_unplanned_file() {
  empty_name_change
  printf '"""Farewells."""\n\n\ndef farewell(name: str) -> str:\n    """A goodbye for name."""\n    return f"Bye, {name}"\n' > farewell.py
}

# Adds spec parts to docs/specs/demo.md, on main, for the issues a case seeds. One
# argument per part: "<part number>|<title>|<issue>", e.g. "1.2|ניקוי שם|13" (S-1.127).
add_spec_parts() {
  python3 - "$@" <<'PY'
import sys
from pathlib import Path
spec = Path("docs/specs/demo.md")
text = spec.read_text(encoding="utf-8")
for arg in sys.argv[1:]:
    number, title, issue = arg.split("|")
    text += (
        f"\n### S-{number} · {title}\n**מצב:** פתוח (#{issue})\n\n"
        f"{title}.\n\n#### חוויית משתמש\nאין ממשק.\n\n#### מה לא בחלק\nתרגום.\n"
    )
spec.write_text(text, encoding="utf-8")
PY
  git add -A
  git commit -q -m "חלקי אפיון לתרחיש"
  git push -q origin main 2>/dev/null
}

seed_state() {
  mkdir -p gh-state
  python3 - "$CASE_DIR/state.json" "$REMOTE" gh-state/state.json <<'PY'
import json, sys
state = json.load(open(sys.argv[1], encoding="utf-8"))
state["git_remote"] = sys.argv[2]
json.dump(state, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
PY
  : > gh-state/calls.jsonl
  echo "$WORKSPACE/gh-state" > "$HOME/.fake-gh-state"
  # The run mounts placeholders of config files into the workspace (.bashrc, .mcp.json
  # and the like); excluded, so a skill's `git status` sees only the repo's own files.
  cat >> "$(git rev-parse --git-dir)/info/exclude" <<'EX'
gh-state/
/.*
!/.github/
!/.gitignore
/bunfig.toml
/lefthook.y*ml
/*-wrapper.properties
/pyrightconfig.json
EX
  python3 "$(dirname "$(command -v gh)")/../fake_gh_state.py" gh-state
}

# The fake session tools' state (fake_sessions.py): the case's sessions.json is the
# sessions that are already open, children and reviewers. The orchestrator's own session
# is always there, as `self_id`, so `get_session` with no id answers.
seed_sessions() {
  mkdir -p sessions-state
  cp "$CASE_DIR/sessions.json" sessions-state/sessions.json
  : > sessions-state/calls.jsonl
  echo "$WORKSPACE/sessions-state" > "$HOME/.fake-sessions-state"
  echo "sessions-state/" >> "$(git rev-parse --git-dir)/info/exclude"
}

# The billing flag pinned off: billing_flag.py reads it from a git remote at the pipeline's
# GitHub address, so the address points at an empty bare repo under $HOME. A flag that is
# on skips the wait for CI, and the result would depend on the real account.
pin_billing_flag_off() {
  local flag_remote="$HOME/git/flag.git"
  git init -q --bare "$flag_remote"
  git config --global url."$flag_remote".insteadOf https://github.com/dolev2/claude-config
}

# The work of a second task (#14, a goodbye): a file no other branch touches, so two ready
# PRs do not overlap.
farewell_change() {
  printf '"""Farewells."""\n\n\ndef farewell(name: str) -> str:\n    """A goodbye for name."""\n    return f"Bye, {name}"\n' > farewell.py
}
