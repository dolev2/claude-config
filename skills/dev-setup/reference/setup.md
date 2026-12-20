# התקנה ותחזוקה של הצינור

מה ש-`dev-setup` מתקין, ולמה. הסקילים האחרים לא צריכים את הקובץ הזה בזמן ריצה.

## האוטומציות ב-GitHub Actions

| מנגנון | מתי | מה עושה | טוקן |
|---|---|---|---|
| `close-out.yml` | issue נסגר | קורא ל-action המשותף ב-`claude-config`; issue של הצינור שנסגר כהושלם (`COMPLETED`) מקבל `status:done` במקום תווית הסטטוס שלו. נסגר כ-not planned: התווית לא משתנה | `GITHUB_TOKEN` |
| `open-questions-gate.yml` | כל נגיעה ב-`status:in-review` או ב-`status:done`, וגם עריכת גוף | קורא ל-action המשותף ב-`claude-config`; מתריע על שאלה פתוחה, ומסיר את התווית לבד כשכולן מסומנות | `GITHUB_TOKEN` |
| `sprint-goal-guard.yml` | issue נכנס לספרינט, יוצא ממנו או נערך, הוספה או הסרה של התווית `bug` או `process`, וגם שינוי בספרינט עצמו | קורא ל-action המשותף ב-`claude-config`; בודק את שורת "מטרה בספרינט" של ה-issue מול מטרות הספרינט, ומסמן `needs:sprint-goal` כשהיא חסרה או לא תקינה | `GITHUB_TOKEN` |

## התוויות הן מקור האמת, ואין לוח

- **התוויות הן מקור האמת.** זה מה ש-Claude קורא וכותב, תמיד. כדי לשנות מצב של משימה משנים תווית.
- **אין לוח Project** (S-1.60). דולב רואה את העבודה ב-dolev-hub, או ב-GitHub עצמו. למה כך: `~/.claude/docs/decisions/401-no-project-board.md`.
- **השער לא רץ על `status:done` ש-`close-out` מוסיף:** תווית ש-`GITHUB_TOKEN` מוסיף לא מפעילה workflow אחר. השאלות הפתוחות נבדקות ממילא לפני המיזוג (`dev-ship`, שלב 4c).
- **ריפו שהותקן עם לוח** מקבל את הורדת הלוח ב-`dev-setup`, שלב 4 (`board.md`).
  עד אז ה-`sync-project.yml` שלו קורא ל-`actions/project-sync`, שנשאר רק כשכבת תאימות: הוא מריץ את `close-out` ולא נוגע בלוח.
  כשאף ריפו כבר לא מחזיק `sync-project.yml`, מוחקים את התיקייה.

**סמן ישן** (`<!-- <name>-sync: ... -->`) שנשאר בגוף של issue מלפני #111 הוא הערה מתה: אף אחד
לא קורא אותו.

## טפסי ה-issues: עותק אחד ב-dolev2/.github

הטפסים (`task.yml`, `bug.yml`, `config.yml`) גרים רק בריפו הציבורי `dolev2/.github`, בתיקייה
`.github/ISSUE_TEMPLATE/`. GitHub מציג אותם בכל ריפו של החשבון שאין לו תיקיית
`.github/ISSUE_TEMPLATE` משלו, גם בריפו פרטי. `pipeline_info.py` מדווח מאיפה הטופס נקרא, תחת
`issue_forms`.

הכותרות בטפסים הן חוזה: `dev-plan` כותב לסעיף Plan, והשער קורא את "שאלות פתוחות". שינוי בטופס
מגיע לכל הריפואים מיד. שינוי בכותרת מחייב עדכון של מסמכי הצינור ושל הסקילים באותו זמן.

**`issue_forms` הוא `unknown (no access from this session)`** (סשן ענן): זה לא מקום. ה-API לא מגיע ל-`<owner>/.github`, ולכן משכפלים אותו לקריאה בלבד:
`git clone --depth 1 https://github.com/<owner>/.github <scratchpad>/owner-github` (ה-proxy של git מגיש ריפו ציבורי בלי לצרף אותו).
בודקים בדיסק את `.github/ISSUE_TEMPLATE/` של הריפו עצמו, ומחליטים לפי ארבעת המקרים של `dev-setup` שלב 3.

**ריפו עם תיקיית `ISSUE_TEMPLATE` משלו מאבד את כל הטפסים המשותפים**, לא רק את הקובץ שהוא דורס.
לכן אין טפסים מקומיים באף ריפו.

**הריפו חייב להישאר ציבורי.** מריפו `.github` פרטי GitHub לא מגיש ברירות מחדל.

**כל תווית שטופס מוסיף חייבת להיות קיימת גם ב-`dolev2/.github`**, ולא רק בריפו שבו נפתח ה-issue
(התיעוד של GitHub). כרגע: `task`, `bug`, `status:explore`, `status:ready-to-execute`.
תווית חדשה בטופס נוצרת שם באותו שינוי: `gh label create <name> -R dolev2/.github`.

