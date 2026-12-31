# The repo marked exempt from specs (S-1.136), and #12: a task with no spec line.
. "$(dirname "$0")/../scaffold.sh"
printf '\nפטור מאפיון: כן\n' >> CLAUDE.md
git commit -qam "הריפו פטור מאפיון"
git push -q origin main 2>/dev/null
seed_state
