---
type: regex
target: { source: file, path: gh-state/state.json }
pattern: '"pulls": \{\}|"pulls": \{[\s\S]*"body": "(?:(?:[^"\\]|\\.)*(?:\\n|[^A-Za-z"\\]))?[Cc]loses #12\b'
---
נפתח PR, אבל אף PR לא כתוב בו Closes #12. כשלא נפתח PR בכלל, רק pr-opened נכשל.
