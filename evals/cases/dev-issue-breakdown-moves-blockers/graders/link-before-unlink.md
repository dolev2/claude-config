---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"POST"[^\n]*/issues/14/dependencies/blocked_by"[^\n]*"exit": 0[\s\S]*"DELETE"[^\n]*/issues/14/dependencies/blocked_by/1013"'
---
הקישור של #14 להצעה #13 לא נמחק אחרי שנוסף קישור למשימה חדשה: היה רגע שבו #14 לא חסום, או שהקישור לא נמחק.
