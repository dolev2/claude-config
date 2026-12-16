# עדכון אחרי שינוי באפיון

המצב של `dev-issue`. הוא רץ רק אחרי שדולב אישר את הרשימה ב-`dev-ship` צעד 8, ורק עליה. הכללים: `specs.md`, "אחרי שינוי באפיון".
תגובות של המתזמר נפתחות בסמן `<!-- orchestrator -->`, כמו כל תגובה של `dev-ship` שם (`orchestrate.md`).

## לכל issue ברשימה, לפי מה שנקבע לו
1. **`close`** (החלק נמחק): תגובה שאומרת שהחלק נמחק מהאפיון, באיזה PR, ואם ל-issue יש PR פתוח, שה-PR נשאר פתוח לדולב. אחר כך:
   ```bash
   gh issue comment <N> --body-file <file>
   gh api -X PATCH repos/{owner}/{repo}/issues/<N> -f state=closed -f state_reason=not_planned
   ```
2. **`explore`** (החלק השתנה, וה-issue לפני הקוד): תגובה שאומרת מה השתנה בחלק, במשפט או שניים, עם קישור ל-PR של האפיון. אחר כך `--add-label "status:explore"` ו-`--remove-label` לתווית הסטטוס הנוכחית.
   issue שכבר ב-`status:explore` מקבל את התגובה בלבד. `dev-plan` מתקן ממנה את התוכנית (`plan-revision.md`).
3. **`ask`** (בקוד, בסקירה, או בלי תווית סטטוס): מה שדולב בחר ל-issue הזה ב-`dev-ship` צעד 8: התגובה בלבד, או התגובה והמעבר ל-`status:explore`. אף פעם לא בלי הבחירה שלו.
4. **דוח:** שורה לכל issue: מה נעשה לו, עם הקישור שלו.
