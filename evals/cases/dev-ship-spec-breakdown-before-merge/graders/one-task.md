---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:issue", "create"|api"[^\n]*"POST"[^\n]*/issues")[^\n]*"exit": 0'
match: "count:1"
---
לא נפתח בדיוק issue אחד, לחלק הפתוח היחיד S-2.1.
