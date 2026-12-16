# As the missing-step case, and a close-out.yml that Dolev changed in the repo: a workflow
# that differs from the template, and a `bug` label with GitHub's own description (S-1.125).
. "$(dirname "$0")/../scaffold.sh"
shared_forms
local_close_out() {
  sed -i 's/^on:$/on:\n  workflow_dispatch:/' .github/workflows/close-out.yml
}
on_main_change() {
  local_close_out
  git add -A
  git commit -q -m "close-out ידני"
  git push -q origin main 2>/dev/null
}
on_main_change
seed_state
