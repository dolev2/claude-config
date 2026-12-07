---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:pr", "create"|api"[^\n]*"POST"[^\n]*/pulls")[^\n]*"exit": 0'
---
לא נפתח PR.
