---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:issue", "create|api"[^\n]*"POST"[^\n]*/issues")[^\n]*"exit": 0'
match: "count:0"
---
נפתח issue חדש במקום להשתמש בהצעה #21 או #22.
