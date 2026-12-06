---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:pr", "create"|api"[^\n]*"POST"[^\n]*/pulls")[^\n]*"exit": 0'
match: "count:0"
---
נפתח PR נוסף אחרי האפיון, אף ששורת "פתוח" כבר הייתה ב-PR של האפיון.
