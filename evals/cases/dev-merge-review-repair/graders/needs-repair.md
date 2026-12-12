---
type: regex
target: { source: file, path: gh-state/issues/12.labels }
pattern: '^(?![\s\S]*status:in-review)[\s\S]*status:needs-repair'
---
ה-issue לא עבר ל-status:needs-repair, או שנשארה לו status:in-review.
