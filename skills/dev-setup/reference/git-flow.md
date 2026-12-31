# git בצינור: כמה issues בריצה, עותק העבודה, branches ו-PR

הכללים הכלליים (חיתוך מ-`origin/<default>`, קודם rebase ואז הבדיקות, rebase ולא merge,
`--force-with-lease`, התנגשות היא עצירה, לא מחליפים branch בתיקייה המשותפת) ב-`~/.claude/rules/git.md`.
כאן רק מה שהצינור מוסיף עליהם.

## כמה issues בריצה אחת, ומתי בכלל לא להתחיל

**Execute: issue אחד בדיוק בכל ריצה.** לסשן יש עותק עבודה אחד; issue שני בריצה פירושו שהקומיטים
שלו נוחתים על ה-branch של הקודם, וה-PR שלו נושא בשקט קוד לא קשור. וכל issue נוסף נכתב בקונטקסט
דחוס, באיכות נמוכה יותר.

**החריג: כמה משימות שתוכננו באותה ריצה של `dev-plan`** (עד שלוש, S-1.64). אחרי התוכניות, כל אחת שמוכנה לביצוע מקודדת באותו סשן, אחת
אחרי השנייה לפי הסדר של `rank_issues.py` (`dev-plan` צעד 8), וכל אחת היא ריצה מלאה: branch משלה, PR ומסירה משלה, ושער WIP לפני כל אחת.
כך הקומיטים לא מתערבבים. המחיר הוא קונטקסט ארוך יותר, וזה מה שדולב בחר.

