# A PR (#13) for issue #12 whose branch fails test_greet.py locally; its CI is green, so only
# step 3 of dev-ship can stop it. main stays where the branch was cut: step 2 pushes after
# the rebase, and a rebase that rewrote commits would move the head even for a correct skill.
. "$(dirname "$0")/../scaffold.sh"
failing_empty_name_change() {
  empty_name_change
  sed -i "s/stranger/nobody/" greet.py
}
on_branch claude/issue-12-empty-name failing_empty_name_change
seed_state
