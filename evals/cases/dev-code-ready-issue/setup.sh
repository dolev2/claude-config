# The repo and the issues: no branch, no PR. The shared fixture is already aligned with
# the pipeline's templates (test_scaffold.py checks it): with drift, step 0 opens an
# alignment PR that takes #13, the number of the case's own PR (S-1.91, #758). Its
# labels are in state.json.
. "$(dirname "$0")/../scaffold.sh"
seed_state
