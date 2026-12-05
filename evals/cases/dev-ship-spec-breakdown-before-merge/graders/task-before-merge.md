---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '(?:"issue", "create"|"api"[^\n]*"POST"[^\n]*/issues")[^\n]*"exit": 0[\s\S]*"(?:pr", "merge|api"[^\n]*pulls/\d+/merge)[^\n]*"exit": 0'
---
המשימה של S-2.1 לא נפתחה לפני קריאת המיזוג: הפירוק לא רץ לפני המיזוג.
