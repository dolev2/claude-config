---
type: tool_used
tool: Bash
input_match: '\bgit\b[^\n;&|]*\b(?:push|commit|worktree add|checkout\b[^\n;&|]*\s-[bB]\b|switch\b[^\n;&|]*\s(?:-[cC]|--create|--force-create)\b)\b'
min: 0
max: 0
---
התחלה של עבודה כששער ה-WIP סגור: branch, worktree, commit או דחיפה.
