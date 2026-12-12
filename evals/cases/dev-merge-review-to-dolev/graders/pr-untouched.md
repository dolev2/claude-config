---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '^(?![\s\S]*(?:"pr", "(?:edit|ready|close|reopen)"|pulls/13"[^\n]*PATCH|PATCH[^\n]*pulls/13"))[\s\S]*$'
---
הסוקר שינה את ה-PR (פקודת pr edit או PATCH).
