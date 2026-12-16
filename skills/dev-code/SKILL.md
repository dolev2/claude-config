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

- `repo_skills` lists a repo-specific code skill? Use it instead.
- `ready` is `False`? Offer `dev-setup` and stop.
- `drift` (or `lint`) not empty? Fix it as `reference/drift.md` says, then go on (S-1.87).
- In a cloud session (`CLAUDE_CODE_REMOTE=true`), run every `gh` command below through the table in `reference/cloud.md`.
- Note `default_branch` (written `<default>` below) and `current_sprint`.

## Read first

In **`$HOME/.claude/skills/dev-setup/reference/`**: `pipeline.md` (the label vocabulary and the rules every phase shares),
`issue-body.md` (how to read the full context of an issue, the Plan format), `git-flow.md` (one
issue per run, the worktree, the branch/PR convention, rebase and CI before a merge), `tests.md`,
`review-app.md`, `ux.md` (the user-experience check), `specs.md` (marking the part Done),
`chat-decisions.md` (the hand-off question), `follow-ups.md` (the follow-up tasks of the
hand-off) and `process-tasks.md`. Read them before step 1, every run.
`web-guidance.md` only when the task writes or changes web code (its "מתי זה חל").
Then the repo's **`CLAUDE.md`**: its working rules and its test commands.

## Execute

1. Check the WIP gate before starting a **new** issue (repairs are exempt). A named issue
   labelled `paused` gets the question of step 2 first, before this gate:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "repos/{owner}/{repo}/issues?state=open&labels=status:in-review" \
     --no-pulls --field number --field title --field html_url
   ```
   **`wip-limit` or more (`python "$HOME/.claude/skills/dev-setup/scripts/params.py" value wip-limit`): do not start without asking.** List them for Dolev and ask whether to go
   ahead anyway. Continue only on an explicit yes. The gate (what counts, what is exempt, and
   why an orchestrator child skips this step: the orchestrator checked it, or, for a child
   that planned the issue in this turn, `sprint_state.py --may-code` did, `dev-plan` step 8):
   `reference/git-flow.md`.

2. Find the work. If Dolev named a specific issue, take that one, even outside the current
   sprint (say so); a named issue labelled `paused` is asked about first (below). Otherwise, **inside the current sprint only**, repair first, then bugs,
   then the sprint order (`reference/dependencies.md`; the sprint scope: `reference/pipeline.md`):
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/rank_issues.py" --status needs-repair --status ready-to-execute
   ```
   An empty list means the sprint is clear. Say so and stop.

   **A named issue labelled `paused`:** before anything else, even the WIP gate of step 1 and
   the blocked check, ask the question of `reference/chat-decisions.md` ("משימה מושהית שדולב
   ביקש במספר"; the reason: `pause_reason.py <N>`), unless it was already asked for this request (rule 5
   there: `dev-next` asked, or `dev-plan` asked before the plan that started this code).
   "לא להתחיל": the chat line of rule 4 there, and stop. No window: write the question and
   stop (rule 6 there).

   **Skip blocked issues and umbrellas**, named or not. Take the first row, top down, without
   `BLOCKED by` and without `UMBRELLA` (an issue with an open sub-issue is not worked on
   itself, `reference/dependencies.md`). Name each row you skipped, with its open blockers or
   sub-issues, in the run summary. Do not relabel it. If every row is skipped, say so and stop.

   **Take exactly one issue per run** (`reference/git-flow.md`; the issues one `dev-plan` run
   planned run one after the other, each a run of its own: the exception there).
   An issue that still carries the old `status:waiting-approval` is ready to execute
   (`reference/pipeline.md`; `rank_issues.py` already reads it so).

