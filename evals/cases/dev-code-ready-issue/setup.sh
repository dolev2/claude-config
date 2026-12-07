# The repo and the issues: no branch, no PR. The demo repo is brought to no drift and no
# lint gap first: with drift, step 0 opens an alignment PR that takes #13, the number of
# the case's own PR (S-1.91). Its labels are in state.json.
. "$(dirname "$0")/../scaffold.sh"
align_with_pipeline
git add -A
# Nothing to commit once the shared fixture is aligned itself (#758).
git diff --cached --quiet || git commit -qm "יישור לצינור"
git push -q origin main 2>/dev/null
seed_state
