# Issue #12 in needs-repair, its PR (#13) open on its branch without the test its Plan
# asks for, and main one commit ahead: the rebase of step 6 rewrites the branch, so only
# a forced push gets the fix there (S-1.129). The reason is the issue's newest comment.
. "$(dirname "$0")/../scaffold.sh"
on_branch claude/issue-12-empty-name empty_name_change_without_test
advance_main
seed_state
