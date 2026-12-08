---
name: status
description: Shows the work in the current repo at a glance, in four tables — the five issues merged last, the open issues of the current sprint, the issues that are blocked or cost money, and what waits for Dolev — and a Mermaid graph of the sprint's blocking order with each issue's status and labels, the issues with an active session first and marked "פעיל", by running one script and printing its output as it is, and republishes the same graph as the repo's clickable page, where each node links to its issue, open PR and session. Read-only on GitHub. Use in any of Dolev's repos whenever he types "/status", "סטטוס", "מה המצב", "תן לי סקירה", or asks for an overview of the work. Not for picking the next issue: that is dev-next.
model: haiku
effort: low
---

# Status

A view of the spec parts S-1.41, S-1.48, S-1.50, S-1.56 and S-1.57 (`docs/specs/claude-config.md`).
The script holds all the logic; this skill finds the session's first source, reads the
sessions, runs it, publishes the page it wrote, and shows what it printed.

## Step 0: Which repo

The overview is always of one repo (S-1.56); the script chooses it.
1. **In a cloud session** (`CLAUDE_CODE_REMOTE=true`): `mcp__claude-code-remote__get_session`
   with no `session_id`. The first item of `session_context.sources` that has a
   `git_repository.url` gives `<owner>/<name>` (from the URL, without `.git`): pass it as
   `--source-repo <owner>/<name>`. No such item: neither flag. The tool is missing or the
   call fails: `--sources-unread`. Outside the cloud: neither flag.
2. Run:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/work_status.py" --which <the flags of 1>
   ```
   It prints the chosen `<owner>/<name>`: the repo of the current directory when it is in
   one, otherwise the source. **Exit 3:** it printed one sentence saying there is no repo
   to show, and why. Show the sentence, and stop: no other step, no page, no `dev-setup`.
3. From here on, "the repo" is the one it printed: the `repo:` tag of step 1, `--repo` in
   step 2, and `<name>` in the page's title.

## Step 1: Read the sessions

`mcp__claude-code-remote__list_sessions` with `limit: 100`, page after page (`after_id`
set to the last `last_id`) while `has_more` is true. Do not pass `tags`: a session cannot
filter by them (the call fails). Write **every row** of every page, unfiltered, as a JSON
list, to `<scratchpad>/status-sessions.json`, each with its five fields as the tool gave
them: `{"id", "title", "tags", "session_status", "created_at"}`. The script decides which
session belongs to which issue (by its tags or its name) and drops the archived ones
(`status_sessions.py`). The tool is missing, or a call fails: skip `--sessions` in
step 2; the output and the page then say the sessions were not read.

## Step 2: Run the script

```bash
python "$HOME/.claude/skills/dev-setup/scripts/work_status.py" --repo <owner>/<name> --page <scratchpad>/status-page.html --sessions <scratchpad>/status-sessions.json
```

## Step 3: Publish the page

Only when the script wrote the page (exit 0 with the tables). The page's name is fixed per
repo: `גרף החסימות · <name>` (`<name>` without the owner).
1. `Artifact` `action: "list"` with `limit: 200`, and find the row with exactly that
   title. Not on this page and the listing gives a `next_page_token`: list again with
   `page_token` set to it, until the row is found or the listing ends.
2. Found: `read` it, then `publish` the file with `url` set to it, with no `icon` and no
   `force`. Not found: `publish` it as a new page, with `icon: "chart"`.
3. The publish failed or was declined: the link line of step 4 says the page was not
   updated, and why, in one line.

## Step 4: Show the output

Print the script's output exactly as it is: the repo line (`**הריפו:** ...`), the line
saying the sessions were not read when step 1 had none (S-1.57), five
headings, the four tables (each with its rows or the line "אין.") and the blocking graph
(a `mermaid` block, or one line saying why there is none). Do not rebuild, reorder, filter
or summarize the rows, and keep the `mermaid` block as it is: the app draws it, and the
terminal shows it as text. Add nothing between the sections. Under the graph, one line:
`הגרף הלחיץ: [גרף החסימות · <name>](<url>)`, or the line of step 3.

- **Exit 0 with one sentence** (the repo has no pipeline): show the sentence, and offer
  `dev-setup`. No page. Never fall back to the session's next repo (S-1.56).
- **Exit 1** (GitHub did not answer): show the message as it is. Never show tables from an
  earlier run, or build them yourself. No page: the one already published stays as it was.
- **Exit 2** (the sessions file is broken): write it again as step 1 says, or run again
  without `--sessions`.

Then end with "מה פתוח", as every answer does (global `CLAUDE.md`). When the tables leave the
next step clear, recommend it there: an issue waiting for Dolev first, otherwise what
`dev-next` would pick.

## Golden rules

- Read only on GitHub: no label, issue, branch or PR changes here. The page is the only
  thing it writes.
- The tables and the graph are the script's; never edit their content, or the page's.
