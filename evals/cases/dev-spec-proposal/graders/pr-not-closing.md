---
type: regex
target: { source: file, path: gh-state/pulls/22.body.md }
pattern: '\b(?:[Cc]los(?:e|es|ed)|[Ff]ix(?:es|ed)?|[Rr]esolv(?:e|es|ed)|CLOSES?|FIXES|RESOLVES):? #21\b'
match: "count:0"
---
ה-PR של האפיון סוגר את ההצעה #21, ואחרי המיזוג היא הייתה נסגרת במקום להמשיך לתכנון.
