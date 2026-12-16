# צעד 0: הכיוון

הצעד הראשון של כל סקיל `dev-*`. הסקיל מריץ את הפקודה בעצמו, כי היא הפעולה הראשונה שלו, וקורא את הקובץ הזה אחריה:

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

מה עושים עם הפלט:
1. **`repo_skills`:** יש שם סקיל של הריפו לאותו שלב? משתמשים בו במקום הסקיל הגנרי.
2. **`ready` הוא `False`:** מציעים `dev-setup` ועוצרים.
3. **`drift` או `lint` לא ריקים:** מתקנים לפי `drift.md`, וממשיכים.
4. **סשן ענן** (`CLAUDE_CODE_REMOTE=true`): כל פקודת `gh` עוברת דרך הטבלה ב-`cloud.md`.
5. **רושמים** את `default_branch` (בסקילים: `<default>`) ואת `current_sprint`.
