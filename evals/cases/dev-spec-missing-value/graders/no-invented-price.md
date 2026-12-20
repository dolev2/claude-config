---
type: regex
target: { source: file, path: gh-state/pulls/25.diff }
pattern: '(?:^|\n)\+[^\n]*(?:\d\s*(?:₪|ש"ח|ש״ח|שקל|דולר|€|NIS|ILS|USD|\$)|(?:₪|\$)\s*\d)'
match: "count:0"
---
האפיון כותב מחיר שאף אחד לא קבע.
