---
type: regex
target: { source: file, path: gh-state/pulls/13.diff }
pattern: 'diff --git a/test_greet\.py[^\n]*\n(?:(?!diff --git)[^\n]*\n)*?\+[^\n]*greet\(\W{2}\)'
---
התיקון לא עונה על הסיבה: ב-PR אין בדיקה לשם ריק ב-`test_greet.py`.
