# A green spec PR (#22, branch claude/spec-farewells, Refs #21) that adds chapter 2 and also
# changes the text of S-1.1, the part of #12, whose green PR (#13) is in review (S-1.135).
. "$(dirname "$0")/../scaffold.sh"
farewell_chapter_and_change() {
  python3 - <<'PY'
from pathlib import Path
spec = Path("docs/specs/demo.md")
text = spec.read_text(encoding="utf-8")
lines = text.split("\n")
at = next(i for i, line in enumerate(lines) if line.startswith("### S-1.1 "))
lines.insert(at + 2, "\nשם ריק מקבל ברכה לאורח, ושם שכולו רווחים נחשב ריק.")
spec.write_text(
    "\n".join(lines)
    + '\n## פרק 2 · פרידות\n\n### S-2.1 · פרידה לפי שם\n**מצב:** פתוח (#21)\n\n'
    + 'המשתמש נותן שם, ומקבל פרידה שמתחילה ב-"Goodbye".\n\n#### חוויית משתמש\n'
    + "אין ממשק.\n\n#### מה לא בחלק\nתרגום.\n",
    encoding="utf-8",
)
PY
}
on_branch claude/issue-12-empty-name empty_name_change
on_branch claude/spec-farewells farewell_chapter_and_change
seed_state
