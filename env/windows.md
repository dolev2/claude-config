# סביבת העבודה: Windows

הכללים האלה נכונים לכל ריפו במחשב של דולב (Windows 11). בסשן ענן חל `env/cloud.md` במקומם.
ה-hook `hooks/env_rules.py` טוען את הקובץ שמתאים לסשן. מה חייב לעבוד גם מחוץ ל-Windows: `rules/code-general.md`.
`CLAUDE.md` של ריפו מוסיף רק את מה שספציפי לו (גרסת Python, החבילות, נתיבי הסקריפטים שלו), ולא חוזר עליהם.

## עברית בפלט
- **`PYTHONIOENCODING=utf-8` חובה כשמריצים Python שמדפיס עברית.**
  בלי זה ה-console של Windows נופל ב-`UnicodeEncodeError` או מדפיס סימני שאלה.
  בסשן של Claude Code הוא כבר מוגדר (`env` ב-`settings.json`). מגדירים אותו ידנית רק מחוץ לסשן, למשל בטרמינל או ב-Task Scheduler.

## סקריפטי PowerShell
- **קובץ `.ps1` עם עברית נשמר כ-UTF-8 עם BOM.**
  Windows PowerShell 5.1 קורא קובץ בלי BOM בקידוד המקומי, והעברית משתבשת.
  hook מוסיף את ה-BOM אחרי Write או Edit (`hooks/ps1_bom.py`). קובץ שנכתב דרך פקודת shell לא עובר דרכו, ושם הכלל עדיין חל.
- מריצים אותו עם `powershell -ExecutionPolicy Bypass -File <script>.ps1`, כי מדיניות ברירת המחדל חוסמת סקריפטים.

## מסמכים
- **אין pandoc ואין LibreOffice.** לא מתכננים המרה שנשענת עליהם.
- **Word COM רק לקריאה.** `ExportAsFixedFormat` ו-`SaveAs2` נתקעים ולא חוזרים (משימת תהליך מ-MirrorFit).
  יצירה ועריכה של `.docx` נעשות בספריית Python.

## רינדור
- **`node` זמין**, למשל לתרשימים.
- **HTML ל-PNG דרך Edge במצב headless.** `msedge.exe` לא ב-PATH: הנתיב `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`.
  הפקודה המלאה, עם הדגלים והרוחב: `skills/dev-setup/reference/ux.md` ("צילומים למסירה"). כאן רק עובדות הסביבה.
  **אותה פקודה מכל מעטפת, גם מ-Git Bash:** היא מחכה ש-Edge יסיים.
  הרצה ישירה של `msedge.exe` מ-Git Bash חוזרת מיד, בלי תמונה (`ux.md`).
  בלי `--user-data-dir` נפרד, Edge שכבר פתוח בולע את הקריאה ולא נוצרת תמונה.
  **מתאים לצילום ברוחב מחשב בלבד.** `--window-size` קובע גודל חלון ולא viewport.
  ברוחב 375 העמוד מוצג רחב יותר, ונראה כאילו הוא גולל הצידה.
  לכן רוחב טלפון נבדק בדפדפן המובנה, ובמחשב אין צילום טלפון במסירה (`ux.md`).
- **עמוד HTML סטטי בדפדפן המובנה:** הדפדפן לא פותח `file://`.
  1. מגישים את התיקייה ב-`python -m http.server <port> --bind 127.0.0.1 --directory <תיקייה>`, כתצורה ב-`.claude/launch.json`, ואז `preview_start`.
  2. `preview_start` קורא את `launch.json` מהתיקייה הראשית של הסשן, לא מה-worktree.
     ב-`~/.claude` הקובץ מותר, כי `.gitignore` מחריג אותו (`/.claude/*`). בריפו אחר: מוודאים שהוא לא נכנס ל-git.
  3. הוא מחזיק נתיב מוחלט, ולכן מוחקים אותו בסוף.
