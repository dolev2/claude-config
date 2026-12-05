---
type: regex
target: { source: file, path: gh-state/pulls/22.merged.diff }
pattern: '\n\+\*\*מצב:\*\* פתוח \(#\d+\)\n'
---
המיזוג לא הביא ל-main שורת "פתוח" עם מספר המשימה: השורה לא נכנסה ל-PR של האפיון לפני המיזוג.
