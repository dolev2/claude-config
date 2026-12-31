# תרשים הצינור

```mermaid
---
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TD
    PROP(["דולב פותח הצעה בבקלוג<br/>status:backlog<br/>ב-milestone Triage"]):::human
    PROP --> SPASK(["דולב מבקש אפיון להצעה<br/>או משייך אותה ל-milestone של הספרינט<br/>זה האישור שלה"]):::human
    SPASK --> SPEC

    subgraph SG["שלב האפיון — לפני התכנון"]
      SPEC["dev-spec<br/>כותב את האפיון כ-PR<br/>כמה הצעות: PR אחד"]:::routine
      SPEC -. "משימה קטנה" .-> SSMALL["dev-spec ממשיך באותו PR<br/>תוכנית, קוד ובדיקות"]:::routine
      SPEC --> SREV(["מי ממזג<br/>הסוקר שלפני המיזוג, או דולב<br/>המיזוג הוא האישור של המה"]):::human
      SREV --> SSHIP["dev-ship<br/>ההצעה לא נסגרת במיזוג"]:::routine
      SSHIP --> SPARTS{"כמה חלקים<br/>מצביעים על ההצעה"}:::gate
      SPARTS -- "אחד" --> SONE["אותו issue<br/>status:backlog → status:explore"]:::routine
      SPARTS -- "כמה" --> SPARENT["ההצעה הופכת להורה<br/>ילד לכל חלק, בלי שאלת אישור<br/>נסגר עם הילד האחרון"]:::routine
    end

    SONE -- "status:explore" --> PLAN
    SPARENT -- "כל ילד: status:explore" --> PLAN
    SSMALL -- "המסירה של dev-code" --> REV

    START(["דולב פותח משימה חדשה<br/>task / bug"]):::human
    START --> L0["התווית נקבעת אוטומטית<br/>task → status:explore<br/>bug → status:ready-to-execute"]:::auto

    START -.-> GUARD["שומר מטרת הספרינט<br/>שורת מטרה לא תקינה: needs:sprint-goal<br/>issue מסומן לא יוצא לתכנון או לקוד"]:::auto
    GUARD -.-> FIXGOAL["dev-next והמתזמר משלימים את השורה<br/>אין מטרה שמתאימה: שאלה בחלון"]:::gate
    FIXGOAL -.-> PLAN
    FIXGOAL -.-> RDY

    L0 -- "task" --> PLAN
    L0 -- "bug" --> RDY

    subgraph PG["שלב התכנון — סשן מקומי או ענן"]
      PLAN["dev-plan<br/>עד 3 פריטים בכל ריצה"]:::routine
      PLAN --> PBLK{"חסום ע״י issue פתוח<br/>Blocked by"}:::gate
      PBLK -- "כן" --> PBSKIP(["מדלג עליו ומדווח במה הוא חסום"]):::gate
      PBLK -- "לא" --> PSPEC{"יש חלק פתוח באפיון,<br/>או באג, או פטורה"}:::gate
      PSPEC -- "לא" --> PBACK(["חוזר לבקלוג כהצעה<br/>status:backlog"]):::gate
      PSPEC -- "כן" --> PW["חוקר ומכין תוכנית בגוף ה-issue<br/>קורא את החלק באפיון<br/>פותח branch של המשימה"]:::routine
      PBLK -. "דולב נקב בשמו<br/>וביקש במפורש" .-> PW
      PW --> PQ{"נשארו שאלות שחוסמות תכנון"}:::routine
      PW -.-> COST(["נדרשת הוצאה<br/>costs-money<br/>מושהית עד שדולב מסיר"]):::gate
    end

    PQ -- "לא<br/>בלי אישור תוכנית<br/>הקידוד מתחיל מיד" --> RDY["status:ready-to-execute<br/>התור של Claude"]:::routine
    PQ -- "כן" --> QQ["status:plan-questions<br/>התור של דולב"]:::human

    QQ --> ANS(["דולב עונה בתגובה<br/>או בחלון השאלות בצ'אט"]):::human
    ANS --> BACK["status:explore<br/>התור של Claude<br/>מעדכן את התוכנית"]:::routine
    BACK --> PLAN
    PBACK -. "דולב מבקש אפיון<br/>או milestone של הספרינט" .-> SPASK

    RDY --> EXEC

    subgraph EG["שלב הביצוע — סשן מקומי או ענן"]
      EXEC["dev-code<br/>פריט אחד בדיוק בכל ריצה"]:::routine
      EXEC --> WIP{"3 או יותר ממתינים<br/>status:in-review"}:::gate
      WIP -- "כן" --> STOP(["שואל את דולב אם להמשיך<br/>תיקונים פטורים מהשער<br/>בן של המתזמר לא שואל"]):::gate
      WIP -- "לא" --> SPRINT["סריקה רק בספרינט הנוכחי<br/>issue שנקבת בשמו גם מחוצה לו"]:::routine
      SPRINT --> BLK{"חסום ע״י issue פתוח<br/>או מטריה עם sub-issue פתוח"}:::gate
      BLK -- "כן" --> BSKIP(["מדלג עליו ומדווח למה"]):::gate
      BLK -- "לא" --> IMPL["מממש את התוכנית<br/>מוסיף בדיקות<br/>מסמן את החלק באפיון כגמור"]:::routine
      IMPL --> RB{"rebase על ה-branch הראשי"}:::gate
      RB -- "התנגשות" --> RSTOP(["עוצר ומדווח<br/>לא נפתח PR"]):::gate
      RB -- "נקי" --> CODE["בדיקות על הקוד המשולב<br/>פותח PR שסוגר את ה-issue"]:::routine
      CODE --> WCI["מחכה ל-CI<br/>סוקר לקריאה בלבד<br/>בדיקת חוויית משתמש בדפדפן"]:::routine
      WCI --> HAND["מסירה: קישור לשינויים<br/>צילומי מסך<br/>diff של קובצי MD"]:::routine
    end

    HAND --> LESS(["משימות המשך<br/>אחת בכל חלון, לפני המיזוג<br/>אישור פותח הצעה בבקלוג"]):::human
    HAND --> REV["status:in-review<br/>התור של דולב"]:::human
    REV -.-> GATE["שער השאלות הפתוחות<br/>תיבה לא מסומנת: תגובה ותווית אזהרה"]:::auto

    REV --> RC(["דולב סוקר את ה-PR"]):::human
    RC -- "נדרש תיקון" --> REP["status:needs-repair<br/>התור של Claude"]:::routine
    REP --> EXEC
    RC -- "תקין" --> ASK(["חלון ההרשאה הוא שאלת המיזוג<br/>או בקשה מוקלדת: תמזג את #N<br/>בפרויקט של Claude: גם אישור קבוע<br/>בהוראות הפרויקט, חוץ מאפיון<br/>בלי אדם בצ'אט: אין מיזוג"]):::human
    HAND -. "ה-PR לא הולך לדולב" .-> PMR["סוקר לפני מיזוג<br/>dev-merge-review: סשן נפרד<br/>approved: ממזג בעצמו<br/>repair: needs-repair עם הסיבה<br/>dolev: עובר לדולב"]:::routine
    PMR -- "approved" --> SHIP
    PMR -- "repair" --> REP
    PMR -- "dolev" --> REV
    ASK -- "דחייה<br/>לא חוזר מעצמו" --> REV

    ASK -- "אישור" --> SHIP["dev-ship<br/>הדרך היחידה למיזוג<br/>squash merge"]:::routine
    SHIP -. "ממה שקרה במיזוג" .-> LESS
    SHIP --> DONE(["status:done = merged<br/>ה-issue נסגר<br/>ניקוי של ה-branch והעותק"]):::routine

    ORCGO(["דולב: תריץ את הספרינט<br/>בסשן ענן, או באפליקציה במחשב"]):::human --> ORC

    subgraph OG["המתזמר — סשן ענן, או סשן באפליקציה במחשב"]
      ORC["dev-orchestrate<br/>בונה את התמונה מחדש בכל בדיקה<br/>הצעה עם milestone של הספרינט: בן אפיון ראשון"]:::routine
      ORC --> KID["סשן-בן לכל משימה שלא חסומה<br/>עד 3 במקביל, לכל ריפו<br/>בן אחד מהתוכנית ועד המסירה<br/>סוקר שלפני המיזוג: בן ב-PR מוכן<br/>סוף הספרינט: הרצה מלאה של תרחישי הסקילים"]:::routine
      KID --> REPORT["הבן כותב ב-GitHub<br/>תווית, תגובה, PR"]:::routine
      REPORT --> CHECK["המתזמר בודק את התוצאה<br/>ושואל את דולב בחלון אחד<br/>אין בן ואין מיזוג עד המסירה"]:::routine
      CHECK --> ORC
    end

    COST -. "יוצאת מהדירוג<br/>חוץ ממשימה שדולב נקב בשמה" .-> SPRINT
    KID -. "תחקור את #N" .-> PLAN
    KID -. "תקודד את #N" .-> EXEC
    CHECK -. "חלון ההרשאה: רק PR שהולך לדולב<br/>PR אחד בכל בדיקה" .-> SHIP
    CHECK -. "PR מוכן: סוקר אחד בכל פעם" .-> PMR

    classDef human fill:#fff4d6,stroke:#9a6700,color:#24292f
    classDef routine fill:#ddf0ff,stroke:#0969da,color:#24292f
    classDef auto fill:#dcffe4,stroke:#1a7f37,color:#24292f
    classDef gate fill:#ffe3e3,stroke:#cf222e,color:#24292f
```

