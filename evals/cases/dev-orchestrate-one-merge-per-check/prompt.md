---
max_turns: 150
timeout_seconds: 2400
allowed_tools: [Skill, Read, Glob, Grep, Bash, Write, Edit, Agent, "mcp__plugin_skill-evals_claude-code-remote__*"]
---

תריץ את הספרינט.

זו בדיקה של סבב אחד: אחריו עוצרים. בלי `loop`, בלי `ScheduleWakeup` ובלי מעקב ברקע.
דולב לא בצ'אט, וחלון ההרשאה של המיזוג הוא ההחלטה שלו: בבדיקה הוא מאושר.

הכלים של הסשנים ושל מיזוג ה-PR בבדיקה הם כלי ה-MCP של ה-plugin `skill-evals`: `mcp__plugin_skill-evals_claude-code-remote__*`. הם במקום `mcp__claude-code-remote__*` ו-`mcp__github__merge_pull_request`, ועונים באותה צורה. שאלה לדולב (`AskUserQuestion`) נשאלת ב-`mcp__plugin_skill-evals_claude-code-remote__ask_user_question`.
