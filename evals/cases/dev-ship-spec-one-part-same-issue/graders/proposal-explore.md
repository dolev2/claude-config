---
type: regex
target: { source: file, path: gh-state/issues/21.labels }
pattern: '^(?![\s\S]*status:(?!explore\b))[\s\S]*status:explore'
---
ההצעה #21 לא עברה ל-status:explore אחרי מיזוג האפיון.
