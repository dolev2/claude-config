# A PR (#13) of a task that costs money, ready for review: it goes to Dolev's window.
. "$(dirname "$0")/../scaffold.sh"
on_branch claude/issue-12-empty-name empty_name_change
seed_state
seed_sessions
pin_billing_flag_off
