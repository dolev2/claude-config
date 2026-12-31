# מפת הבעלים: איפה כתוב כל כלל

המפה היא לסוכנים. נקודת הכניסה לבני אדם היא העמוד "חייו של issue" (`issue-lifecycle.html`), שמפנה מכל כלל לקובץ הבעלים שלו.

לכל כלל בצינור יש קובץ בעלים אחד, ובו הנוסח המלא: הכלל, הנימוק והחריגים.
כל מקום אחר מפנה אליו בשם הקובץ, ולא מעתיק אותו (S-7.6, `~/.claude/docs/decisions/909-rule-one-place.md`).

**ארבעת המקומות, ומה כל אחד מחזיק:**
1. **קובץ הבעלים:** הנוסח המלא, עם הצעדים, הפקודות והחריגים.
2. **הסקיל:** מתי מפעילים את הכלל, הפקודה שהוא מריץ, ושורה שמפנה לבעלים.
3. **האפיון:** מה המשתמש רואה, מי מחליט ומה אסור, בלי פרטי מימוש (`docs/specs/README.md`, "מה, לא איך").
4. **התרשים ושני העמודים "חייו של issue":** שלבים, תוויות, שערים ומי מחליט. נושא אחר (תבנית, ציר git, ענן, כללי git) הוא שורה ותגית בעלים.

למה כך, ומה נדחה: `~/.claude/docs/decisions/152-one-owner-per-rule.md`, והסעיף שהוחלף בו (התרשים והעמודים): `909-rule-one-place.md`.

**שינוי בכלל מתחיל בקובץ הבעלים שלו.** מפנה שצריך יותר מהפניה (פקודה חדשה, צעד חדש) משתנה באותו PR.
**התרשים ושני העמודים משתנים רק כששלב, תווית, שער או מי שמחליט משתנה**, ולא בשינוי של צעד בתוך שלב (`.claude/CLAUDE.md` של claude-config).
כלל חדש שכתוב ביותר ממקום אחד מקבל שורה כאן.

