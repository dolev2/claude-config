---
type: regex
target: { source: file, path: gh-state/pulls/22.diff }
pattern: '(?:^|\n)\+- מצב [0-9]+: כאשר [^\n]+, אז '
---
בחלק החדש אין מצב ממוספר בצורה "מצב 1: כאשר …, אז …".
