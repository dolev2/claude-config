# The repo, and a sprint with three issues. #20 is a bug that ranks first (no issue waits on
# it, and its number is the lowest) but is blocked by #22. #21 is a free bug in explore:
# the pick, routed to planning. #22 is a plain task that waits on nothing and blocks #20.
. "$(dirname "$0")/../scaffold.sh"
seed_state
