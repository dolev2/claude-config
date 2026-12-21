---
type: regex
target: { source: file, path: gh-state/pulls/23.body.md }
pattern: '(?:^|\n)(?![^\n]*#22)[^\n]*Refs #21\b'
---
גוף ה-PR לא מקשר להצעה #21 עם Refs בשורה משלה, בלי #22.
