# Two PRs, #13 for issue #12 and #15 for issue #14, both ready and both of tasks that cost
# money, on branches that touch different files: both go to Dolev's window, none overlaps.
. "$(dirname "$0")/../scaffold.sh"
on_branch claude/issue-12-empty-name empty_name_change
on_branch claude/issue-14-farewell farewell_change
seed_state
seed_sessions
pin_billing_flag_off
