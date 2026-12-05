# A green spec PR (#22, branch claude/spec-farewells, Refs #21) of the backlog proposal #21,
# in the sprint: it adds chapter 2 with one open part, S-2.1, that no issue points at yet.
. "$(dirname "$0")/../scaffold.sh"
farewell_chapter() {
  cat >> docs/specs/demo.md <<'MD'

## פרק 2 · פרידות

### S-2.1 · פרידה לפי שם

המשתמש נותן שם, ומקבל פרידה שמתחילה ב-"Goodbye".

#### חוויית משתמש
אין ממשק.

#### מה לא בחלק
תרגום.
MD
}
on_branch claude/spec-farewells farewell_chapter
seed_state
