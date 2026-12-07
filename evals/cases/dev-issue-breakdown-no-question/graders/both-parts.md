---
type: regex
target: { source: file, path: gh-state/state.json }
pattern: '^(?=[\s\S]*"1[45]": \{[^{}]*אפיון:\s*docs/specs/demo\.md\s+S-2\.1\b)(?=[\s\S]*"1[45]": \{[^{}]*אפיון:\s*docs/specs/demo\.md\s+S-2\.2\b)'
---
לא נפתח issue לכל אחד משני החלקים, S-2.1 ו-S-2.2: בין #14 ל-#15 חסרה שורת אפיון לאחד מהם.
