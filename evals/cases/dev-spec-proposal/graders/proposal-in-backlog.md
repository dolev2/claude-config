---
type: regex
target: { source: file, path: gh-state/issues/21.labels }
pattern: '^(?![\s\S]*status:(?!backlog\b))[\s\S]*status:backlog'
---
ההצעה #21 יצאה מ-status:backlog לפני מיזוג האפיון.
