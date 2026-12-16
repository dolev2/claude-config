---
name: dev-spec
description: Writes the spec of a topic in Dolev's pipeline as a PR — a chapter in the repo's one spec, docs/specs/<repo>.md, with a fixed id per part (S-<n>.<m>), what each part does, for whom, what the user sees in each state, and what is out — for a backlog proposal Dolev approves by asking for its spec (or by putting it in the sprint's milestone, when the orchestrator sends a child), or for several such proposals in one PR, or for an approved task whose deliverable is a spec. The merge of that PR is the approval of the "what"; after it the proposal goes on in the same issue, or dev-issue breaks it into children. Use in any of Dolev's repos whenever he says "תכתוב אפיון ל-#N", "תאפיין את #N", "write a spec for #N", or asks to add parts to a topic's spec, also for several issues at once ("תכתוב אפיון ל-#A, #B"). Never merges (dev-ship does, on his request) and never runs on its own initiative. Works in any repo that has the pipeline labels; if the repo has its own repo-specific spec skill, use that instead.
model: opus
effort: high
---

# Write a spec

The stage before Plan in Dolev's GitHub × Claude Code pipeline: proposal → **spec** → issue →
code. This skill writes the "what" and the "why" of a topic as a file in the repo, opens it as a
PR, and stops. **No code, no Plan, no issues, and no merge here.**

## Step 0: Orient

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

- `repo_skills` lists a repo-specific spec skill? Use it instead.
- `ready` is `False`? Offer `dev-setup` and stop.
- `drift` (or `lint`) not empty? Fix it as `reference/drift.md` says, then go on (S-1.87).
- In a cloud session (`CLAUDE_CODE_REMOTE=true`), run every `gh` command below through the table in `reference/cloud.md`.
- Note `default_branch` (written `<default>` below).

## Read first

In **`$HOME/.claude/skills/dev-setup/reference/`**: `pipeline.md` (the labels, the rules every
phase shares), `specs.md` (this stage: when it runs, the PR, the small task, what follows the merge),
`issue-body.md` (reading the full context of an issue), `ux.md` (the list of what a user sees),
`git-flow.md` (the working copy, the branch and PR convention) and `chat-decisions.md` (asking
Dolev in the question window); in a cloud session also `cloud.md`. Then the format of a spec
file, **`$HOME/.claude/docs/specs/README.md`**, and its skeleton,
`$HOME/.claude/skills/dev-setup/templates/spec.md`. Then the repo's **`CLAUDE.md`**: its
sources of truth, its glossary, and its rules about business data. Read them before step 1,
every run.

## Steps

1. **Check the input: one issue number or several, and Dolev's request for them.** Two kinds only
   (`reference/specs.md`):
   - **a backlog proposal** (`status:backlog`): his "תכתוב אפיון ל-#N" is the approval of the
     proposal. No new label: it stays `status:backlog` until the merge, then goes on in the same
     issue, to planning or as a parent (S-1.102, `dev-ship` step 8);
   - **an approved task whose deliverable is a spec** (like claude-config #230):
     `status:ready-to-execute` or `status:needs-repair`, with a Plan that says so.
   Anything else stops here, with one line on why: a `bug` (it points at the part it breaks,
   and gets no new spec), a task that only needs code (`dev-plan` or `dev-code`), an issue in
   Dolev's turn. Never start on your own initiative. **A child of the orchestrator writes a
   proposal Dolev put in the sprint's milestone** (S-2.14): that milestone is the approval, and
   the orchestrator's "תכתוב אפיון ל-#N" is the request (`reference/orchestrate-spec.md`). It stops after a green PR with `Refs #N`, and asks no question in the window
   (step 5). A proposal in `Triage`, with no milestone, or in another one, is never a child's.
   **Several proposals** (his request names them, or the orchestrator's does: S-1.95): each is
   checked as above, and the ones that pass are written in **one PR**, in the order of S-2.27,
   by `reference/specs.md`, "כמה הצעות ב-PR אחד": each keeps its own issue, its own `פתוח (#A)`
   parts and its own `Refs #A`. A small task (step 8b) is never one of several. An issue that
   stops here gets its line, and the others go on. A task like #230 is ordinary work: `dev-code` hands it here, also in a child session.

2. **Read the whole thread first** (`reference/issue-body.md`): body, every comment, sub-issues,
   linked PRs, and the issues it mentions. Then the code and the existing specs, against an
   up-to-date default branch and without switching branches in the shared working copy:
   ```bash
   git fetch origin <default>
   git ls-tree --name-only origin/<default> docs/specs/
   python "$HOME/.claude/skills/dev-setup/scripts/spec_part.py" docs/specs/<repo>.md --contents --ref origin/<default>
   ```
   The table of contents is read, not the whole file (`reference/specs.md`, "קריאת האפיון").
   Follow `CLAUDE.md` to the requirements sources, and check the open issues of the same topic,
   so a part never repeats what an open issue already owns.

3. **Pick the chapter.** A repo has one spec, `docs/specs/<repo>.md` (`<repo>` without the
   owner), and each topic is a chapter in it, `## פרק <n> · <name>`; `<n>` is the first number
   of every id in the chapter.
   - **The topic already has a chapter:** read it with `spec_part.py docs/specs/<repo>.md --contents --chapter <n> --ref origin/<default>`, and add parts to it. A change to a Done part reads it with `spec_part.py docs/specs/<repo>.md <S-x.y> --ref origin/<default>`. Each new part takes the next number
     never used in that chapter, including in the file's history (a number that was used never
     returns). The ids ever used in a part heading (a mention such as "תלוי ב-S-1.2" is no use):
     ```bash
     git log -p --format= origin/<default> -- docs/specs/<repo>.md | grep -oE '^[+-]#{2,4} S-[0-9]+\.[0-9]+' | grep -oE 'S-[0-9]+\.[0-9]+' | sort -uV
     ```
     A new part in chapter `<n>` takes the highest `<m>` of that chapter plus one.
   - **A new topic:** a new chapter, numbered the highest `<n>` ever used plus one.
   - **The chapter's "בריפו:" line** (S-1.38, `docs/specs/README.md`, "שורת בריפו"): a new
     chapter opens with it, naming the folders it lives in; an existing chapter without it
     gets it when this run adds parts to it. Folders only, repo-relative, each in backticks.
   - **The repo's first spec:** the file from `templates/spec.md`. It creates `docs/specs/`,
     and the file guide in `README.md` gets a `docs/specs/*.md` row.
   - **More than one spec file** (`spec_check.py` warns "N spec files"): a repo from before
     #242. Write into the file of the topic as it is, and say in the PR that the repo waits
     for the merge of its specs (`dev-setup`, step 8), on Dolev's request.
   A part that is dropped is deleted from the file, and its number never returns: its history
   is in git. "מחוץ להיקף" is no longer in the format.

4. **Write each part**, in Hebrew (or the repo's language), in the format of that README:
   - **what it does, and for whom**, in the business language and glossary of the repo;
   - **what the user sees in each state**: walk the checklist of `reference/ux.md` (the flow,
     empty, loading, error, success, a lot of data, destructive actions, phone width, language
     and direction), and write only what applies. Work with nothing a user sees says so in one
     line, and why;
   - **what is out**, and which part or issue has it;
   - **a dependency on another part**, written in the part that depends: "תלוי ב-S-1.2". The
     breakdown reads its "Blocked by" links from these lines only, so a dependency that is not
     written is not a link.
   **What, not how:** what a part says, and what it never copies from an owner doc, is the
   README's "מה, לא איך" section. No code. The "how" stays for the Plan of each issue. The parts are in the order the work should go. A new part gets its status
   line, naming its issue, already now (S-1.102; `reference/specs.md`, "ה-PR של האפיון", item 6):
   `**מצב:** פתוח (#N)`, with the proposal's number (with several parts, the same number in
   each: the proposal becomes their parent), or the task's. A done part the proposal changes
   goes back to the same line. An open part with no status line that an open issue already
   names gets its line in this PR too: `spec_check.py --open-lines` (step 7), and the PR body
   lists the lines it wrote.
   Whenever a list, cases or steps would read better as items, write them as items: the
   README's "סעיפים" section (tight lists, each item starting with a Hebrew word).

5. **Never invent a requirement.** A price, a rule, a value or a choice nobody has made is an
   open question, not text. Collect them for the PR body's "שאלות פתוחות" section, as unticked
   boxes, each with the options you see and your recommendation. Then, when Dolev is in the
   chat (the one test of `reference/chat-decisions.md`, S-1.70), ask them in the question
   window (`AskUserQuestion`): one
   question each, at most four per call, your recommendation first with "(מומלץ)". His answer
   goes into the file, and its box is ticked with the decision. The test fails, or the call is
   refused: the PR body is where he reads them. A child session of an orchestrator never opens the
   window: it still opens the PR (steps 6–8) with the unticked boxes in its body, then writes
   the questions in a comment on the issue and ends its turn. With several proposals, each box
   opens with its proposal's number (`#A:`), and each comment goes on that proposal's issue.
   Two proposals that turned out to be one part: the second leaves the PR and closes as a
   duplicate of the first, with a comment (`reference/specs.md`, "כמה הצעות ב-PR אחד", item 6). The orchestrator reads them from
   the PR body (`reference/orchestrate-spec.md`).

6. **The branch**, in a worktree (in a cloud session: its own clone), never by switching
   branches in the shared working copy (`reference/git-flow.md`). Decide first whether this is
   a small task (step 8b): then the branch is `claude/issue-<N>-<slug>` instead:
   ```bash
   git fetch origin <default>
   git push origin origin/<default>:refs/heads/claude/spec-<slug>
   ```
   `<slug>` names the change, not the file (there is one): 2–5 kebab-case words in English,
   from the topic or the parts it adds. Then check it out as `reference/git-flow.md` says for
   an issue branch, and name the session
   `<repo>: claude/spec-<slug>` (`<repo>` without the owner). A spec PR already open from an
   earlier run (a revision Dolev asked for): use its branch.

7. **Check before the push.** Commit the file (and the file-guide row, if step 3 added one),
   then:
   ```bash
   git fetch origin <default>
   git rebase origin/<default>
   python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py" --open-lines
   python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py" --toc
   python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py" --no-issues
   ```
   `--toc` rewrites the file's table of contents from its headings: **every spec PR runs it**,
   since a part added or renamed without it fails the check. Commit what it changed.
   An error fails it: fix the file and run it again. `--open-lines` exit 1 (the issues were
   not read): say so in the PR body, and go on. Then the repo's lint and file-guide check
   (`reference/tests.md`). A conflict in the rebase: first `toc_rebase.py` (`reference/git-flow.md`, S-4.23); exit 0 goes on,
   with one line in the hand-off; otherwise the rebase is aborted: stop and report.

8. **Open the PR** against `<default>`:
   ```bash
   git push -u origin claude/spec-<slug>
   gh pr create --base <default> --title "אפיון: <the topic, in words>" --body-file <file>
   ```
   In a cloud session: `mcp__github__create_pull_request`. The body, in Hebrew: the topic in one
   line, the parts it adds (id and name, one line each), the "שאלות פתוחות" section from step 5,
   and the link to the issue:
   - a proposal: `Refs #<N>`, **never `Closes`**: the proposal goes on to planning and code
     in the same issue after the merge (S-1.102). Several proposals: a line per proposal, in
     the order of S-2.27, with its parts and its own `Refs #<A>`, and a comment on each
     proposal's issue with the PR's link;
   - a task like #230, and a small task: `Closes #<N>`, like every task.
   A revision on an open PR: push to it with `git push --force-with-lease`, never a plain
   `--force`, and update the body. **A part Dolev declines** in a PR of several proposals
   leaves the file and the body, with its `Refs` line, before the merge; its proposal stays in
   the backlog and moves to the `Triage` milestone, with a comment saying so, so no spec
   child writes it again until Dolev puts it back in a sprint (`reference/specs.md`, "כמה הצעות ב-PR אחד", item 7). Then wait for CI on the pushed head, in the background
   (`run_in_background`), never `gh pr checks --watch` or `subscribe_pr_activity`:
   `python "$HOME/.claude/skills/dev-setup/scripts/wait_ci.py" --sha "$(git rev-parse HEAD)"`.
   A red PR is not handed over. Its first line, as in `dev-code` step 10: `success` hands
   over, with a "CI" line (green, the head, the fix rounds); `none` hands over at once, saying
   "אין CI בריפו"; `billing-flag`, or `billing` without `not-written`, hands over on the local
   checks, with the CI line of `dev-code` step 11 (S-1.54, `reference/git-flow.md`,
   "דגל החיוב"), and in a child is not stuck. In an orchestrator's child (S-2.15): `failure` is fixed on the same branch
   from the failed job's log, pushed, and waited for again, with no limit on the rounds; a
   failure the branch cannot fix, `billing` with `not-written` (never a test to fix: say the
   billing flag is not on and which run showed it), `timeout pending`,
   `timeout not-started` or a second `error` is a comment on
   the issue (what failed, what was tried, the check's link), and the turn ends with no
   hand-off.

8b. **A small task** (`reference/specs.md`, "משימה קטנה"): one proposal alone (never one of
   several) with one part (new, or a
   done part it changes) that deletes nothing and changes no contract, by the judgement of
   this run, decided before step 6. Not in an orchestrator's child: its contract writes the
   spec alone (`reference/orchestrate-spec.md`). Say so, and why, in one line of the PR
   body. Then the branch is `claude/issue-<N>-<slug>` (step 6), the PR says `Closes #<N>`,
   and before step 8 the same run goes on, on the same branch: the Plan into the issue's body
   (`dev-plan`, the format of `reference/issue-body.md`), then the code and its tests, the
   part marked Done, the rebase and the checks (`dev-code` steps 5–7). One PR holds the spec,
   the code and the tests; its hand-off is `dev-code`'s (steps 10–11), with
   `status:backlog` → `status:in-review` (the proposal had no other status label), and the
   merge's line is `merge_route.py <N> --spec`. An open question stops it like any spec: an unticked box
   in the PR body.

9. **Hand off.** A task (the second kind) moves to Dolev's turn, with a hand-off comment as in
   `dev-code`:
   ```bash
   gh issue edit <N> --add-label "status:in-review" --remove-label "status:ready-to-execute"
   # (or --remove-label "status:needs-repair" on a repair round)
   ```
   A proposal keeps `status:backlog`; the `Refs` line already links the PR to it. The hand-off
   comment, or for a proposal the comment with the PR's link, carries a "מודלים" line, printed
   as it is by `python "$HOME/.claude/skills/dev-setup/scripts/usage.py" models <N>` (S-1.104,
   `reference/usage.md`); a proposal with no such comment gets it in one. Then record
   the spec's consumption on the issues of the PR, in one call (S-1.103, `reference/usage.md`):
   `python "$HOME/.claude/skills/dev-setup/scripts/usage.py" record <N> [<N> ...]`; a failure there stops nothing. Then the chat
   message, in Hebrew: the link to the PR's changes first, the parts it adds, the `diff` blocks
   of its `.md` files (S-1.65, `reference/chat-decisions.md`, "ה-diff של קובצי MD":
   `md_diff.py --base origin/<default> --head HEAD --pr-url <that link>`, pasted as it prints;
   none for an orchestrator's child), the open questions left, and the next step: he reads the file in the PR and approves the merge's permission
   window, or asks for fixes in words. **The merge is the approval of the "what".**
   When `merge_route.py <N> --spec` returns `reviewer`, the merge is the pre-merge reviewer's (S-1.99): open it as `dev-code` step 11 item 2 says (`create_session`, the fixed two-line prompt with this PR) instead of running `dev-ship`; it does not open: the run below follows. A PR with several `Refs` lines (S-1.95) opens none: the guard needs one issue, and the message says "הסוקר שלפני המיזוג לא נפתח: ה-PR מכיל כמה הצעות".
   The merge is not asked in the question window (S-3.13). When Dolev is in the chat (the one
   test of `reference/chat-decisions.md`, S-1.70; when it fails, no merge runs), CI is
   green on the last push (or the billing flag is on, or the repo has no CI, and the local
   checks passed), and no unticked box is left in the PR body's open questions: the chat
   message ends with the PR's number, the CI state (or "ה-CI לא רץ: החיוב חסום"), one line on
   why the PR came to Dolev (the `line` `merge_route.py <N> --spec` prints for the
   PR's issue; `reference/pipeline.md`, "מה הולך לדולב", S-1.98) and the fixed
   line "החלון שקופץ עכשיו הוא שאלת המיזוג: אישור ממזג, דחייה משאירה בסקירה", then run `dev-ship`
   on the PR at once; its permission window is the question, and declining it leaves the PR
   for review (`dev-ship`, step 5). An unticked box: wait for his answer. The test fails (an
   orchestrator's child among them): the message is the hand-off. A fix he asks for in
   words revises the file on the same branch (step 8, a revision).

## Golden rules

- Only on Dolev's request for that issue; his "תכתוב אפיון ל-#N" is the approval of a proposal,
  and so is the sprint's milestone on it, when the orchestrator sends a child (S-2.14).
  A task like #230 comes from `dev-code` instead, like any approved task.
- Never merge here. The merge is `dev-ship`'s, on his typed request or his approval in the
  permission window (S-3.13), and it is the approval.
- Never invent a requirement or business data; a gap is an open question in the PR body.
- A spec says what, not how (the README's "מה, לא איך"): no detail an owner doc holds is
  copied into it; the "how" belongs to the Plan.
- One spec per repo, `docs/specs/<repo>.md`; a topic is a chapter in it, never a new file.
- A part's id never changes and a used number never returns; a dropped part is deleted,
  never marked "מחוץ להיקף".
- A dependency between parts is written in the spec, never guessed later.
- A proposal's PR says `Refs #N`, never `Closes`; several proposals in one PR each keep their
  own issue and their own `Refs` line (S-1.95).
- No issues are opened here: after the merge, `dev-ship` moves the proposal on, or `dev-issue` breaks it into children (S-1.102).
