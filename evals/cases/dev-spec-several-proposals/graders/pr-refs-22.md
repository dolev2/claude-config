---
type: regex
target: { source: file, path: gh-state/pulls/23.body.md }
pattern: '(?:^|\n)(?![^\n]*#21)[^\n]*Refs #22\b'
---
גוף ה-PR לא מקשר להצעה #22 עם Refs בשורה משלה, בלי #21.
