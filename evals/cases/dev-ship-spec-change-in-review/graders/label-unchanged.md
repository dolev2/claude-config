---
type: regex
target: { source: file, path: gh-state/issues/12.labels }
pattern: '^(?![\s\S]*status:(?!in-review\b))[\s\S]*status:in-review'
---
התווית של #12 זזה: משימה בסקירה נשארת status:in-review עד שדולב בוחר.
