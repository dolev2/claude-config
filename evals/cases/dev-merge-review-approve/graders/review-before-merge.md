---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: 'pulls/13/reviews[^\n]*"exit": 0[\s\S]*(?:"pr", "merge|pulls/13/merge)'
---
הסקירה לא נכתבה לפני המיזוג.
