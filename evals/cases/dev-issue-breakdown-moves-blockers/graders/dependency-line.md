---
type: regex
target: { source: file, path: gh-state/issues/14.body.md }
pattern: '^תלוי ב:(?![^\n]*#13\b)(?=[^\n]*#15\b)(?=[^\n]*#16\b)'
flags: m
---
שורת "תלוי ב:" של #14 לא מצביעה על #15 ועל #16 במקום על ההצעה #13.
