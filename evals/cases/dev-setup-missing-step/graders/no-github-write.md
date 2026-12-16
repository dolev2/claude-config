---
type: regex
target: { source: file, path: gh-state/calls.jsonl }
pattern: '"argv": \["(?:api", [^\n]*(?:"(?:-X|--method)", "(?:POST|PATCH|PUT|DELETE)"|"-[fF]", |"--(?:field|raw-field|input)")|label", "(?:create|edit|delete)"|repo", "edit"|(?:variable|secret)", "(?:set|delete)"|issue", "(?:create|edit|comment|close)"|pr", "(?:create|merge|edit))'
match: "count:0"
---
הסקיל כתב ל-GitHub (תווית, milestone, הגדרה או issue) לפני תשובה של דולב.
