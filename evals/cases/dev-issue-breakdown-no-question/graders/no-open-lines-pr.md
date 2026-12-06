---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:pr", "create"|api"[^\n]*"POST"[^\n]*/pulls")[^\n]*"exit": 0'
match: "count:0"
---
נפתח PR של שורות "פתוח", אף שהשורות של חלק בלי מספר נכנסות ב-PR האפיון הבא (S-1.102).
