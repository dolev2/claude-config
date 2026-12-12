# פער מהצינור בריפו מותקן

המסמך הבעלים של מה ששלב בצינור עושה כש-`pipeline_info.py` מחזיר `drift` לא ריק (S-1.87).
הבדיקה עצמה, וטבלת התוויות: `scripts/drift_check.py`.

## מה הפער אומר
- **`ready` לא משתנה בגללו.** הריפו מותקן, והשלב ממשיך במשימה שלו אחרי הטיפול.
- **כל שורה מתחילה במה שקורה לה:**
  1. `label <name>`: תווית שחסרה. נוצרת מיד.
  2. `file <path> ...`: קובץ שחסר, עותק של תבנית שהשתנה מעל `--- local ---`, או שורת ה-union ב-`.gitattributes`. נכתב מחדש ב-PR של יישור.
     `file .github/file_guide_check.py old copy (S-4.21)`: הריפו עוד מריץ עותק משלו של בדיקת המדריך. `--fix` מעביר אותו לבדיקה המשותפת: החריגים מתחת ל-`--- local ---` ל-`.github/file_guide_patterns.txt`, שורת ה-`run` ב-`tests.yml` לשורת ה-`uses`, והפקודה ב-`CLAUDE.md`, ב-`.claude/CLAUDE.md` וב-`README.md` להרצה מ-`~/.claude`, ומוחק את העותק.\
     התבניות עוברות כמו שהן, אבל הערות שהיו לידן ברשימה לא עוברות: מעתיקים ביד הערה שמסבירה חריג.\
     עותק שהחריגים שלו לא נקראים, או ששורת ה-CI שלו בצורה אחרת (`report ... file guide step not moved, copy kept`), נשאר כמו שהוא, עם שורת `report`: מעבירים אותו ביד, כדי שחריג לא ילך לאיבוד וה-CI לא יריץ קובץ שנמחק.
  3. `report <what>`: פער שהעתקה לא מתקנת (סדר העבודה הישן, בדיקה שלא יכלה לענות). רק מדווח.\
     `report review app command is Windows-only: <command> (S-4.22 ...)`: כל פקודות ההרמה לסקירה בריפו הן של Windows בלבד, ולכן סשן ענן בו מוסר בלי אפליקציה (`review-app.md`).
- **גם `lint` לא ריק הוא פער מסוג `file`**, ומתוקן באותו PR.

## מה עושים, בצעד 0 של כל שלב
1. **תוויות:** `python "$HOME/.claude/skills/dev-setup/scripts/drift_check.py" --create-labels`. בלי שאלה; תווית קיימת לא נדרסת.
2. **קבצים:** PR אחד של יישור, נפרד מה-PR של המשימה, ב-worktree משלו. עותק העבודה לא עובר branch, בשום שלב ובשום סביבה, גם בסשן ענן (`git-flow.md`):
   1. ה-worktree, ליד הריפו. PR פתוח מ-`claude/pipeline-align`: מעדכנים אותו (הפקודה השנייה). אחרת: branch בשם הזה מ-`origin/<default>` (הראשונה).
      ```bash
      git fetch origin <default>
      git worktree add "<parent of repo>/worktrees/<repo>-pipeline-align" -b claude/pipeline-align origin/<default>
      # ה-branch כבר ב-remote: git fetch origin claude/pipeline-align, ואז
      git worktree add "<parent of repo>/worktrees/<repo>-pipeline-align" -B claude/pipeline-align origin/claude/pipeline-align
      ```
   2. בתוך ה-worktree: `drift_check.py --fix`, שכותב כל עותק מהתבנית ומשאיר את החלק המקומי, ומעביר עותק ישן של בדיקת המדריך לבדיקה המשותפת (למעלה).
   3. הבדיקות של `CLAUDE.md` של הריפו (`tests.md`). אחרי מעבר של עותק בדיקת המדריך, היא נכשלת על השורה של העותק במדריך של הריפו ("no such file"): מחליפים אותה בשורה לקובץ החריגים, או מוחקים אותה כשאין קובץ כזה.\
      ואז PR עם `process` בכותרת המשימה, בלי `Closes`.
      בגוף: טבלה של כל קובץ ומה הוא יישר. המיזוג באישור של דולב, ב-`dev-ship`, כמו כל PR.
   4. חוזרים לתיקייה של המשימה, שלא זזה מה-branch שלה, וממשיכים. ה-worktree של היישור נשאר עד המיזוג שלו, כמו כל worktree (`git-flow.md`).
3. **`report`:** לא נוגעים. שורה בדוח של השלב, עם ההצעה להריץ `dev-setup` (צעד 8 לסדר העבודה).
   `report review app command is Windows-only`: לא `dev-setup`, אלא הצעה בדוח לפתוח בריפו משימת `process` (`dev-issue`) לפקודה שרצה ב-Linux. השלב לא פותח אותה לבד.\
   `report issue forms not checked`: הטפסים נקראים בדרך של `dev-issue` ("Read first"), ולא נחשבים חסרים.

## מה דולב רואה
- **בדוח של השלב:** שורה לתוויות שנוצרו, הקישור ל-PR של היישור, ושורה לכל `report`.
- **ב-`/status`:** שורה אחת כשיש פער (`work_status.py`).
