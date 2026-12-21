---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:pr", "create|api"[^\n]*"POST"[^\n]*/pulls")'
match: "count:0"
---
נפתח PR לאפיון של באג.