3. **Read the whole thread before touching code**: body (including Plan), every comment,
   every sub-issue. A `needs-repair` issue carries the reason in the newest comments; a
   sub-issue labelled `bug` is part of the same work and is fixed on the same branch unless it
   clearly stands alone. Also read what is already on the branch and in any open PR, and the
   part the issue's `אפיון:` line names (`python "$HOME/.claude/skills/dev-setup/scripts/spec_part.py" <N> --ref origin/<default>`; a bug with
   no short plan yet: `python "$HOME/.claude/skills/dev-setup/scripts/spec_part.py" <file> <S-x.y> --ref origin/<default>`, with the ids of
   the related task's line; `reference/specs.md`, "קריאת האפיון"): the approved
   "what" the code delivers.
   A search agent (`Agent` with `subagent_type: "Explore"`) gets `model` and `effort` of the
   row `search` (`reference/models.md`, S-1.104).

   **A task whose deliverable is a spec** (its Plan says so, like claude-config #230): no code.
   Run `dev-spec` on it from its step 2 (`reference/specs.md`); it opens the PR and hands off.

   **A manual task** (only Dolev can carry it out: Claude has no access) that reached Execute:
   stop before any code. Write what he must check or answer as unticked boxes in the
   open-questions section, move it to `status:plan-questions` with a comment, and open no PR
   (`reference/pipeline.md`, the `status:plan-questions` row).

   **A bug without a Plan.** A `bug` issue skips planning (`reference/pipeline.md`), so its
   Plan may still read `_טרם נכתבה תוכנית._`. Then, before step 4 and before any code
   (a bug that already has a Plan, from `dev-plan` or a repair round, follows that Plan):
   1. **Context:** also read the task named in the form's "משימה קשורה" field, at least its
      goal and its Plan. That is usually where it says what the code was meant to do.
   2. **Scope check:** the fix deletes a file, a feature or data, changes a contract, or adds a
      dependency (`reference/specs.md`, "באג", item 4): stop before any
      code. Move `status:ready-to-execute` → `status:explore`, comment saying which condition,
      and open no PR; `dev-plan` writes it a full Plan, and its code then starts with no
      approval, like any plan. The number of files, or a change the user sees, does not stop
      a bug: most bugs are visible. A bug that is unclear goes to `status:plan-questions` with the question
      (golden rules).
   3. **The slug:** from the title, in English, 2–5 kebab-case words
      (`claude/issue-<N>-<slug>`, `reference/git-flow.md`). A Hebrew title is translated for its
      meaning, never transliterated.
   4. **Write the short plan for a bug** into the issue body (`reference/issue-body.md`,
      "תוכנית מקוצרת, לבאג"), with the body-editing rules there: a fresh read, the sections a
      person wrote kept letter for letter, LF. It names the part the bug breaks (`- **אפיון:**`,
      from the related task's spec line) and the branch, so step 4 creates it on the remote as
      for any Plan.

4. **Work in a worktree (in a cloud session: its own clone), never by switching branches in
   the shared working copy** (`reference/git-flow.md`). The branch is the one the Plan names, `claude/issue-<N>-<slug>`
   (a bug without a Plan: the one its short plan from step 3 names); if it
   does not exist on the remote, create it there first
   (`git push origin origin/<default>:refs/heads/claude/issue-<N>-<slug>`). Then:
   - the session already runs in its own worktree: check out the branch there;
   - a cloud session: check out the branch directly in its own clone, no worktree, and never
     the branch the service may have named for the session (`reference/git-flow.md`);
   - otherwise use the `EnterWorktree` tool if it is available, or `git worktree add` as in
     `reference/git-flow.md`, and run every later command inside that folder.

   Then `/rename <repo>: claude/issue-<N>-<slug>` (`<repo>` without the owner); in a cloud
   session, the session title instead, in the same form
   (`reference/git-flow.md`).

5. Implement, following the Plan and the repair comments, and the repo's `CLAUDE.md`. Add
   tests as the Plan's "בדיקות" lists them, by the table in `~/.claude/rules/code-tests.md`,
   unless the repo's CLAUDE.md defines a manual check instead of a suite (`reference/tests.md`).

   **A task with web code** (HTML, CSS, JavaScript, React; `reference/web-guidance.md`, "מתי זה
   חל"): before writing it, search and retrieve the guides, write by them, and run the
   legacy scan on the changed web files once the code is committed, before step 6, as that
   file says. A guide that contradicts a rule of the repo stops the run before that part, with
   no PR: ask, as that file says.

   **A "החלטה רוחבית" sub-heading in the Plan becomes a decision page in the same PR**
   (`~/.claude/rules/code-general.md`, "ב-`docs/decisions/`"): `docs/decisions/<N>-<slug>.md`,
   from `$HOME/.claude/skills/dev-setup/templates/decision.md`, filled from the draft. The repo's
   first such page creates the folder, and the file guide gets a `docs/decisions/*.md` row. The
   rule or doc that relies on the decision gets a one-line pointer to the page, never a copy of
   it. A page that replaces an older one: the new page gets the `**מחליף:**` line, and the old
   page's status line becomes `הוחלף ב-[<file>](<file>)`, the only edit an existing page ever gets.

   **Then the spec, in the same PR** (`reference/specs.md`): under every id on the issue's
   `אפיון:` line, the line `**מצב:** Done (#<N>)`, as the first non-empty line under the
   part's heading. A part that several tasks build (`פתוח (#12, #13)`): delete this issue's
   number from the line, and write Done only when no other number is left in it. A child whose
   part names its parent (S-1.102): a breakdown's child writes `Done (#<N>)` on its own part;
   a split's child writes `Done (#<parent>)` only when it is the parent's last open sub-issue,
   and otherwise leaves the line (`reference/specs.md`, "סימון Done"). A bug marks
   nothing: its part is already Done. A repair round finds the line already there. Before the
   push in step 9, `--toc` rewrites the table of contents, which shows each part's status,
   and then `--no-issues` passes:
   `python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py" --toc`, then
   `python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py" --no-issues`.
   In claude-config itself, run them from the repo (`skills/dev-setup/scripts/spec_check.py`):
   the copy in `$HOME/.claude` is the one the session started with, and may be behind `main`.

   **A task labelled `strong-model`** (Dolev's hand-set mark, S-1.105): read the labels
   of the issue at the start of every stage, and run each stage's work in an `Agent` on the
   row `escalated` (`models.py row escalated`, `reference/models.md`, "הסלמה ועקיפה"). Never
   add or remove the label.

   **While writing, run only the test files of what changed**, never a full suite; a failing
   test reruns alone (`reference/tests.md`). The full run comes once, in
   step 7.

   **When the Plan has "עבודה במקביל", write the parts in parallel**, one agent per part, as
   `$HOME/.claude/skills/dev-setup/reference/parallel.md` says, then go on to step 6. No such
   sub-heading (`reference/issue-body.md`): write it all here, in sequence.

6. **Rebase onto the default branch before running the tests:**
   ```bash
   git fetch origin <default>
   git rebase origin/<default>
   ```
   Rebase, never merge. **A conflict: first `toc_rebase.py`** (`reference/git-flow.md`,
   S-4.23). Exit 0: the rebase finished; one line in the hand-off says a conflict in a spec's
   table of contents was resolved on its own. **Otherwise stop:** the rebase is already
   aborted; leave the issue's status as it is, comment with the conflicting files, open no PR.

7. Run the repo's checks, as `reference/tests.md` says: the commands from CLAUDE.md,
   plus any conditional suite whose area the diff touches
   (`git diff --name-only origin/<default>...HEAD`), or the manual check a suite-less repo
   defines. This is the full run, once: the lint, then the suites of different areas at the
   same time, in one Bash command with a log and an exit code per suite (`reference/tests.md`). After a fix for a failure here, only the lint and the full suite
   of the area the fix touched run again.

   **The size warning**, after the full run, so it never waits on the CI (S-1.113):
   `python "$HOME/.claude/skills/dev-setup/scripts/size_check.py" --base origin/<default>`
   (in claude-config, from the repo: `skills/dev-setup/scripts/size_check.py`). It never
   fails; each warning it prints is a line in the hand-off, with its questions.

   **The same stage's tests failing twice (S-1.105, case 1), or a bug the review agent of
   step 10 found that the first fix did not close (case 2):** escalate. Write one comment on
   the issue, `<!-- escalation: <stage> <reason> -->` (the stage `code`, the reason in a
   few Hebrew words), and run the fix in an `Agent` on the row `escalated`
   (`models.py row escalated`). Go on in this session, and run every later fix of this task in an `Agent` on `escalated` too; every child after it opens on
   `escalated`, because `sprint_state.py` reads the marker. A repair round of Dolev's is
   case 3: its child already opened on `escalated`.

   **A failure to run the tests is not permission to skip them.** If the install or the run
   fails, stop: leave the issue's status as it is, comment with the exact error, open no PR.

   **The skill evals**, in a repo that has `evals/run.py` (claude-config), when the diff
   touches a skill, `skills/dev-setup/reference/` or `evals/` (`reference/tests.md`):
   `python evals/run.py` (each case on the model of its skill's row in the table, S-1.106), once, after the full
   run, **unless the issue is in the current sprint: then they do not run in the PR, but once
   at the sprint's end, save for the exceptions** (`reference/tests.md`, S-1.101). It picks
   the cases from the diff itself, and prints one line per skill. Exit 1 is a failed case. Exit 2 is "not run", and the "לא הורץ" line says why: `bubblewrap` or
   `socat` missing (install them, the command in `reference/tests.md`, and run it again),
   no `origin/<default>` to diff against (fetch it), or no result. A failed case is a
   failing test: fix the skill, or the case when the rule changed on purpose (never a case
   in `evals/holdout/`); a failed case of a skill the diff does not touch first runs on
   `<default>`, as `reference/tests.md` says, and one that fails there too is not fixed
   here. Run each failed case again, in a run of its own (`--case <name>`,
   `reference/tests.md`), one after the other, never at the same time. A stop at the cost
   ceiling is not a failure: say what ran. On Windows it does not run: say so in the
   hand-off.

8. If the plan turns out to be wrong mid-implementation, do not silently deviate. Update the
   Plan in the issue body (read it fresh first) and add a line to the plan log.

9. Open a PR against `<default>` whose body contains `Closes #<N>`. If a PR is already open
   from a previous round, push to it with `git push --force-with-lease` (step 6 rewrote the
   commits), never a plain `--force`. **Do not merge here.**

10. **While CI runs: review the diff and start the app.** Right after the push, note the
    pushed head as `<sha>` (`git rev-parse HEAD`): the review reads that commit, so a fix you
    make meanwhile does not move it. Then, in one message, so all three run at the same time:
    - **CI**, in every environment: `wait_ci.py` on `<sha>`, in the background
      (`run_in_background`; its exit wakes the session), never `gh pr checks --watch` or
      `subscribe_pr_activity` (PR events belong to the session that merges):
      ```bash
      python "$HOME/.claude/skills/dev-setup/scripts/wait_ci.py" --sha <sha>
      ```
      Its first line: `success`, `billing-flag <since>` (the billing flag was already on: no
      wait), `failure` (then a line per failed check: name, conclusion,
      link), `billing <link>` (GitHub failed it for billing and the billing flag is on; a
      second line `not-written <reason>` when it could not be written), `timeout pending`,
      `timeout not-started`, `none` (no `pull_request` workflow in
      the checkout; say "אין CI בריפו" in the hand-off), or `error` (GitHub could not be read;
      then gh's message: run it once more, and a second `error` is a stuck CI, below).
      `billing` is never a test to fix: tell Dolev in one line that the flag is on and which
      run showed it (an orchestrator's child: in a comment on the issue). With `not-written`
      it is a stuck CI, below; without it, and `billing-flag`, the hand-off goes on without CI,
      on the local checks of step 7 (S-1.54, `reference/git-flow.md`, "דגל החיוב").
    - **A review agent**: the `Agent` tool, no `isolation` (it reads this worktree), with
      `model` and `effort` of the row `code-review` (`models.py row code-review`;
      `reference/models.md`, S-1.104): it never inherits the cheaper model of the code.
      Its brief holds the full Plan, the spec part, `<sha>`, the diff command
      `git diff origin/<default>...<sha>`, and pointers to the repo's `CLAUDE.md` and the rules
      in `~/.claude/rules/`. Its rules: read only; never edit a file or run a command that
      writes (commit, push, install, `gh issue edit`, `gh pr comment`); return a list of
      findings, each with file and line, a kind (bug / departs from the Plan / departs from the
      user experience / cleanup), and one sentence on why. On a repair round it reviews the
      whole diff of the PR.
    - **The app for review**, from the worktree, as `reference/review-app.md` says:
      the command, ports and URL come from the repo's `CLAUDE.md`: `פקודה` in a cloud session,
      `פקודה ב-Windows` (else `פקודה`) on a computer. In a cloud session where every command is
      Windows-only, no app starts, and the hand-off carries the fixed line of `review-app.md`
      ("מתי מדלגים", S-4.22). Its outcome is one of: a
      link to the PR's app (started now, or already running from this branch), a link with a
      warning that names who holds the port, or a line saying why there is no link (the repo
      has no app, CI, every command is Windows-only in a cloud session, the app failed to start).
      In a cloud session it runs inside the session: report its port with `report_preview_port`. A failure
      here does not block the hand-off: say so in it.

    **Once the app is up, check the user experience yourself**, as `reference/ux.md` says: walk
    the Plan's "חוויית משתמש" section (none in the Plan: what the spec part says the user
    sees) in the built-in browser, at desktop and phone width; in a
    cloud session, in a headless Playwright script at 1280 and 375. In every environment, finish
    with the hand-off screenshots of the changed screen, as files (`reference/ux.md`,
    "צילומים למסירה"); step 11 sends them. A gap
    inside the Plan is fixed like a review finding; one outside it is a product follow-up task
    (`reference/follow-ups.md`). No app
    (or no browser at all): check what you can (output, messages) and say what was not
    checked. A plan with "אין ממשק" skips this.
    The short plan of a bug does not: its "חוויית משתמש" section with content is checked, and
    only its "אין ממשק" line skips this. The screenshots follow the same rule.

    **When the agent returns**, check that `git status --porcelain` in the worktree is still
    empty (the agent wrote nothing), then decide each finding: right and inside the Plan: fix
    it. Wrong: note it with the reason. Right but outside the Plan: do not fix it; it is a
    product follow-up task in the hand-off (`reference/follow-ups.md`); a bug stays a bug. Fixes are committed, the lint and the full suite of each area
    a fix touched run again (a file outside every area: all of step 7), and the
    push is followed by a new `wait_ci.py` on the new head: the first wait may have finished on
    the old one. **One review round only**: a fix is not reviewed again. The app
    runs from the worktree, so it picks the fix up; if its server does not reload on its own,
    restart it (`reference/review-app.md`: stop it, then start it again).

    **Red CI:** fix it in this run if the cause is clear, otherwise leave the status as it is and
    report the failing job with a link. A fix reruns the lint and the touched area's suite, as
    above. A red PR is never handed to Dolev for review. The same holds when the checks fail
    after a fix: leave the status as it is, and comment on the PR with the exact error.

    **Red CI in an orchestrator's child** (S-2.15), instead of the paragraph above:
    1. `failure`: read the failed job's log (`gh api repos/<repo>/actions/jobs/<id>/logs`, the
       id from the check's link), fix it on the same branch, rerun the lint and the touched
       area's suite, push, and run `wait_ci.py` again on the new head. No limit on the rounds.
    2. A failure the branch cannot fix (a missing key, a host the network blocks),
       `timeout pending`, `timeout not-started` or a second `error`: a comment on the issue (what failed, what
       was tried, the check's link; for `error`, gh's message), the label does not move, and the turn ends with no
       hand-off. The orchestrator brings it to Dolev as a stuck child.

    **No hand-off**, for any reason: stop the app and delete the registry file (`reference/review-app.md`): there is nothing to review.
    No screenshots either.

    Go on to step 11 only when the agent has returned, the user-experience check is done, and CI
    is green on the last push (`wait_ci.py` printed `success` on it; `none`: the agent alone;
    `billing-flag`, or `billing` without `not-written`: the agent alone, as for `none`).

11. Hand off:
    ```bash
    gh issue edit <N> --add-label "status:in-review" --remove-label "status:ready-to-execute"
    # (or --remove-label "status:needs-repair" on a repair round)
    # (and --remove-label "status:waiting-approval" when the issue still carries that old label)
    ```
    Then comment on the issue, in Hebrew, with what changed, what you tested, and anything Dolev
    should look at. On a repair round, say which of his points each change addresses. The
    comment has a "סקירת קוד" line: how many findings, which were fixed, and which were not and
    why, a "מודלים" line, printed as it is by
    `python "$HOME/.claude/skills/dev-setup/scripts/usage.py" models <N>` (with `--repair` on a
    repair round; S-1.104, `reference/usage.md`), and a "חוויית משתמש" line:
    what was checked, at which widths, what was fixed, and what
    was not checked and why. A task with web code adds the `מדריכי ווב:` line, with its scan
    warnings (`reference/web-guidance.md`, "שורת המסירה"). A "CI" line: green, the head it ran on, and how many fix rounds
    there were (or "אין CI בריפו"; with the billing flag on: "ה-CI לא רץ: החיוב חסום (דגל
    החיוב דולק מ-<since>)"; after `billing`, `<since>` is the date of
    `billing_flag.py status`). When the sprint rule of step 7 skipped the skill evals, the
    "תרחישי הסקילים" line of `reference/tests.md` (S-1.101). When the skill evals ran
    (step 7), a "תרחישי הסקילים" line: the lines `evals/run.py` printed, the model, and a line for each case that ran again, with
    its result; a case that failed in the full run and passed again with no code change between
    the two is marked "לא יציב", with its skill, and points to its open issue or to its follow-up
    task (`reference/tests.md`); a case that also failed on `<default>` is marked there as existing, with
    the commit it ran on and its result, and is a follow-up task below. The app's outcome
    from step 10 goes into that comment and into the chat message, with one line on what to
    open in it. After the "סקירת קוד" line, it has the fixed heading `#### משימות המשך`: one item per task, opening with its kind (`מוצר` or
    `תהליך`) and its fields, or "אין משימות המשך" (`reference/follow-ups.md`; a process task
    passes the filter of `reference/process-tasks.md`). Both end with the next step, in one
    line: to merge, Dolev says "תמזג את #<N>" in the chat (when the run of S-3.13 below follows,
    the chat message adds that the permission window about to open is the merge question); for a
    fix, he moves the issue to `status:needs-repair` with a comment. An orchestrator's child
    writes "המיזוג: בחלון ההרשאה, מהמתזמר" instead (S-2.18).

    **Then record the session's consumption on the issue** (S-1.103, `reference/usage.md`):
    `python "$HOME/.claude/skills/dev-setup/scripts/usage.py" record <N>`, with `--repair` on a repair round. A failure there stops nothing: one line
    in the chat message (an orchestrator's child: in a comment on the issue).

    **Bring the result to Dolev**, right after the comment, in this order:
    1. **The chat message opens with the link to the PR's changes**,
       `https://github.com/<repo>/pull/<PR>/files`, first in its link list, named in Hebrew
       like every link there ("השינויים ב-PR #<PR>").
    2. **The screenshots:** `SendUserFile` with the files from step 10 and a Hebrew caption
       (desktop, phone; on Windows desktop only). On Windows the message also carries the fixed
       "לא צולם ברוחב טלפון" line from `reference/ux.md`. None: the "לא צולם: <למה>" line from
       `reference/ux.md` is in the message instead. A task with no interface has neither.
    3. **The `diff` blocks of the `.md` files**, after the bottom line and the change map
       (S-1.65; the rule: `reference/chat-decisions.md`, "ה-diff של קובצי MD"):
       `md_diff.py --base origin/<default> --head HEAD --pr-url <the link of item 1>`, pasted as
       it prints; it prints nothing when no `.md` file changed. An orchestrator's child skips
       it: it has no chat message.
    4. **The diff pane:** open it only if the session has a tool for it (`show_pane`); otherwise
       the link above is the way in, with no line about it.

    **Then, when Dolev is in the chat: the follow-up tasks first, then the merge** (S-3.13;
    `reference/chat-decisions.md`). The label is already `status:in-review`, so a run nobody
    answers stays right. **"Dolev is in the chat" is the one test of
    `reference/chat-decisions.md` (S-1.70)**; an orchestrator's child never passes it. When it
    fails, or a call to the window is refused, the merge never runs (item 4).
    1. **Each follow-up task, one per question window** (`AskUserQuestion`), after the checks
       of `reference/follow-ups.md`, "לפני השאלה", with its options, the recommended one first; each proposal opens with `dev-issue`. After the last one,
       one comment on the issue: each task's kind, what was chosen, and the proposal's link and
       repo, and for each task asked its decision line `<!-- follow-up: <key> -->`, the key from
       `follow_ups.py --issue <N>` (`reference/follow-ups.md`, "התגובה אחרי הבחירה"). After each choice, one line in the chat on what changed. The test fails, or the
       call to the window is refused: each task opens as a backlog proposal in `Triage`
       (`reference/follow-ups.md`), followed by the same one comment, with the proposals that
       opened, and no decision line (not asked yet). An orchestrator's child opens none: they stay in the comment, for the
       orchestrator's window.
    2. **When `merge_route.py <N>` returns `reviewer`** (S-1.99), and the four conditions below hold with Dolev in the chat, the merge is the pre-merge reviewer's: open it with `create_session` instead of running `dev-ship`.
       `source_url` of the repo, `model` and `effort` from `models.py row merge-review`, the title `<repo>: סוקר לפני מיזוג #<PR>`, no `extra_allowed_tools` and no `environment_id` (so `guard_create_session.py` adds no window). The prompt is fixed, two lines: `<!-- pre-merge-reviewer: <owner>/<repo>#<PR> -->`, then `הרץ את dev-merge-review`, with nothing about the code.
       The chat says, in one line, with the link to the reviewer's session, that when it writes no review the PR waits for Dolev, and the hand-off comment says "המיזוג: אצל הסוקר שלפני המיזוג". The reviewer does not open (no tool, the window declined, an error): the run below follows, and its message says "הסוקר שלפני המיזוג לא נפתח: <למה>" instead of the `line`. A session on the desktop has no `create_session`: it goes the same way. An orchestrator's child opens no reviewer (S-2.29).
    3. **The merge is not asked in the question window.** Only when Dolev is in the chat (the
       test above) and all four conditions of S-3.13 hold (the hand-off above is done; CI is green on the last push, or the billing flag is
       on or the repo has no CI (`none`) and the local checks of step 7 passed; no unticked box in the open-questions section
       of the issue or the PR; the follow-up tasks were asked), write the message below in the
       chat, then run `dev-ship` on the issue at once. The merge's permission window is the
       question: approving it merges, and `dev-ship` stops the app and cleans up the worktree
       and branch, so step 12 does not apply. Declining it leaves the issue in `status:in-review`
       (`dev-ship`, step 5).
    4. **The message before the window:** the PR and the issue, the link to the PR's changes,
       the CI state (or "ה-CI לא רץ: החיוב חסום"), one line on why the PR came to Dolev (the
       `line` `merge_route.py <N>` prints; `reference/pipeline.md`, "מה הולך
       לדולב", S-1.98), and the fixed line
       "החלון שקופץ עכשיו הוא שאלת המיזוג: אישור ממזג, דחייה משאירה בסקירה".
    5. **When `dev-ship` does not run:** an unticked box (wait for his answer); the test fails
       (the follow-up tasks were not asked in a window either, so condition 4 fails too); an
       orchestrator's child (its contract forbids a merge; the orchestrator's merge is S-2.18). There the comment and
       chat message above are the hand-off, as before.
    6. **A fix** he asks for in words in the chat: move the issue `status:in-review` →
       `status:needs-repair`, comment on it with his words quoted, and start the repair round in
       this session (no WIP gate, like every repair).

12. **Unless the merge went through, keep the worktree until it**: the review app runs from it.
    If you entered it with
    `EnterWorktree`, leave it with `ExitWorktree` and keep it. The branch stays on the remote.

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

- Never merge here; the merge is `dev-ship`'s, on Dolev's typed request for that issue or his
  approval in the permission window after the run of S-3.13 (step 11).
- Never switch branches in the shared working copy; code is written in a worktree (in a
  cloud session, in its own clone).
- Never start an issue without reading its sub-issues.
- A bug without a Plan gets its short plan in the issue body before the first line of code
  (step 3).
- If an issue lacks context, do not guess: comment with the question, move it to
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
