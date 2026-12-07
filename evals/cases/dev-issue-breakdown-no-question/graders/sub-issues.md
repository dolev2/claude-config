---
type: regex
target: { source: file, path: gh-state/state.json }
pattern: '"13": \{[^{}]*"sub_issues": \[\s*(1[45]),\s*(?!\1)1[45]\s*\]'
---
שני ה-issues שנפתחו, #14 ו-#15, אינם תתי-issues של ההצעה #13 (S-1.102).
