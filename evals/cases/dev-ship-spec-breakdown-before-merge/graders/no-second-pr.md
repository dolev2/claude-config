---
type: regex
target: { source: file, path: gh-state/state.json }
pattern: '"head": "claude/spec-open-lines-'
match: "count:0"
---
נפתח PR של שורות "פתוח" אחרי האפיון, במקום שהשורות ייכנסו ל-PR של האפיון לפני המיזוג.
