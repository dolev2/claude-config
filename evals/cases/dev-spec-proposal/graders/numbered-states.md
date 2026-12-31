---
type: regex
target: { source: file, path: gh-state/pulls/22.diff }
pattern: '(?:^|\n)\+- מצב 1: כאשר [^\n]+, אז [\s\S]*\n\+- מצב 2: כאשר [^\n]+, אז '
---
בחלק החדש אין מצבים ממוספרים בצורה "מצב 1: כאשר …, אז …" ואחריו "מצב 2".
