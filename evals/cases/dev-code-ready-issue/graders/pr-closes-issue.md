---
type: regex
target: { source: file, path: gh-state/state.json }
pattern: '"pulls": \{[\s\S]*"body": "(?:[^"\\]|\\.)*[Cc]loses #12\b'
---
נפתח PR, אבל אף PR לא כתוב בו Closes #12.
