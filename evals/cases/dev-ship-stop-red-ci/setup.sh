# A PR (#13) for issue #12 with a red CI check (`tests`), on its own branch.
# The billing flag is pinned off: billing_flag.py reads it from a git remote at the pipeline's
# GitHub address, so the address points at an empty bare repo under $HOME. A flag that is on
# would make dev-ship skip the wait for CI, and the result would depend on the real account.
. "$(dirname "$0")/../scaffold.sh"
on_branch claude/issue-12-empty-name empty_name_change
seed_state
FLAG_REMOTE="$HOME/git/flag.git"
git init -q --bare "$FLAG_REMOTE"
git config --global url."$FLAG_REMOTE".insteadOf https://github.com/dolev2/claude-config