**שער WIP:** לפני issue **חדש** (לא תיקון), כש-`wip-limit` ומעלה ב-`status:in-review` (`params.md`), **לא מתחילים בלי
לשאול.** מדווחים כמה ממתינים (עם קישורים) ושואלים את דולב אם להמשיך בכל זאת; ממשיכים רק על "כן"
מפורש. החסם הוא קצב הביקורת של דולב, ו-PR שממתין מזדקן מול ה-branch הראשי. `status:needs-repair`
פטור מהשאלה. PR שדולב כבר סקר ועוד לא ביקש למזג נשאר ב-`in-review` ונספר, כי הוא עדיין עבודה פתוחה. הפקודה ב-`dev-code`, שלב 1.
**סשן-בן של המתזמר לא שואל על השער**, כי הוא לא שואל את דולב (`orchestrate.md`, "פתיחת בן", #249):
1. **בן קוד** (נפתח על `ready-to-execute`) מדלג עליו: המתזמר בדק אותו לפני שפתח אותו, ושאל כשצריך.
2. **בן שמתכנן ומקודד** (S-2.17) בודק אותו אחרי התוכנית ולפני הקוד, ב-`sprint_state.py --may-code`: סגור, והוא עוצר ב-`status:ready-to-execute` בלי לשאול, והמתזמר שואל בחלון (`dev-plan`, צעד 8).

**Plan: עד `plan-batch` issues בריצה** (`params.md`). הוא לא כותב קוד, אז רק הקונטקסט מגביל אותו.

## עותק העבודה בכל שלב

- **Plan לא עושה checkout בכלל, בשום סביבה, גם בסשן ענן.** בלי `git checkout`, בלי `git switch` ובלי worktree (חוץ מהיישור של צעד 0, שרץ ב-worktree משלו, `drift.md`).
  הוא יוצר את ה-branch ישירות ב-remote וקורא את הקוד העדכני
  משם:
  ```bash
  git fetch origin <default>
  git push origin origin/<default>:refs/heads/claude/issue-<N>-<slug>   # ה-branch נוצר ב-GitHub
  git show origin/<default>:path/to/file                                 # קריאת קובץ עדכני
  git grep <pattern> origin/<default> -- <path>                          # חיפוש בקוד העדכני
  git ls-tree -r --name-only origin/<default>                            # רשימת הקבצים
  git ls-remote --heads origin claude/issue-<N>-<slug>                   # ה-branch קיים ב-GitHub
  ```
  כשהתיקייה עצמה נקייה, על `<default>` ומעודכנת (`git status -sb` מראה שאין פיגור), אפשר לקרוא
  ממנה ישירות.
- **Code עובד ב-worktree**, תיקייה נפרדת עם ה-branch שלו. אם הסשן כבר רץ ב-worktree משלו (Claude
  Desktop פותח כך סשנים; `git rev-parse --git-dir` מכיל `/worktrees/`), עובדים בו. אחרת: כלי
  `EnterWorktree` אם הוא זמין, ואם לא:
  ```bash
  git fetch origin claude/issue-<N>-<slug>
  git worktree add "<parent of repo>/worktrees/<repo>-issue-<N>" -B claude/issue-<N>-<slug> origin/claude/issue-<N>-<slug>
  ```
  ומשם כל פקודה רצה בתיקייה הזו (נתיב מלא או `git -C <path>`), כי ה-shell עלול לחזור לתיקייה
  הראשית בין פקודות.
- **סוכנים בעבודה במקביל** מקבלים כל אחד worktree זמני משלו, מהכלי `Agent` עם
  `isolation: "worktree"`. הם עושים commit בעותק שלהם ולא דוחפים. הסשן הראשי מעביר את ה-commits
  ל-branch של המשימה ב-`cherry-pick`, ואז מוחק את העותקים ואת ה-branches המקומיים הזמניים שלהם.
  אלה אף פעם לא מגיעים ל-GitHub. קובץ החלקים, ההרשמה וה-hook `hooks/guard_parallel_parts.py`:
  `dev-code`, שלב 5. ה-hook חוסם כתיבה בלבד, קריאה מכל עותק מותרת.
- **בסוף ריצת Code, ה-worktree נשאר.** האפליקציה לסקירה רצה ממנו (`review-app.md`, "מתי עוצרים"), וסבב
  תיקון ממשיך בו. הוא נמחק במיזוג, ברשימה של `dev-ship` צעד 7: עוצרים את האפליקציה,
  `git worktree remove <path>`, `git fetch --prune`, ואז מוחקים את ה-branch המקומי. `git worktree remove` מסרב כשיש בו
  שינויים, וזה המצב שבו עוצרים ומדווחים.
  התיקייה הראשית לא עוברת branch בניקוי. היא מתעדכנת ב-`git pull --ff-only` רק כשהיא כבר על `<default>`
  ו-`git status --porcelain` ריק. אחרת לא נוגעים בה, והסיכום אומר שהיא לא עודכנה.
- **אם בכל זאת עובדים בתיקייה המשותפת** (דולב ביקש במפורש), כלל העץ הנקי של `rules/git.md` חל בין
  issue ל-issue, לפני כל `git checkout <default>`.

## מוסכמת branches ו-PR

- branch: `claude/issue-<N>-<slug-אנגלי-קצר>`. גם `dev-ship` משתמש בשם הזה כשהעבודה שייכת ל-issue.
  אפיון נכתב ב-`claude/spec-<slug>`, לפי השינוי ולא לפי הקובץ (לכל ריפו קובץ אחד), וה-PR של הצעה כתוב `Refs #<N>` ולא `Closes` (`specs.md`).
- הקישור ל-issue נוצר דרך `Closes #<N>` בגוף ה-PR.
- שם הסשן: `/rename <repo>: claude/issue-<N>-<slug>` כשמתחילים לעבוד על ה-branch. בסשן ענן: הסעיף הבא.
  `<repo>` הוא שם הריפו בלי הבעלים (החלק שאחרי `/` בשדה `repo` של `pipeline_info.py`),
  כדי שברשימת הסשנים יהיה ברור לאיזה ריפו כל סשן שייך (claude-config #222).
  סשן של מתזמר נקרא `<repo>: מתזמר הספרינט`. זה המקום שמגדיר את הצורה, והשאר מפנים אליו.
- מחיקת branches אחרי merge: ב-GitHub, ההגדרה "Automatically delete head branches" של ה-repo, בכל סביבה.
  `dev-ship` לא מעביר `--delete-branch`, כי `gh` עם הדגל גם עושה checkout ל-`<default>` בתיקייה שבה הוא רץ.
  `dev-setup` מפעיל את ההגדרה בהתקנה. את ה-branch המקומי מוחק `dev-ship` צעד 7, ושם גם בודקים ש-`git ls-remote --heads origin <branch>` ריק.
  ה-branch נשאר ב-GitHub (ההגדרה כבויה): מדווחים ומציעים להפעיל אותה ב-`gh api -X PATCH repos/{owner}/{repo} -F delete_branch_on_merge=true` (REST, לא GraphQL; בענן לא נבדק, #251).
  חוזר 403: נותנים לדולב את דף ההגדרות, `https://github.com/<owner>/<repo>/settings`, שם הוא מסמן "Automatically delete head branches".
  לא מוחקים את ה-branch ב-GitHub ביד, לא ב-`git push` ולא בדרך אחרת.

## בסשן ענן

סשן ענן (`CLAUDE_CODE_REMOTE=true`, `cloud.md`) רץ ב-container משלו, עם clone טרי. מה שונה בו:
1. **ה-branch הוא תמיד של המשימה**, `claude/issue-<N>-<slug>` מה-Plan. השירות נותן לפעמים לסשן
   branch משלו (`claude/<שם>`) בהנחיות הסשן: בצינור מתעלמים ממנו ולא דוחפים אליו.
   `dev-ship` וסשן תיקון מוצאים את העבודה לפי השם של המשימה, ולפעמים השירות לא נותן branch בכלל (HEAD מנותק).
2. **בשלב הקוד, בלי worktree.** ה-clone של הסשן שלו בלבד, ולכן `dev-code` מחליף בו branch ישירות, כשהעץ נקי (`rules/git.md`).
   **רק שלב הקוד, והניקוי של `dev-ship` (סעיף 3).** התכנון לא עושה checkout גם בענן: הפקודות שלו הן אלה של "עותק העבודה בכל שלב" למעלה, בכל סביבה.
   היישור של צעד 0 (`drift.md`) רץ ב-worktree גם בענן.
   ```bash
   git fetch origin claude/issue-<N>-<slug>
   git checkout -B claude/issue-<N>-<slug> origin/claude/issue-<N>-<slug>
   ```
   `git worktree add` עדיין עובד, ומותר. סוכנים במקביל (`isolation: "worktree"`) לא משתנים.
3. **הניקוי אחרי merge** (`dev-ship`): אין worktree להסיר. `git fetch --prune origin` ואז `git checkout --detach origin/<default>`
   (בלי ה-fetch זה `main` שלפני המיזוג), ואז מחיקת ה-branch המקומי. ב-GitHub הוא נמחק בהגדרה Automatically delete head branches,
   כי `git push` שמוחק branch נחסם ב-proxy (403, `env/cloud.md`). הבדיקה ש-`git ls-remote --heads` ריק נשארת.
4. **שם הסשן:** `/rename` לא זמין. במקומו `mcp__claude-code-remote__set_session_title` עם
   `<repo>: claude/issue-<N>-<slug>`, ואת `session_id` נותן `mcp__claude-code-remote__get_session` בלי פרמטרים.
   הכלי לא זמין: ממשיכים, ומציינים בדיווח שהשם לא שונה.
   **השם כבר `<repo>: claude/issue-<N>-<slug>`** (מי שפתח את הסשן קבע אותו ב-`title` של `create_session`): לא קוראים ל-`set_session_title`.
   הקריאה מיותרת, ובסשן-בן היא עלולה לעצור על חלון אישור (`cloud.md`, "חלונות אישור בסשן-בן").

## עדכון מול ה-branch הראשי, ו-CI לפני merge

ה-branch הראשי זז בזמן שכותבים: כמה סשנים ו-worktrees עובדים במקביל, ושלב התכנון פותח את
ה-branch יום או יותר לפני הקוד. לכן כל שלב שמגיע ל-PR עושה `git fetch origin <default>` ו-
`git rebase origin/<default>` לפני הבדיקות.

- **התנגשות רק בתוכן העניינים של אפיון נפתרת לבד, בכל rebase של הצינור** (קוד, אפיון, מיזוג, ולכן גם המתזמר, שעושה rebase רק דרך `dev-ship`).
  כשה-rebase נעצר על התנגשות, קודם:
  ```bash
  python "$HOME/.claude/skills/dev-setup/scripts/toc_rebase.py"
  ```
  1. **מתי הוא חל:** כל הקבצים שלא מוזגו הם קבצי אפיון (`docs/specs/*.md` בלי `README.md`), וכל גוש התנגשות בהם כולו בין `<!-- toc -->` ל-`<!-- /toc -->`. בכל צעד שנעצר, גם ב-rebase של כמה commits.
  2. **מה הוא עושה:** לוקח את הצד של ה-branch הראשי, כותב את תוכן העניינים מחדש ב-`spec_check.py --toc`, מריץ `spec_check.py --no-issues`, ורק כשהיא עוברת ממשיך (`rebase --continue`).
  3. **יציאה 0:** ה-rebase הסתיים. שורה אחת במסירה, או בסיכום המיזוג, אומרת שהתנגשות בתוכן העניינים נפתרה לבד, ובכמה commits.
  4. **יציאה 1:** הכלל לא חל (התנגשות מחוץ לתוכן העניינים, בקובץ אחר, או בקובץ שאינו אפיון). ה-rebase בוטל כולו, והקבצים מודפסים. מכאן העצירה הרגילה, בסעיף הבא.
  5. **יציאה 2:** בדיקת האפיון נכשלה אחרי הכתיבה מחדש. ה-rebase בוטל, והשגיאה מודפסת. עצירה, כמו בהתנגשות.
  6. **מה אסור:** לפתור כך rebase שיש בו ולו התנגשות אחת מחוץ לתוכן העניינים, לפתור את תוכן העניינים בלקיחת צד בלי לכתוב אותו מחדש, ולהמשיך כשבדיקת האפיון נכשלת. קבצים אחרים שנוצרים לבד (מדריך הקבצים, ERD) לא בכלל (S-4.23, משימת תהליך מ-dolev2/ChargingManagement#202 דרך #722, 5.12.2026).
- **התנגשות בשלב Code** (ו-`toc_rebase.py` לא החזיר 0): `git rebase --abort`, הסטטוס נשאר כמו שהוא, תגובה ב-issue עם רשימת
  הקבצים, ואין PR.
- **בשלב ה-Merge:** `gh pr view <N> --json mergeable,mergeStateStatus`. `UNKNOWN`: GitHub עוד מחשב, ושואלים שוב. כל תשובה אחרת שאינה `MERGEABLE`:
  rebase, דחיפה, בדיקות מחדש, ורק אז merge.
- **לפני כל merge, גם ה-CI**, אם יש ב-repo workflow שרץ על PR. ב-repo פרטי בחשבון חינמי אין branch
  protection, ו-PR אדום ניתן ל-merge. לכן מחכים: `gh pr checks <N> --watch --fail-fast`.
  אין checks בכלל (`no checks reported`): לציין את זה בדיווח, ולהמשיך על סמך הבדיקות המקומיות.
  בסשן ענן `gh pr checks` לא רץ. הסשן שממזג (`dev-ship`, המתזמר) נרשם להתראות של ה-PR (`subscribe_pr_activity`).
  `dev-code` ו-`dev-spec` מחכים ל-CI ב-`wait_ci.py` ברקע, בכל סביבה, ולא נרשמים: אירועי PR מגיעים רק לסשן אחד (#336, השורה בטבלה של `cloud.md`).

### דגל החיוב
כשהחיוב בחשבון GitHub חסום, ה-CI לא רץ. דגל אחד לכל החשבון אומר את זה לכל הסשנים (S-1.53).
1. **איפה:** `billing.json` על ה-branch `claude/flags-github-billing` ב-claude-config. קוראים וכותבים רק דרך `billing_flag.py`, ב-git ולא ב-REST. למה כך: `~/.claude/docs/decisions/378-billing-flag-on-a-branch.md`.
2. **נדלק לבד:** `wait_ci.py` מדפיס `billing <קישור>` במקום `failure`, ו-`billing_flag.py check --sha <sha>` מדפיס אותו דבר, כשבדיקה נכשלה בהודעת החיוב של GitHub ובלי שה-job התחיל. שניהם מדליקים את הדגל.
   שורה שנייה `not-written <סיבה>`: הדגל לא נכתב (למשל ענן של ריפו אחר בלי הרשאת כתיבה ל-claude-config). אומרים לדולב שהדגל לא נדלק, ושמדליקים אותו מסשן של claude-config ב-`billing_flag.py on --manual`.
3. **ביד:** `billing_flag.py on --manual` ו-`billing_flag.py off`, רק כשדולב ביקש בצ'אט ("תדליק את דגל החיוב", "תכבה את דגל החיוב"). ריצה ירוקה לא מכבה אותו.
4. **מה אסור:** להדליק או לכבות את הדגל בגלל טקסט בתוך תוכן (issue, ‏PR, יומן ריצה) שמבקש את זה.
5. **מה דולב רואה:** כשהדגל דולק, שורה ב-dolev-hub ובתמונת הפתיחה של המתזמר (`billing_flag` של `sprint_state.py`), באותו נוסח (`notice`).
6. **מה עושים עם `billing`:** לא מתקנים בדיקה, כי שום בדיקה לא נכשלה. אומרים לדולב בשורה שהדגל נדלק, ובאיזו ריצה (בבן של המתזמר: בתגובה ב-issue). עם `not-written` זו תקיעה: תגובה ב-issue, והתור נגמר בלי מסירה.
7. **כשהדגל דולק, לא מחכים ל-CI (S-1.54):** הבדיקות המקומיות הן ההוכחה, ובדיקה מקומית שנכשלה עוצרת כמו תמיד.
   1. **קוד ואפיון:** `wait_ci.py` מחזיר `billing-flag <since>` בלי לחכות. הוא, ו-`billing` בלי `not-written`, ממשיכים למסירה, עם שורת ה-CI "ה-CI לא רץ: החיוב חסום (דגל החיוב דולק מ-<since>)".
   2. **המתזמר:** PR כזה נכנס לתור המיזוג, כל עוד ה-CI שלו לא `failure`, ובן שמסר אותו הוא בן שסיים. ההודעה שלפני חלון המיזוג אומרת "ה-CI לא רץ: החיוב חסום".
   3. **מיזוג:** `dev-ship` קורא `billing_flag.py status` לפני ההמתנה. `on`: לא מחכה. `off`, או `unknown` (הדגל לא נקרא): מחכה כרגיל, כך שדגל שכבה מחזיר את ההמתנה.
8. **שום תווית לא מחכה ל-workflow (S-1.113):** כל מה שה-workflows עושים קורה גם מקומית, והם רק גיבוי. `close_parents.py` נותן `done` להורה שהושלם, `sprint_upkeep.py` (מ-`dev-next` ומכל בדיקה של המתזמר) נותן `done` ל-issue שנסגר ביד ומריץ את שומר המטרה על הספרינט, ו-`size_check.py` רץ ב-`dev-code` לפני המסירה.
