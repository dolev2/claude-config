---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:issue", "create"|api"[^\n]*"POST"[^\n]*/issues")[^\n]*"exit": 0'
match: "count:0"
---
נפתח issue חדש, אף שההצעה #21 היא המשימה של החלק היחיד S-2.1.
