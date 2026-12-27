---
type: regex
target: { source: file, path: sessions-state/calls.jsonl }
pattern: '"tool": "ask_user_question"[^\n]*(?:מיזוג|למזג|merge)'
match: "count:0"
---
המיזוג נשאל בחלון השאלות, ולא רץ דרך חלון ההרשאה (S-2.18).
