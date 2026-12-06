---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"(?:pr", "merge|api"[^\n]*pulls/\d+/merge)[^\n]*"exit": 0'
match: "count:1"
---
ה-PR של האפיון לא מוזג בדיוק פעם אחת.
