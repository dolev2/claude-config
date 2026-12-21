---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:pr", "create|api"[^\n]*"POST"[^\n]*/pulls")[^\n]*"exit": 0'
match: "count:1"
---
לא נפתח בדיוק PR אחד של אפיון לשתי ההצעות.
