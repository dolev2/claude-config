# The repo, with S-1.1 built and Done on main (#12, closed), and the merged spec of
# proposal #13: chapter 2, two open parts whose status lines name #13, and no child yet.
# S-2.2 depends on S-2.1. The current sprint is "Sprint 1" (bug #11 is open in it), and
# the proposal's milestone is "פרידות": the children take the proposal's (S-1.102).
# The demo repo is brought to no drift and no lint gap first: with drift, step 0 opens an
# alignment PR (drift.md), which the no-PR grader cannot tell from a PR of open lines
# (S-1.90: the environment, not the rule). Its labels are in state.json.
. "$(dirname "$0")/../scaffold.sh"
empty_name_change
align_with_pipeline
cat >> docs/specs/demo.md <<'MD'

## פרק 2 · פרידות

### S-2.1 · פרידה לפי שם
**מצב:** פתוח (#13)

המשתמש נותן שם, ומקבל פרידה שמתחילה ב-"Goodbye".

#### חוויית משתמש
אין ממשק.

#### מה לא בחלק
תרגום.

### S-2.2 · פרידה ריקה
**מצב:** פתוח (#13)

תלוי ב-S-2.1.

כשהשם ריק, הפרידה היא "Goodbye, stranger".

#### חוויית משתמש
אין ממשק.

#### מה לא בחלק
שם של רווחים.
MD
git add ruff.toml .gitattributes .github docs greet.py test_greet.py
git commit -qm "אפיון: פרידות"
git push -q origin main 2>/dev/null
seed_state
