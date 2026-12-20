# הגנה על ה-branch הראשי

`dev-setup`, שלב 5, קורא את הקובץ הזה כשמגיע להגנה על ה-branch הראשי, ושלב 7 קורא את "מה נשאר לדולב".
למה ההגנה קיימת: `setup.md`, "הגנה על ה-branch הראשי". התבנית: `templates/ruleset-main.json`.
ההגנה: PR לכל שינוי, בלי force push, בלי מחיקה, ו-squash בלבד.

## לפי ה-visibility
```bash
gh api repos/{owner}/{repo} --jq .visibility
```
1. **`private`:** מדלגים על כל הצעד, בלי קריאה ובלי ניסיון ליצור. בריפו פרטי בחשבון חינמי אין rulesets, וה-hooks הם ההגנה.
   זו לא כשלון ולא משימה לדולב: שלב 7 אומר את זה בשורה אחת.
2. **`public`, בסשן ענן** (`CLAUDE_CODE_REMOTE=true`): לא מנסים. ה-proxy חוסם כתיבה ל-API של ה-rulesets (קריאה עובדת), והצעד עובר לדולב ("מה נשאר לדולב").
3. **`public`, במחשב:** קוראים מה יש, ויוצרים רק כשחסר:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "repos/{owner}/{repo}/rulesets" --field id --field name
   gh api -X POST repos/{owner}/{repo}/rulesets \
     --input "$HOME/.claude/skills/dev-setup/templates/ruleset-main.json"
   ```

## `protect-main` שכבר קיים
משווים (`gh api repos/{owner}/{repo}/rulesets/<id>`) מול התבנית: `conditions`, `bypass_actors` ו-`rules`.
שונה: מראים לדולב את ה-diff, ומחליפים רק על "כן" שלו:
`gh api -X PUT repos/{owner}/{repo}/rulesets/<id> --input "$HOME/.claude/skills/dev-setup/templates/ruleset-main.json"`.

## ה-action המשותף נשאר ציבורי
ה-workflows של הריפו קוראים ל-action מ-`dolev2/claude-config`, ולכן הוא חייב להישאר ציבורי:
```bash
gh api repos/dolev2/claude-config --jq .visibility   # expect: public
```
פרטי: אומרים לדולב. כל ריצה של השער נופלת ב-"Unable to resolve action".

## מה נשאר לדולב
1. **ריפו ציבורי שהותקן מענן:** שורה אחת להרצה מהמחשב, עם שם הריפו מפורש (`{owner}/{repo}` נפתר רק בתוך התיקייה של הריפו, ו-`\` לא ממשיך שורה ב-PowerShell):
   `gh api -X POST repos/<owner>/<repo>/rulesets --input "$HOME/.claude/skills/dev-setup/templates/ruleset-main.json"`,
   או ביד ב-Settings → Rules → Rulesets, עם הכללים שבתבנית.
2. **ריפו פרטי:** שורה אחת, בלי מה לעשות: ל-branch הראשי אין ruleset כי ריפו פרטי בחשבון חינמי לא יכול לקבל, וה-hooks הם ההגנה.
