---
name: dev-code
description: Runs the Execute phase of Dolev's Claude-assisted GitHub pipeline in the current repo — implements issues labelled status:ready-to-execute or status:needs-repair, opens PRs, and hands them to Dolev for review in status:in-review. Use in any of Dolev's repos whenever he asks to run/process Execute, or to implement a specific issue ("תממש את #12", "תריץ את שלב הקוד"). The merge itself is dev-ship's. Works in any repo that has the pipeline labels; if the repo has its own repo-specific code skill, use that instead. Pairs with dev-plan, which handles planning.
model: sonnet
effort: medium
---

# Execute phase

Part 2 of 2 of Dolev's GitHub × Claude Code pipeline (the other half is `dev-plan`). This
phase writes actual code, in a worktree, and hands the PR to Dolev. The merge, on his approval,
is `dev-ship`'s.

## Step 0: Orient

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

Then read `reference/orient.md` (what to do with the output; `reference/` is `$HOME/.claude/skills/dev-setup/reference/`). Note `default_branch` (written `<default>` below) and `current_sprint`.

Each step below names the file and section it needs, in `reference/`. Read it when you reach that step, not before.
The repo's **`CLAUDE.md`** (its working rules and test commands) is read before step 4.

## Execute

1. Check the WIP gate before starting a **new** issue (repairs are exempt). A named issue
   labelled `paused` gets the question of step 2 first, before this gate:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "repos/{owner}/{repo}/issues?state=open&labels=status:in-review" \
     --no-pulls --field number --field title --field html_url
   ```
   **`wip-limit` or more (`python "$HOME/.claude/skills/dev-setup/scripts/params.py" value wip-limit`): do not start without asking.** List them for Dolev and ask whether to go
   ahead anyway. Continue only on an explicit yes. The gate: `reference/git-flow.md`, "כמה issues בריצה אחת"
   (an orchestrator child skips this step).

2. Find the work. If Dolev named a specific issue, take that one, even outside the current
   sprint (say so). Otherwise, **inside the current sprint only**, repair first, then bugs,
   then the sprint order (`reference/dependencies.md`; the sprint scope: `reference/pipeline.md`, "ספרינטים"):
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/rank_issues.py" --status needs-repair --status ready-to-execute
   ```
   An empty list means the sprint is clear. Say so and stop.

   **A named issue labelled `paused`:** before anything else, even the WIP gate and the
   blocked check, ask the question of `reference/chat-decisions.md`, "משימה מושהית שדולב
   ביקש במספר" (the reason: `pause_reason.py <N>`), unless it was already asked for this request.
   "לא להתחיל": the chat line of rule 4 there, and stop. No window: write the question and
   stop (rule 6 there).

   **Skip blocked issues and umbrellas**, named or not. Take the first row, top down, without
   `BLOCKED by` and without `UMBRELLA` (an issue with an open sub-issue is not worked on
   itself). Name each row you skipped, with its open blockers or sub-issues, in the run
   summary. Do not relabel it. If every row is skipped, say so and stop.

   **Take exactly one issue per run** (`reference/git-flow.md`, "כמה issues בריצה אחת", including its exception).
   An issue that still carries the old `status:waiting-approval` is ready to execute.