| הכלל | הבעלים | מי מפנה אליו |
|---|---|---|
| פירוק ופיצול נפתחים בלי שאלת אישור, ומה נשאר שאלה (S-1.66) | `specs.md`, "אחרי המיזוג" | `dev-issue` צעד 1, `spec-breakdown.md`, `spec-pr-after-merge.md`, `dev-orchestrate` צעד 4, `orchestrate.md` ("באג, קישור או פיצול שבן מצא"), `orchestrate-spec.md` סעיף 7 |
| סוכן קורא מהאפיון רק את החלקים של המשימה, שורת "בריפו:" שלהם ותלות ישירה, ולא את כל הקובץ (S-7.5) | `specs.md`, "קריאת האפיון" | `issue-body.md` ("לפני שנוגעים"), `dev-plan` צעד 2, `dev-code` צעד 3, `dev-merge-review` שלב 2, `dev-spec` צעדים 2 ו-3, `spec_part.py` |
| מי פטור מאפיון: ריפו מסומן, משימת תהליך מחוץ ל-claude-config ומשימה ידנית (S-1.136) | `specs.md`, "מי פטור מאפיון" | `spec_exempt.py`, `spec_check.py`, `sprint_state.py`, `sprint_proposals.py`, `drift_check.py`, `dev-issue` צעדים 2 ו-3, `dev-plan` צעד 2, `dev-code` צעד 5, `dev-orchestrate` צעד 4, `orchestrate-spec.md` סעיף 4, `issue-body.md`, `ux.md`, `pipeline.md`, התרשים ושני העמודים |
| הורה נסגר כשהילד האחרון שלו נסגר, בכל דרך (S-1.108) | `specs.md`, "סגירת ההורה" | `dev-ship` צעד 8, `dev-orchestrate` צעד 2, `dev-next` צעד 1, `close_parents.py`, `dependencies.md`, התרשים ושני העמודים |
| issue אחד לכל חייו: PR האפיון כותב את מספר ההצעה, אחרי המיזוג ההצעה עוברת לתכנון או הופכת להורה, החסימות לא זזות, ההורה נסגר עם הילד האחרון, ומשימה קטנה ב-PR אחד (S-1.102) | `specs.md`, "ה-PR של האפיון", "משימה קטנה" ו"אחרי המיזוג" | `dev-spec` צעדים 4, 7, 8 ו-8b, `spec-pr-after-merge.md` (צעד 8 של `dev-ship`), `dev-issue` ("פירוק אפיון"), `dev-code` צעד 5 (סימון Done), `dev-orchestrate` צעדים 4 ו-6, `orchestrate-spec.md` סעיף 7, `sprint_proposals.py`, `spec_open_lines.py`, `dependencies.md`, התרשים ושני העמודים |
| היקף הספרינט: סריקה לא יוצאת מה-milestone הנוכחי, issue שדולב נקב בשמו מותר, Claude לא משייך milestone (חוץ מבאג ו-`process` בפתיחה, פירוק מהמתזמר, ו-milestone בלי מקור בפירוק או בפיצול שנפתחים בלי שאלה) | `pipeline.md`, "ספרינטים" | `dev-plan`, `dev-code`, `dev-next`, `dev-issue` |
| הצעה בבקלוג ששויכה ל-milestone של הספרינט היא הצעה מאושרת: בן אפיון ראשון בתור, אחד לכל ההצעות שמחכות וב-PR אחד (S-1.95, `specs.md`, "כמה הצעות ב-PR אחד"), והילדים שלה נכנסים לספרינט שלה (S-2.14) | `specs.md`, "מתי נכתב אפיון" | `orchestrate-spec.md`, `pipeline.md` ("ספרינטים"), `dev-orchestrate`, `dev-spec` צעד 1, `dev-issue` ("פירוק אפיון"), `dev-plan` צעד 2 |
| שער ה-WIP: `wip-limit` ומעלה ב-`status:in-review`, כולל PR שכבר נסקר; תיקון פטור; בן של המתזמר מדלג | `git-flow.md`, "כמה issues בריצה אחת" | `dev-code` שלב 1 (הפקודה), `orchestrate.md` (המתזמר בודק לפני בן קוד) |
| החלטה באה רק מדולב עצמו | `chat-decisions.md`, כלל 3 | `pipeline.md`, `dev-plan`, `dev-code`, `dev-ship` |
| המבחן של "דולב בצ'אט": `AskUserQuestion` בין הכלים של הסשן, בן של מתזמר לא עובר, ומה קורה כשלא עובר (S-1.70) | `chat-decisions.md`, "המבחן של 'דולב בצ'אט'" | `chat-decisions.md` כללים 5 ו-7, `dev-code` שלב 11, `dev-spec` צעדים 5 ו-9, `dev-plan` צעדים 7–8, `dev-ship` ("Relationship to dev-code" וצעד 8), `dev-next` צעד 4, `dev-issue` ("פירוק אפיון"), `follow-ups.md`, `specs.md`, `pipeline.md` |
| הבסיס שנטען בכל סשן: כלל סביבה נטען רק בסביבה שלו (hook), כלל של סוג קבצים לפי `paths:`, והפרטים שיצאו מהכללים (S-7.3) | `base-details.md` | `rules/`, `env/`, `hooks/env_rules.py`, `load_budget.py` |
| צעד 0 של סקילי `dev-*`: מה עושים עם הפלט של `pipeline_info.py` | `orient.md` | כל סקיל `dev-*` (שלב 0) |
| ההמתנה ל-CI אחרי דחיפה: `wait_ci.py`, מה כל תוצאה אומרת, דגל החיוב, CI אדום ואדום בבן של המתזמר, ומתי ממשיכים | `wait-ci.md` | `dev-code` שלב 10, `dev-spec` שלב 8 |
| המסירה של PR לדולב: התווית, התגובה ושורותיה, רישום הצריכה, הודעת הצ'אט, משימות ההמשך, הסוקר שלפני המיזוג וההרצה של S-3.13 | `handoff.md` | `dev-code` שלב 11, `dev-spec` שלב 9 |
| באג בלי Plan: ארבעת הצעדים לפני הקוד | `bug-without-plan.md` | `dev-code` שלב 3 |
| משימה קטנה: אפיון וקוד ב-PR אחד, מצב נדיר של `dev-spec` | `spec-small-task.md` | `dev-spec` שלב 8b |
| תוכנית שחוזרת: דולב ענה על השאלות, או שהחלק באפיון השתנה | `plan-revision.md` | `dev-plan` צעדים 2 ו-7 |
| בן של מתזמר אחרי התוכנית: הבדיקה לפני הקוד | `plan-child-before-code.md` | `dev-plan` צעד 8 |
| צעד משותף ומצב נדיר הם קובץ משלהם ב-`reference/`, ונקראים בצעד שלהם | `~/.claude/docs/decisions/873-step-files.md` (`docs/decisions/` בריפו) | `orient.md`, `wait-ci.md`, `handoff.md`, `bug-without-plan.md`, `spec-small-task.md`, `plan-revision.md`, `plan-child-before-code.md`, `spec-breakdown.md`, `spec-change-update.md`, `reviewer-merge.md`, `merge-review-spec.md`, `spec-pr-after-merge.md`, `protect-main.md` |
| ruleset `protect-main` בריפו ציבורי, דילוג בפרטי, ומענן הצעד עובר לדולב | `protect-main.md` | `dev-setup` צעדים 5 ו-7, `setup.md` |
| עובדות הסביבה בענן: GraphQL חסום, push שמוחק branch חסום, הרשת דרך proxy | `~/.claude/env/cloud.md` | `cloud.md`, `git-flow.md` |
| ריפו מותקן שחסר לו משהו מהצינור של היום: תוויות נוצרות מיד, קבצים ב-PR יישור אחד, וסדר העבודה מדווח (S-1.87) | `drift.md` | כל סקיל `dev-*` (שלב 0), `dev-setup` צעדים 0 ו-2 |
| פקודת הרמה לסקירה של Windows בלבד: פער של התקנה, והשורה הקבועה במסירה מענן (S-4.22) | `review-app.md` | `drift.md`, `drift_check.py`, `dev-code` שלב 10, `dev-setup` צעדים 0 ו-6 |
| אפליקציה לסקירה לכל branch: הרישום, מתי לא נוגעים באפליקציה אחרת, העצירה ומתי היא (S-4.24) | `review-app.md`, `review_app.py` | `dev-code` צעדים 10–12, `dev-ship` צעד 7, `handoff.md`, `wait-ci.md`, `git-flow.md` |
| סביבת ענן לכל ריפו: מה בסקריפט שלה, הטבלה של הסביבות, ושינוי בבלוק שמגיע לכולן אחרי מיזוג | `cloud.md`, "סביבה לכל ריפו" | `after-merge.md` ("עדכון הסקריפט של סביבות הענן" והשורה על הסשן הבא), `dev-ship` צעד 7 |
| תרגום פקודות `gh` בענן | `cloud.md`, "פקודות GitHub בסשן ענן" | כל סקיל `dev-*` (שלב 0) |
| צעדי git בענן: ה-branch של המשימה, בלי worktree, החלפת branch בעץ נקי, הניקוי אחרי מיזוג, שם הסשן | `git-flow.md`, "בסשן ענן" | `~/.claude/rules/git.md` (החריג), `cloud.md`, `dev-ship` צעד 7 |
| פקודות הבדיקה של claude-config | `.claude/CLAUDE.md`, "בדיקות" | `README.md` מחזיק עותק מלא בכוונה. בדיקה משווה את שניהם ל-`tests.yml` (`skills/dev-setup/scripts/test_doc_drift.py`) |
| בדיקה ידנית בדפדפן וצילומי מסך: Edge, Playwright, הרוחבים, הצילומים למסירה | `ux.md` | `~/.claude/rules/code-tests.md`, `tests.md`, `~/.claude/env/windows.md` (רק עובדות Edge), `~/.claude/env/cloud.md`, `dev-code` שלב 10 |
| פרסום מחדש של עמוד Artifact אחרי מיזוג: קריאה, השוואה, `publish` בלי `icon` ובלי `force`, השלד | `after-merge.md`, "פרסום מחדש של עמוד Artifact" | `.claude/CLAUDE.md` של claude-config (העמודים והקישורים), `~/.claude/rules/erd.md`, `dev-ship` |
| נוהל הסוקר שלפני המיזוג: הקריאה, הבדיקה, שלוש התוצאות והסימונים בסקירה, ומצב הסוקר של `dev-ship` (S-1.99) | `dev-merge-review` (`merge-review-spec.md` לבדיקה של PR אפיון) | `dev-ship` ("Reviewer mode"), `reviewer-merge.md`, `dev-code` שלב 11, `dev-spec` צעד 9, `dev-orchestrate` צעדים 4 ו-6, `orchestrate.md`, `review_marks.py` (הסימונים), `pipeline.md` ("מה הולך לדולב"), `chat-decisions.md`, `merge_route.py`, `usage.py`, התרשים ושני העמודים |
| אות המיזוג: בקשה מוקלדת של דולב, או אישור בחלון ההרשאה אחרי מסירה (S-3.13), מהמתזמר (S-2.18) או בשרשור של פרויקט (S-3.16), או מיזוג הסוקר שהשומר מכיר (S-3.15), או אישור קבוע בהוראות הפרויקט (S-3.17), על ה-issue הספציפי, וההרצה שפותחת את הסוקר (S-1.99) | `pipeline.md`, "הכללים שלא משתנים" | `chat-decisions.md` כלל 5, `dev-code`, `dev-merge-review`, `dev-ship`, `dev-spec`, `dev-orchestrate` צעד 6, `orchestrate.md` ("מיזוג"), `rules/git.md` |
| מה הולך לדולב למיזוג ומה לסוקר: `costs-money`, משימת המשך שלא הוחלטה, אין הערת מסירה, והסוקר (S-1.98) | `pipeline.md`, "מה הולך לדולב" | `dev-merge-review` (השערים והתוצאות), `merge_route.py` (הכלל, `route()`), `follow-ups.md` ("התגובה אחרי הבחירה"), `chat-decisions.md` כלל 5, `dev-code` שלב 11, `dev-ship`, `dev-orchestrate` צעד 6, `orchestrate.md`, `review_queue.py`, `dev-spec` צעד 9, התרשים ושני העמודים |
| מתי באג חוזר לתכנון מלא: מחיקה, שינוי חוזה או תלות חדשה | `specs.md`, "באג" | `dev-code` צעד 3, `issue-body.md` |
| issue אחד בכל ריצת קוד, והחריג של כמה משימות שתוכננו באותה ריצה | `git-flow.md`, "כמה issues בריצה אחת" | `dev-code`, `dev-plan` שלב 8, `after-merge.md` |
| התוכנית היא לא שער: תוכנית בלי שאלה מתחילה קידוד באותו סשן, שאלה פתוחה היא העצירה היחידה, ו-`status:waiting-approval` הישנה נקראת כמוכנה לביצוע (S-1.64) | `pipeline.md`, הפסקה "התוכנית היא לא שער" ואוצר המילים | `dev-plan` שלבים 7–8, `dev-code`, `dev-next` שלב 4, `chat-decisions.md`, `orchestrate.md`, `rank_issues.py` (`LEGACY_READY`), התרשים ושני העמודים |
| מחיקת branch אחרי מיזוג: ההגדרה של GitHub, בלי `--delete-branch`, ומה עושים כשהיא כבויה | `git-flow.md`, "מוסכמת branches ו-PR" | `dev-ship`, `dev-setup`, `cloud.md` (רק הפקודה ב-REST), `~/.claude/env/cloud.md` |
| `costs-money`: מה היא עושה, מי מוסיף ומי מסיר | `pipeline.md`, אוצר המילים | `dependencies.md` (רק ההשפעה על הדירוג), `dev-plan`, `dev-next`, `dev-orchestrate`, `dev-setup` |
| משימה מושהית שדולב ביקש במספר: שאלה בחלון לפני כל צעד, הסיבה מ-`pause_reason.py`, שלוש האפשרויות, ובלי חלון לא מתחילים (S-1.44) | `chat-decisions.md`, "משימה מושהית שדולב ביקש במספר" | `pipeline.md` (שורת `paused`), `dev-plan` שלב 1, `dev-code` שלב 2, `dev-next` שלבים 1 ו-3, התרשים ושני העמודים |
| משימות המשך במסירה: שני הסוגים, הכותרת הקבועה `#### משימות המשך`, השדות, הבדיקות לפני השאלה (משימה דומה, ספרינט לפי מטרה, המונה, S-1.83), ומה קורה להצעה (S-1.47) | `follow-ups.md` | `process-tasks.md` (משימת תהליך), `chat-decisions.md` (ההחלטה הרביעית), `orchestrate.md` (החוזה, סעיף 4), `dev-code` שלבים 10–11, `dev-orchestrate` שלב 5, `follow_ups.py` (הפירוק והמפתח, S-2.16), `sprint_growth.py` (המונה), `dev-issue`, התרשים ושני העמודים |
| מטרות הספרינט: התיאור של milestone כרשימה ממוספרת, ושורת "מטרה בספרינט" ב-issue (S-1.85) | `pipeline.md`, "מטרות הספרינט" | `dev-issue` (התבנית, צעד 3), `follow-ups.md` ("מה קורה להצעה"), `goal_line.py` (הבדיקה האחת, S-6.1), `sprint_goal_guard.py` (ההוראה בתגובה), `sprint_goal_fix.py` (השלמת שורה מסומנת, סעיף 7), `sprint_state.py` (`held_by_goal`), והסעיפים "Before routing" ב-`dev-next` ו-"Before dispatch" ב-`dev-orchestrate` |
| ה-diff של קובצי MD בהודעה שלפני אישור: שלושת המקומות, הפקודה, איפה בהודעה, התקרה של 150 שורות, ומה לא כלול (S-1.65) | `chat-decisions.md`, "ה-diff של קובצי MD בהודעה שלפני אישור" | `dev-spec` צעד 9, `dev-code` צעד 11, `dev-orchestrate` צעד 6, `md_diff.py` (הבלוקים והחיתוך) |
| תרחישי הסקילים בתוך ספרינט: לא רצים ב-PR אלא בסוף הספרינט, על מי הכלל חל, שלושת החריגים, ושורת המסירה (S-1.101) | `tests.md`, "תרחישי הסקילים" | `dev-code` שלבים 7 ו-11, `~/.claude/rules/code-tests.md` (שורת הטבלה), `.claude/CLAUDE.md` (החבילה המותנית), התרשים ושני העמודים |
| בדיקת הסתירות בסוף הספרינט: מתי היא רצה, הסוכנים, הרשימה, הבחירה של דולב, ומה שלא נבחר (S-7.7) | `sprint-end-audit.md` | `sprint-end-evals.md`, `dev-orchestrate` ("The end"), `instructions_audit.py` |
| ההרצה המלאה של תרחישי הסקילים בסוף הספרינט: מתי היא מגיעה, איך רצים, מה עושים בכל תוצאה, ובקשה בלי מתזמר (S-2.30) | `sprint-end-evals.md` | `dev-orchestrate` ("The end"), `tests.md`, `sprint_end_evals.py`, התרשים ושני העמודים |
| הרצות חוזרות של תרחישים: אחת אחרי השנייה, ו"לא יציב": נכשל במלאה ועבר בחוזרת בלי שינוי, עם הפניה ל-issue פתוח או משימת המשך (S-1.61) | `tests.md`, "תרחישי הסקילים" | `dev-code` שלבים 7 ו-11, `follow-ups.md` |
| `priority:high`: מה היא עושה, איפה היא בסדר, ושהיא מושמת ומוסרת רק בהחלטה של דולב (S-1.62) | `pipeline.md`, אוצר המילים | `dependencies.md` (רק ההשפעה על הדירוג), `dev-next`, `dev-setup`, התרשים ושני העמודים |
| `paused`: מה היא עושה, ושהיא מושמת ומוסרת רק בהחלטה של דולב, והסיבה בתגובה `סיבת השהיה:` | `pipeline.md`, אוצר המילים | `dependencies.md` (רק ההשפעה על הדירוג), `dev-next`, `dev-orchestrate`, `dev-setup` |
| קוד ווב לפי Modern Web Guidance: מתי חל, הפקודות בגרסה הנעוצה, נתוני השימוש כבויים, סתירה לנוהל היא שאלה, הסריקה במסירה בלבד, ושורת `מדריכי ווב:` (S-4.16) | `web-guidance.md` | `dev-code` שלבים 5 ו-11, `settings.json` (`DISABLE_TELEMETRY` וכלל ההרשאה; הגרסה נבדקת ב-`test_web_guidance_pin.py`, והכלל עובר את `hooks/test_settings_permissions.py` כפקודה נעוצה), `~/.claude/rules/code-react.md` |
| איפה המתזמר רץ (ענן, אפליקציה במחשב, ולא בטרמינל), ומה שונה במחשב: שורת הפתיחה, הפער, ההחלפה המקומית, וצעד שהכלי שלו רק בענן (S-2.19) | `orchestrate-local.md` | `dev-orchestrate` (Start, צעדים 2, 3 ו-7), `orchestrate.md`, `hooks/cloud_refresh.py` (`--report` במחשב), התרשים ושני העמודים |
| בן במחשב: העותק שלו (worktree מנותק מה-branch הראשי), השם שלו, איך המתזמר מוצא אותו, והמחיקה של העותק כשה-issue נסגר (S-2.20) | `orchestrate-local.md`, "פתיחת בן במחשב" | `dev-orchestrate` (Start, צעדים 1, 3, 4, 6 ו-The end), `orchestrate.md` ("פתיחת בן" והחוזה), `child_copies.py`, התרשים ושני העמודים |
| ספרינט מפרויקט של Claude, הפיילוט: התמונה משרשור, חוזה השרשור, המיזוג, וההוראות שהמתאם מקבל בהוראות הפרויקט (S-2.31) | `orchestrate-project.md` | `dev-orchestrate` (Where it runs), `chat-decisions.md` (המבחן של S-1.70) |
| הצריכה של כל שלב: הרישום בסוף כל שלב, נקודת ההתחלה, הדוח, והמתזמר והסקילים הקצרים לפי תקופה (S-1.103) | `usage.md` | `dev-spec` צעד 9, `dev-plan` צעד 8, `dev-code` צעד 11, `dev-ship` צעד 6, `usage.py` |
| המודל ורמת המאמץ של כל שלב: הטבלה, השדות בראש הסקילים כהעתק שלה, הבן, הסוכנים והמתזמר (S-1.104) | `models.md` | הראש של הסקילים `dev-spec`, `dev-plan`, `dev-code`, `dev-ship`, `dev-orchestrate` ו-`dev-next` (העתק שנשמר בבדיקה, `test_models.py`), `dev-code` שלבים 10–11, `dev-spec` צעד 9, `dev-orchestrate` (Start וצעדים 1, 2 ו-4), `orchestrate.md` ("פתיחת בן" ו"מצב בן"), `orchestrate-local.md` ("פתיחת בן במחשב"), `dev-plan` ו-`dev-code` שלב 3 (סוכן חיפוש), `usage.md`, `sprint_state.py`, `sprint_proposals.py` |
| ערכים שהצינור עובד לפיהם (בנים במקביל, שער ה-WIP, ריצת התכנון, ההמתנה לחפיפה, תקרות העלות והמדידה): הטבלה, והעתקים שלה שנשמרים בבדיקה (S-1.112) | `params.md` | `dev-plan` צעדים 1 ו-8, `plan-child-before-code.md`, `dev-code` שלב 1, `dev-orchestrate` צעד 4, `orchestrate.md` ו-`git-flow.md` (בלי מספר), `sprint_state.py`, `lookback.py`, `usage.py`, `evals/run.py`, ההעתקים ב-`COPIES` של `params.py` |
| שינוי ב-dolev2/.github לא נעשה מסשן ענן: התוכנית כותבת אותו מראש כצעד של דולב עם קישורים, והמסירה לא חוזרת עליו (S-4.20) | `cloud.md`, "שינוי ב-dolev2/.github" | `issue-body.md` ("פירוט טכני") |

**עותק מכוון** מסומן בטבלה, ונשמר בבדיקה ולא ביד (`skills/dev-setup/scripts/test_doc_drift.py`, שבודקת גם ששני העמודים "חייו של issue" באותו מבנה, ושכל קובץ `.md` וכל סקיל שהמפה מונה קיימים). היום יש שלושה: פקודות הבדיקה ב-`README.md`, והשדות `model` ו-`effort` בראש הסקילים, שנשמרים ב-`test_models.py`, והעתקי הפרמטרים של `params.md`, שנשמרים ב-`params.py check` (`test_params.py`).
