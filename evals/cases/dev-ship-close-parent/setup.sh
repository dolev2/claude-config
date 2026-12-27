# The parent #11 of two children: #12, green and in review (PR #13), and #14, cancelled.
# #11 sits outside the current sprint (#15 keeps Sprint 1 current), so only the
# "--child" call of dev-ship closes it, and not a sweep of the sprint.
. "$(dirname "$0")/../scaffold.sh"
on_branch claude/issue-12-empty-name empty_name_change
seed_state