3. **Read the whole thread before touching code** (`reference/issue-body.md`, "לפני שנוגעים ב-issue"):
   body (including Plan), every comment, every sub-issue. A `needs-repair` issue carries the
   reason in the newest comments; a sub-issue labelled `bug` is part of the same work and is
   fixed on the same branch unless it clearly stands alone. Also read what is already on the
   branch and in any open PR, and the part the issue's `אפיון:` line names
   (`python "$HOME/.claude/skills/dev-setup/scripts/spec_part.py" <N> --ref origin/<default>`; a bug with
   no short plan yet: `... spec_part.py <file> <S-x.y> --ref origin/<default>`, with the ids of
   the related task's line; `reference/specs.md`, "קריאת האפיון").
   A `finish-by-part` comment on the issue: read the part with `--ref <sha>` of that line instead.
   A search agent (`Agent` with `subagent_type: "Explore"`) gets `model` and `effort` of the
   row `search` (`reference/models.md`).

   **A task whose deliverable is a spec** (its Plan says so): no code. Run `dev-spec` on it
   from its step 2; it opens the PR and hands off.

   **A manual task** (only Dolev can carry it out: Claude has no access): stop before any
   code. Write what he must check or answer as unticked boxes in the open-questions section,
   move it to `status:plan-questions` with a comment, and open no PR.

   **A bug without a Plan** (its Plan reads `_טרם נכתבה תוכנית._`): `reference/bug-without-plan.md`,
   all four sub-steps, before step 4 and before any code.

4. Read the repo's **`CLAUDE.md`**. **Work in a worktree (in a cloud session: its own clone),
   never by switching branches in the shared working copy** (`reference/git-flow.md`; in a
   cloud session, "בסשן ענן"). The branch is the one the Plan names, `claude/issue-<N>-<slug>`;
   if it does not exist on the remote, create it there first
   (`git push origin origin/<default>:refs/heads/claude/issue-<N>-<slug>`). Then:
   - the session already runs in its own worktree: check out the branch there;
   - a cloud session: check out the branch directly in its own clone, no worktree, and never
     the branch the service may have named for the session;
   - otherwise use the `EnterWorktree` tool if it is available, or `git worktree add` as in
     `reference/git-flow.md`, and run every later command inside that folder.

   Then `/rename <repo>: claude/issue-<N>-<slug>` (`<repo>` without the owner); in a cloud
   session, the session title instead, in the same form.

5. Implement, following the Plan and the repair comments, and the repo's `CLAUDE.md`. Add
   tests as the Plan's "בדיקות" lists them, by the table in `~/.claude/rules/code-tests.md`,
   unless the repo's CLAUDE.md defines a manual check instead of a suite (`reference/tests.md`).

   **Read these only when the state applies:**
   1. **Web code** (HTML, CSS, JavaScript, React): `reference/web-guidance.md`. Retrieve the guides before writing, and run the legacy scan on the changed web files once committed, before step 6. A guide that contradicts a repo rule stops the run before that part, with no PR: ask, as that file says.
   2. **A "החלטה רוחבית" sub-heading in the Plan:** a decision page in the same PR, `docs/decisions/<N>-<slug>.md` (`reference/base-details.md`, "החלטות ומדריך קבצים").
   3. **A task labelled `strong-model`:** run each stage's work in an `Agent` on the row `escalated` (`reference/models.md`, "הסלמה ועקיפה"). Never add or remove the label.
   4. **"עבודה במקביל" in the Plan:** one agent per part, as `reference/parallel.md` says, then step 6. Without it, write it all here, in sequence.

   **Then the spec, in the same PR** (`reference/specs.md`, "סימון Done"): under every id on
   the issue's `אפיון:` line, the line `**מצב:** Done (#<N>)`, first non-empty line under the
   part's heading, with the cases of a part several tasks build, and of a breakdown or split
   child, as that section says. A bug, and an exempt task with no line, mark nothing. Before the push in step 9, rewrite the
   table of contents and check:
   `python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py" --toc`, then `... spec_check.py --no-issues`.
   In claude-config itself, run them from the repo (`skills/dev-setup/scripts/spec_check.py`).

   **While writing, run only the test files of what changed**, never a full suite; a failing
   test reruns alone (`reference/tests.md`). The full run comes once, in step 7.

6. **Rebase onto the default branch before running the tests:**
   ```bash
   git fetch origin <default>
   git rebase origin/<default>
   ```
   Rebase, never merge. **A conflict: first `toc_rebase.py`** (`reference/git-flow.md`).
   Exit 0: the rebase finished; one line in the hand-off says a conflict in a spec's table of
   contents was resolved on its own. **Otherwise stop:** the rebase is already aborted; leave
   the issue's status as it is, comment with the conflicting files, open no PR.

7. Run the repo's checks, as `reference/tests.md` says: the commands from CLAUDE.md, plus any
   conditional suite whose area the diff touches
   (`git diff --name-only origin/<default>...HEAD`), or the manual check a suite-less repo
   defines. This is the full run, once: the lint, then the suites of different areas at the
   same time, in one Bash command with a log and an exit code per suite. After a fix for a
   failure here, only the lint and the full suite of the area the fix touched run again.

   **The size warning**, after the full run:
   `python "$HOME/.claude/skills/dev-setup/scripts/size_check.py" --base origin/<default>`
   (in claude-config, from the repo: `skills/dev-setup/scripts/size_check.py`). It never
   fails; each warning it prints is a line in the hand-off, with its questions.

   **Escalation:** the same stage's tests failing twice, or a bug the review agent of step 10
   found that the first fix did not close: `reference/models.md`, "הסלמה ועקיפה".

   **A failure to run the tests is not permission to skip them.** If the install or the run
   fails, stop: leave the issue's status as it is, comment with the exact error, open no PR.

   **The skill evals** (`evals/run.py`, in a repo that has it, when the diff touches a skill,
   `skills/dev-setup/reference/` or `evals/`): when, how, the results and reruns:
   `reference/tests.md`, "תרחישי הסקילים". Inside the current sprint they do not run in the PR.

8. If the plan turns out to be wrong mid-implementation, do not silently deviate. Read the
   body fresh, update the Plan in the issue body, and add a line to the plan log.

9. Open a PR against `<default>` whose body contains `Closes #<N>`. If a PR is already open
   from a previous round, push to it with `git push --force-with-lease` (step 6 rewrote the
   commits), never a plain `--force`. **Do not merge here.**

10. **While CI runs: review the diff and start the app.** Right after the push, note the
    pushed head as `<sha>` (`git rev-parse HEAD`): the review reads that commit. Then, in one
    message, so all three run at the same time:
    - **CI:** `wait_ci.py --sha <sha>` in the background (`reference/wait-ci.md`: the command, its output lines, red CI, and when to go on).
    - **A review agent**: the `Agent` tool, no `isolation`, with `model` and `effort` of the
      row `code-review` (`models.py row code-review`; `reference/models.md`). Its brief holds
      the full Plan, the spec part, `<sha>`, the diff command `git diff origin/<default>...<sha>`,
      and pointers to the repo's `CLAUDE.md` and `~/.claude/rules/`. Its rules: read only;
      never edit a file or run a command that writes (commit, push, install, `gh issue edit`, `gh pr comment`); return a list of findings, each with
      file and line, a kind (bug / departs from the Plan / departs from the user experience /
      cleanup), and one sentence on why. On a repair round it reviews the whole diff of the PR.
    - **The app for review**, from the worktree, as `reference/review-app.md` says (command,
      ports and URL from the repo's `CLAUDE.md`). In a cloud session it runs inside the session:
      report its port with `report_preview_port`. A failure here does not block the hand-off:
      say so in it.

    **Once the app is up, check the user experience yourself**, as `reference/ux.md` says:
      walk the Plan's "חוויית משתמש" section (none: what the spec part says the user sees) in the built-in browser at desktop and phone
      width; in a cloud session, a headless Playwright script at 1280 and 375. Finish with the
      hand-off screenshots as files (`reference/ux.md`, "צילומים למסירה"). A gap inside the
      Plan is fixed like a review finding; one outside it is a product follow-up task
      (`reference/follow-ups.md`). No app: check what you can and say what was not checked.
      A plan with "אין ממשק" skips this; the short plan of a bug skips it only on that line.

    **When the agent returns**, check that `git status --porcelain` is still empty, then
    decide each finding: right and inside the Plan: fix it. Wrong: note it with the reason.
    Right but outside the Plan: a product follow-up task in the hand-off; a bug stays a bug.
    Fixes are committed, the lint and the full suite of each area a fix touched run again, and
    the push is followed by a new `wait_ci.py` on the new head. **One review round only.** If
    the app's server does not reload on its own, restart it (`reference/review-app.md`, "עצירה").

    Go on to step 11 only when the agent has returned, the user-experience check is done, and
    CI is green on the last push (`reference/wait-ci.md`, "מתי ממשיכים למסירה").

11. Hand off: **the whole procedure is `reference/handoff.md`**. First, in its order: the label
    to `status:in-review` and the comment on the issue (an orchestrator child first stops the app: `reference/review-app.md`, "מתי עוצרים"; its lines, the follow-up tasks, the next
    step); the consumption record (`usage.py record <N>`); the result to Dolev (the link to the
    PR's changes first, the screenshots, the `.md` diff blocks).

    **Then, when Dolev is in the chat** (`reference/chat-decisions.md`; an orchestrator's child
    never passes it), the items of `handoff.md` section 5, numbered as there:
    1. The follow-up tasks, one per question window.
    2. `merge_route.py <N>` returns `reviewer`: open the pre-merge reviewer (`create_session`, the fixed two-line prompt).
    3. Otherwise the merge: the message of item 4, then `dev-ship`, whose permission window is the merge question. Never asked in the question window.
    4. The message before the window.
    5. When `dev-ship` does not run, the comment and the chat message are the hand-off.
    6. A fix he asks for in words: back to `status:needs-repair`, and a repair round in this session.

12. **Unless the merge went through, keep the worktree until it**: the review app runs from it (an orchestrator child has stopped it, and keeps it too).
    If you entered it with `EnterWorktree`, leave it with `ExitWorktree` and keep it. The
    branch stays on the remote.

## After the hand-off: the merge is dev-ship's

The issue stays in `status:in-review` while Dolev reviews the PR. **The merge signal is his
request in the chat** ("תמזג את #N", typed), **or his approval in the merge's permission window**
after the run of S-3.13 in step 11 (the rule: `reference/pipeline.md`; what counts as his
decision: `reference/chat-decisions.md`).
On that request, run **`dev-ship`** on the issue: it finds the issue's open PR, checks the open questions, rebases, tests, waits for CI, merges,
moves the issue to `status:done` and cleans up. This skill does not merge.

**After he declined the window**, do not run the same merge again on your own: it comes up
again only after a new hand-off of that PR (a repair round), or on his typed request.

A fix he asks for instead goes the other way: he moves the issue to `status:needs-repair`, and
the next run of this skill takes it as a repair round. A fix he writes in the chat after the
hand-off of step 11 does the same in this session.

## Golden rules

- When a task is opened, updated or closed, and by whom: `reference/who-opens-issues.md`.
- Never merge here; the merge is `dev-ship`'s, on Dolev's typed request for that issue or his
  approval in the permission window after the run of S-3.13 (step 11).
- Never switch branches in the shared working copy; code is written in a worktree (in a
  cloud session, in its own clone).
- Never start an issue without reading its sub-issues.
- A bug without a Plan gets its short plan in the issue body before the first line of code
  (step 3).
- If an issue lacks context, do not guess: write the question as an unticked box in its
  open questions (`reference/issue-body.md`) and in a comment, move it to
  `status:plan-questions` (Dolev's turn; his answer sends it back to `status:explore` for a
  plan update), and flag it in the summary.
- Never touch an issue whose status is not Claude's turn (`ready-to-execute`,
  `needs-repair`, and the old `waiting-approval`, read as ready), except for what Dolev chose or asked for after the hand-off of step 11.
- One issue per run, and the WIP gate before a new one (`reference/git-flow.md`). The
  issues one `dev-plan` run planned are several runs in one session, one after the other (the
  exception there).
- Never start an issue that has an open "Blocked by" link.
- The sprint scope holds: a scan stays in the current milestone, and Claude never assigns
  one (`reference/pipeline.md`).
- Never open a PR from a branch that has not just been rebased onto `origin/<default>`, or
  whose tests ran before that rebase; never hand off a red PR.
- Never attempt to delete branches. The one exception: the temporary local branches of the
  agents in step 5, once their commits are on the issue branch.
- An agent never pushes, and never writes outside the path prefixes the Plan gave its part;
  what it needs outside them goes to its report as a request to the main session.
  The review agent of step 10 writes nothing at all.