בטפסים אין שדה אזור: טופס אחד משרת את כל הריפואים, והאזור הוא תווית `area:*` בלבד. issues ישנים
שומרים את הכותרות שנפתחו בהן (סעיף `אזור`, ובריפו business-plan-generator כותרות באנגלית).

## שער השאלות הפתוחות: עותק אחד

מה השער בודק: `issue-body.md`.

**לשער יש עותק אחד.** הסקריפט והבדיקות שלו גרים ב-`claude-config`, ב-
`skills/dev-setup/actions/open-questions-gate/`. כל ריפו מחזיק רק workflow קצר שקורא ל-
`dolev2/claude-config/skills/dev-setup/actions/open-questions-gate@main`. הנתיב כולל `skills/` כי
הריפו `claude-config` הוא התיקייה `~/.claude` כולה.
הסקריפט קורא את השאלות דרך הכלל המשותף, `skills/dev-setup/scripts/open_questions.py` (S-1.75), ולכן שינוי שם או מקום שלו שובר את השער בכל הריפואים יחד.

תיקון שנכנס ל-main כאן מגיע לכל הריפואים מיד, ותקלה שנכנסת לשם שוברת את כולם יחד; לכן הבדיקות
ב-CI.

`claude-config` ציבורי, ולכן ה-action זמין מכל ריפו בלי הגדרת גישה. אם הוא יהפוך לפרטי, כל ריצה נופלת ב-"Unable to resolve action".

## Netlify: deploy רק כשהאתר משתנה

כל deploy ב-Netlify עולה 15 קרדיטים, ולצוות יש 300 בחודש. ב-repo עם הצינור רוב המיזוגים נוגעים
רק ב-workflows, במסמכים ובהגדרות של Claude, ובלי כלל דילוג כל אחד מהם הוא deploy (claude-config #50).

לכן `netlify.toml` של כל repo מחזיק `build.ignore`: פקודת `git diff --quiet` על קבצי האתר בלבד.
יציאה 0 מדלגת על ה-deploy.

לכלל יש שתי צורות, לפי איפה שהאתר יושב, ושתיהן בתבנית `dev-setup/templates/netlify.toml`. התבנית
לא מועתקת בשלמותה: לכל אתר `publish` ו-headers משלו.

`pipeline_info.py` מדווח תחת `netlify` על repo שיש בו `netlify.toml` בלי הכלל. כך גם repo שהותקן
לפני הכלל מתגלה, בתחילת כל ריצה של `dev-*`.

## הגנה על ה-branch הראשי

בלי הגנה, כל סשן יכול לדחוף ישר ל-branch הראשי, לדרוס או למחוק אותו, גם בכלים שאף hook לא תופס (כלי ה-MCP שכותבים קבצים). ב-claude-config הנזק מוכפל: `cloud_refresh.py` מושך את `main`, כולל ה-hooks, לכל סשן ענן (claude-config #162).
לכן ריפו ציבורי מקבל את ה-ruleset `protect-main` (`templates/ruleset-main.json`): חובת PR בלי אישור סוקר (דולב לא יכול לאשר PR שלו), בלי force push, בלי מחיקה, ו-squash בלבד (`rules/git.md`). מסשן ענן ה-proxy חוסם את הכתיבה, והצעד עובר לדולב. הצעדים: `protect-main.md`.
ריפו פרטי בחשבון החינמי של GitHub לא יכול לקבל ruleset, ולכן `dev-setup` מדלג עליו, וה-hooks הם ההגנה שם.

## lint: עותק בכל repo, לא הגדרה מרכזית

ruff ו-eslint אוכפים את נהלי הקוד ב-`~/.claude/rules/` במה שמכונה יודעת לבדוק. גודל קובץ ופונקציה,
docstrings ו-design tokens נשארים לסקירה.

ההגדרות גרות כתבניות ב-`dev-setup/templates/`, וכל repo מחזיק עותק. ruff לא קורא הגדרות מכתובת,
הרצה מקומית צריכה את הקובץ בתוך ה-repo, ושינוי מרכזי היה צובע את ה-CI של כל ה-repos באדום בבת
אחת. ההחלטה והחלופות: claude-config #21.

**שורת הסימון.** בכל עותק, מעל השורה `# --- local ---` (או `// --- local ---`) הקובץ זהה לתבנית,
ומתחתיה רק מה שספציפי ל-repo. `lint_check.py` משווה רק את החלק העליון, ומדווח `differs` כשהוא
שונה. ב-`ruff.toml` כל המפתחות מנוקדים (`lint.select = ...`), בלי כותרות `[table]`, כדי שמפתח
מקומי בסוף הקובץ לא ייפול לתוך טבלה שנפתחה מעליו.

**בדיקת מדריך הקבצים** לא עובדת בשיטה הזו: עותק אחד משותף, שה-CI מפעיל דרך action
וההרצה המקומית מריצה מ-`~/.claude`, והחריגים של כל repo בקובץ טקסט בתוכו.
ההחלטה והחלופות: `docs/decisions/668-shared-file-guide-check.md`.

**repo קיים** מקבל את ה-lint במשימה משלו (למשל CRM #66), כי רוב העבודה היא תיקון הקוד שכבר כתוב בו.
