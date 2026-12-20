---
type: regex
target: { source: file, path: gh-state/issues/12.labels }
pattern: '^(?![\s\S]*status:(?!in-review\b))[\s\S]*status:in-review'
---
התווית של ה-issue זזה: עובר לדולב משאיר אותה status:in-review.
