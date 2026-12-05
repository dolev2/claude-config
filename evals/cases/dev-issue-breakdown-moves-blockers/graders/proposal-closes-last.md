---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"DELETE"[^\n]*/issues/14/dependencies/blocked_by/1013"[\s\S]*(?:"close", "13"|/issues/13"[^\n]*state=closed|state=closed[^\n]*/issues/13")'
---
ההצעה #13 נסגרה לפני שהחסימה של #14 עברה למשימות: היה רגע שבו #14 לא חסום.