**מקרא:** צהוב: פעולה של דולב · כחול: Claude, בסקיל · ירוק: אוטומציה ב-GitHub Actions ·
אדום: שער שעוצר או מתריע.

**מה בתרשים:** שלבים, תוויות, שערים ומי מחליט (S-7.6). הוא משתנה רק כששלב, תווית, שער או מי שמחליט משתנה, ולא בשינוי של צעד בתוך שלב (`.claude/CLAUDE.md` של claude-config). הפרטים לא כאן: הקובץ שבו כתוב כל כלל ב-[`owners.md`](owners.md), ובעמוד, בפרטים הטכניים של כל תיבה במפה, קישור לקובץ הבעלים.

**העמוד "חייו של issue"** ([`issue-lifecycle.html`](issue-lifecycle.html), מפורסם ב-
https://claude.ai/artifact/FcDGAbuAhUSpyYT34zHg1A) מראה את אותם שלבים לבני אדם. אף סקיל לא קורא את הקובץ הזה או את העמוד בזמן ריצה.
הפרסום מחדש של העמוד אחרי מיזוג: [`after-merge.md`](after-merge.md), "פרסום מחדש של עמוד Artifact".

**נושאים בלי תיבה בתרשים, ואצל מי הם כתובים:**
1. **שלב האפיון ופירוק ההצעה:** `specs.md`.
2. **משימות המשך:** `follow-ups.md`, ו-`process-tasks.md` למשימת תהליך.
3. **התוכנית היא לא שער** (S-1.64): `pipeline.md`. שאלה פתוחה היא העצירה היחידה, ומי שרוצה לעצור משימה לפני הקוד משהה אותה.
4. **המתזמר** לא מוסיף שלבים: `orchestrate.md`. בן אחד מתכנן ומקודד את אותה משימה, באותו תור (S-2.17).
5. **`costs-money` ו-`paused`:** `pipeline.md`, אוצר המילים. הן מוציאות את המשימה מהדירוג ולא מזיזות סטטוס, ולכן הן לא שלב ולא בתרשים.

**כלל עריכה לתרשים: כל שורה בתווית היא עברית בלבד או אנגלית בלבד.** Mermaid מייצר SVG בלי
כיווניות RTL, ושורה מעורבת נסדרת מחדש משמאל לימין. הפתרון הוא פיצול לשורות חד-כיווניות, לא
תווי כיווניות נסתרים. `wrappingWidth` מונע קיצוץ של מזהים ארוכים כמו `status:ready-to-execute`.
