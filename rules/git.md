# נהלי git

הכללים האלה חלים על כל ריפו, גם כשאף סקיל `dev-*` לא רץ.
`<default>` הוא ה-branch הראשי של הריפו (`main` או `master`).
הפקודות המלאות של שלבי הצינור (יצירת branch ב-remote בתכנון, worktree בביצוע) כתובות ב-`skills/dev-setup/reference/git-flow.md`.

## מאיפה מתחילים
- **branch נחתך מ-`origin/<default>` אחרי `git fetch`**, לא מה-branch המקומי.
  כמה סשנים עובדים על אותו ריפו במקביל, וה-branch המקומי יכול להיות כמה merges מאחור.

## לפני push או PR
- **קודם `git fetch origin <default>` ו-`git rebase origin/<default>`, ואז הבדיקות.**
  הסדר הזה תופס התנגשות סמויה: שני שינויים שמתמזגים בלי התנגשות בטקסט, אבל יחד הקוד שבור.
- **rebase ולא merge.** ההיסטוריה לינארית, וה-PRים נסגרים ב-squash.
- **branch שכבר נדחף מתעדכן ב-`git push --force-with-lease`**, לעולם לא `--force`.
  `--force` דורס בשקט commits שמישהו אחר דחף בינתיים.
  hook ב-`~/.claude/hooks/block_force_push.py` חוסם את `--force`, `-f` ו-refspec עם `+`.
- **merge של PR רק באישור מפורש של דולב.** האישור הוא הבקשה שלו בצ'אט, עם המספר ("תמזג את #N", בהקלדה), או אישור שלו בחלון ההרשאה של המיזוג, שקופץ אחרי מסירה לסקירה (S-3.13), או מהמתזמר אחרי חלון השאלות שלו (S-2.18).
  1. **ביקש בהודעה האחרונה שלו:** המיזוג עובר בלי חלון נוסף. hook ב-`~/.claude/hooks/ask_before_merge.py` קורא את ההודעה בתמליל.
  2. **לא ביקש, או ביקש מספר אחר:** חלון אישור קופץ, בכל דרך (`gh pr merge`, `gh api ... pulls/<N>/merge`, GraphQL, וכלי ה-MCP של GitHub, כולל מיזוג אוטומטי). אותו hook.
  דולב דחה את החלון: עוצרים ומדווחים, ולא ממזגים בדרך אחרת, וגם לא מריצים שוב את אותו מיזוג מעצמנו. למה כך: `~/.claude/docs/decisions/471-permission-window-is-merge-question.md`.
- **התנגשות היא עצירה ושאלה, לא משימה.** `git rebase --abort`, ודיווח על הקבצים שמתנגשים.
  לא פותרים אותה בלקיחת צד אחד בשלמותו.
  החריג היחיד: התנגשות רק בתוכן העניינים של קובץ אפיון נפתרת לבד, ב-`toc_rebase.py` (`skills/dev-setup/reference/git-flow.md`, "עדכון מול ה-branch הראשי").

## התיקייה המשותפת
- **לא מחליפים branch בתיקייה הראשית של ריפו.** דולב או סשן אחר עלולים לעבוד בה, עם שינויים שלא נשמרו,
  ו-`git checkout` גורר אותם בשקט ל-branch הלא נכון. עובדים ב-worktree.
  בתיקייה הראשית של `~/.claude` זה נאכף: hook ב-`~/.claude/hooks/guard_main_folder.py` חוסם שם `git checkout` ו-`git switch`, וגם פקודות שמוחקות עבודה שלא נשמרה (`reset --hard`, `restore`, `stash`, `clean -f`).
- אם בכל זאת חייבים: רק כש-`git status --porcelain` ריק (`git diff` לא רואה קבצים חדשים).
  פלט לא ריק: עוצרים ומדווחים, לא מנקים.
- **חריג: סשן ענן** (`CLAUDE_CODE_REMOTE=true`), **בשלב הקוד בלבד.** ה-clone שלו לא משותף, ולכן מחליפים בו branch ישירות, באותו תנאי של עץ נקי.
  שלב התכנון לא מחליף branch בשום סביבה, גם לא בענן. לא ב-`~/.claude`, שם ה-hook חוסם גם בענן (`skills/dev-setup/reference/git-flow.md`, "בסשן ענן").
