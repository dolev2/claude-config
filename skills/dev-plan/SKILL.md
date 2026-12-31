---
name: dev-plan
description: Runs the Plan phase of Dolev's Claude-assisted GitHub pipeline in the current repo — reads issues labelled status:explore (new ones, and plans Dolev answered), researches feasibility, writes a plan into the issue body, and starts the code at once (dev-code) when the plan has no open question. Use in any of Dolev's repos whenever he asks to run/process the Plan phase, to plan a specific issue ("תתכנן את #12"), or to check what is waiting for Claude to plan. Works in any repo that has the pipeline labels; if the repo has its own repo-specific plan skill, use that instead. Pairs with dev-code, which handles Execute; dev-ship merges.
model: opus
effort: high
context: fork
---

# Plan phase

Part 1 of 2 of Dolev's GitHub × Claude Code pipeline (the other half is `dev-code`, covering
Execute, up to a PR in review; `dev-ship` merges). This phase reads issues, researches feasibility, and writes a plan: **no
feature code, and no branch switching in the working copy, in any environment, a cloud
session included**. The plan is not a gate (`reference/pipeline.md`): a plan with no open
question goes straight to `dev-code`, in this session (step 8).

## Step 0: Orient

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

Then read `reference/orient.md` (what to do with the output; `reference/` is `$HOME/.claude/skills/dev-setup/reference/`). Note `default_branch` (written `<default>` below) and `current_sprint`.
In a cloud session (`CLAUDE_CODE_REMOTE=true`), run every `gh` command below through the table in `reference/cloud.md`.

Each step below names the file and section it needs, in `reference/`. Read it when you reach that step, not before.
The repo's **`CLAUDE.md`** (where its requirements and decisions live, its working rules, and its issue wording: headings, dependency line, Plan sub-headings) is read before step 2.
The body headings come from the task and bug forms, read from where `issue_forms` points (the repo, or `<owner>/.github`). An issue opened under older headings keeps them: edit it in the headings it already has.

## Steps

1. Find the work (the sprint order and blocks: `reference/dependencies.md`; the sprint scope: `reference/pipeline.md`, "ספרינטים"). If Dolev named a specific issue, plan that one, even outside the current
   sprint (say so in the summary). Otherwise, **inside the current sprint only**:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/rank_issues.py" --status explore
   ```
   The first line names the sprint. An empty list means the sprint has nothing left to plan.
   Say so and stop.

   **A named issue labelled `paused`:** before anything else, even the blocked check, ask the
   question of `reference/chat-decisions.md`, "משימה מושהית שדולב ביקש במספר" (the reason:
   `pause_reason.py <N>`), unless it was already asked for this request. "לא להתחיל": the chat line of rule 4 there, and stop. No window: write the question and stop (rule 6 there).

   **Skip blocked issues.** Take rows top down, without `BLOCKED by`, and name each row you
   skipped, with its open blockers, in the summary. Do not relabel it. If every row is blocked,
   say so and stop. A blocked issue Dolev named: say by what, and plan it only when he
   explicitly asks.

   **Up to `plan-batch` issues per run** (`python "$HOME/.claude/skills/dev-setup/scripts/params.py" value plan-batch`,
   `reference/params.md`): the top unblocked rows. The WIP gate applies to Execute, not here.

   `status:plan-questions` is Dolev's turn, never scanned here. When he answers, he moves the
   issue to `status:explore` (in the chat with you: move it yourself and go on).

2. For each issue, **read the whole thread first** (`reference/issue-body.md`, "לפני שנוגעים ב-issue"):
   body, every comment, sub-issues, linked PR, and its "Blocked by" links, with at least the goal
   and Plan of each blocker: the plan you write builds on what it delivers. **Read the issue's part in the spec**
   (`reference/specs.md`, "קריאת האפיון"):
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/spec_part.py" <N> --ref origin/<default>
   ```
   That part is the approved "what" and "why"; the plan is the "how".

   **The gate: no open part, no plan.** An issue that is not a bug, and whose `אפיון:` line is
   missing or names a Done part, gets no plan and no branch: move it `status:explore` →
   `status:backlog` with the comment of `reference/specs.md`, "issue בלי אפיון" (it holds the
   three milestone cases and the text of each). It does not count toward the issues of the run,
   and the summary gives it a line of its own (step 8). **With no `אפיון:` line, first run**
   `spec_exempt.py <N> --ref origin/<default>` (`reference/specs.md`, "מי פטור מאפיון"): exit 0,
   plan it with the full plan; only Dolev can carry it out, the question path (step 7), with no branch and no `**Branch:**` line.

   **An issue with a Plan already** (Dolev answered, or its spec part changed): revise the plan
   in place, as `reference/plan-revision.md` says. A fresh issue is planned from scratch.

3. Explore the relevant code against an up-to-date default branch, **without switching branches
   in the working copy** (`reference/git-flow.md`, "עותק העבודה בכל שלב"):
   ```bash
   git fetch origin <default>                       # the latest code, into origin/<default>
   git show origin/<default>:path/to/file           # read a file
   git grep <pattern> origin/<default> -- <path>    # search the code
   git ls-tree -r --name-only origin/<default>      # list the files
   ```
   A search agent (`Agent` with `subagent_type: "Explore"`) gets `model` and `effort` of the
   row `search` (`reference/models.md`).
   **With the two commands of step 4, these are all the git commands the plan runs.** None of
   them is `git checkout` or `git switch`, and the plan needs no worktree (a cloud session
   included). Follow the pointers in `CLAUDE.md` to the requirements sources for anything that
   is a requirements question rather than a code one, and check the open questions of the
   sprint umbrella and related issues before asking something that may already be recorded.

   **A blocker found here stops this issue before step 4.** Exploration shows the issue needs
   something an issue still open delivers, and no link says so: add the "Blocked by" link and
   the `#B` on the dependency line now (step 5, "Keep the dependencies true"), then stop. No
   branch, no Plan, the status stays as it is, and the summary names it with that blocker. The
   one exception: Dolev named the issue and explicitly asked to plan it anyway.

4. Create the branch **on the remote**, off `origin/<default>`, without a checkout. If the
   issue's Plan already names a branch, use that name:
   ```bash
   git push origin origin/<default>:refs/heads/claude/issue-<N>-<slug>
   git ls-remote --heads origin claude/issue-<N>-<slug>
   ```
   No local branch is made: `dev-code` checks the branch out, in its worktree, when the code starts.
   Then `/rename <repo>: claude/issue-<N>-<slug>` (`<repo>` without the owner); in a cloud
   session the session title instead, in the same form (`reference/git-flow.md`).

5. Fill in the Plan section of the issue body, in the format of `reference/issue-body.md`
   ("סעיף ה-Plan", "עריכת הגוף") and the heading level the repo's issues use. **Read the body
   fresh right before the edit**, keep the human-written sections byte-identical, write the file
   with LF line endings, then `gh issue edit <N> --body-file <file>` and verify.

   **An issue coming back for a revision whose plan predates this format gets it in the same edit.**

   **An issue with a spec line gets the short Plan:** "בקצרה" (`- **אפיון:**`, `- **איפה באפיון:**`,
   "החלטות שמחכות לדולב"), then "פירוט טכני". No "חוויית משתמש": the part holds it.
   **The full plan is for a bug back in planning** (`dev-code` sends a bug that deletes
   something or changes a contract to `status:explore`) **and for an exempt task**: its template, with "חוויית משתמש" from
   the checklist of `reference/ux.md`, is in `reference/issue-body.md`. Any other task without an
   open part never gets here: the gate of step 2 sent it back.

   **The rules of the sub-headings are in `reference/issue-body.md`**, which owns them. Here, when to write each:
   1. **"איפה באפיון":** every plan of an issue with a part.
   2. **"בדיקות":** one line per change in the plan, by the table in `~/.claude/rules/code-tests.md`: the kind of test its row requires, the cases, and the test file.
   3. **"עבודה במקביל":** when the work touches more than one layer and splits into 2 to 3 parts with no file in common. If every file touches both sides, leave it out.
   4. **"החלטה רוחבית":** when the plan decides something other tasks will follow (a tool, an architecture or a work rule that outlives the task). A choice that holds for this task alone stays in "הגישה".

   **Check the scope before writing the plan.** These questions, every issue:
   - **Wider than its part?** The request goes beyond the part on the spec line: propose to
     Dolev to update the spec first, through `dev-spec`, and do not widen the plan. The proposal
     is the open question of the question path (step 7).
   - **Too big?** More than one PR that can be reviewed on its own: propose a split in chat
     (each sub-issue's title, one line of scope, the blockers between them). On Dolev's OK,
     split it with `dev-issue`; then plan the parts (they count toward `plan-batch`). Size is
     the reason to split, not dependency.
   - **No work of its own?** An issue that is only a question or a decision for a single task,
     with no PR of its own, moves into that task (an unticked box in its open-questions section,
     or a line in its Plan) and is closed with a one-line pointer. A blocker with work of its own
     stays a separate issue.
   - **Part of it belongs elsewhere?** Work an existing issue already owns is a line in "מה לא
     כלול, ואיפה כן", not part of this plan.
   - **Nothing Claude can do?** A task only Dolev can carry out takes the question path: what he
     must check or answer goes in as unticked boxes, and the issue moves to `status:plan-questions`.

   **Keep the dependencies true** (`reference/dependencies.md`). If exploration shows the issue
   needs something another issue delivers and no link says so, add the "Blocked by" link and the
   `#B` on the dependency line, with its reason (both, in the same run). A listed dependency that is not needed:
   remove both, and say why in the plan log. A business detail a person still owes is an open
   question, not a link. When Dolev explicitly asked to plan a blocked issue, write down what
   the plan assumes about a blocker that has no plan yet.

   **Content that belongs to another issue goes into that issue's body, never a comment.** A
   decision another task relies on is a line in its Plan section; a question it must answer is
   an unticked box in its open-questions section. The human-written sections stay byte-identical.
   If that issue's status is not Claude's turn, the edit is a step of this plan, made in Execute.

6. Set `area:*` if it is missing and the exploration made it obvious (only labels that exist).
   Add `process` when the issue turns out to be work-management, rules or claude-config
   alignment work, and `costs-money` when the plan needs an expense, with a line in "בקצרה"
   that the expense waits for Dolev (the vocabulary: `reference/pipeline.md`). Leave the milestone as it is.

7. Hand off, exactly one of two paths:

   **Ready path**: the plan stands on its own, with no open question:
   ```bash
   gh issue edit <N> --add-label "status:ready-to-execute" --remove-label "status:explore"
   ```
   The code itself starts in step 8, with its line in the chat.

   **Question path**: you would otherwise be guessing. Post the questions as a comment in
   Hebrew (numbered, each with the options you see and your recommendation, so Dolev can answer
   with a number), copy the same questions into the open-questions section as **unticked
   checkboxes** (`reference/issue-body.md`, "שאלות פתוחות"), and mark the blocked plan sections
   as pending. The comment is where Dolev reads; **the section is where the gate reads.**
   ```bash
   gh issue comment <N> --body-file <file>
   gh issue edit <N> --add-label "status:plan-questions" --remove-label "status:explore"
   ```
   **Then, when Dolev is in the chat** (the test: `reference/chat-decisions.md`, "המבחן של
   'דולב בצ'אט'"), ask the same questions in the question window (`AskUserQuestion`): one
   question per open question, at most four per call, your recommendation first with "(מומלץ)".
   The label moves first, so a run nobody answers is still in the right state. His answer in the
   window counts like an answer in the issue: tick the questions with his decision, move the
   issue to `status:explore`, and finish the plan in this same run (`reference/plan-revision.md`).
   It then ends on the ready path, with no question about approving it. An answer that arrives
   in GitHub instead comes back through the scan of step 1.

8. End the run with a summary in Hebrew: which issues moved to `status:ready-to-execute` with
   their branch, and which moved to `status:plan-questions` and what was asked. Blocked issues
   get a line of their own, "דולגו, חסומות", each with its open blockers. Issues the gate sent
   back get "חזרו לבקלוג: אין חלק באפיון", each with what comes next as its comment says
   ("המתזמר יכתוב לה אפיון" in the current sprint, otherwise "תכתוב אפיון ל-#N"). Confirm with
   `git status --short --branch` that the working copy is exactly as you found it. When the
   code does not start in this run (every issue took the question path, is blocked or costs
   money), record the plan's consumption in one call (`reference/usage.md`):
   `python "$HOME/.claude/skills/dev-setup/scripts/usage.py" record <N> [<N> ...]`. Otherwise
   `dev-code`'s record covers the plan too. A failure there stops nothing: say so in the summary.

   **This skill runs as a subagent** (`context: fork`: the plan runs on Opus, and the code must
   not). Two things follow:
   1. **The question window** is the calling session's: end the summary with the open
      questions, each with its options and your recommendation, and the calling session asks
      them if Dolev is in the chat.
   2. **The code is not started here.** End the summary with a block `המשך לקוד:`, one line per
      issue that moved to `status:ready-to-execute` (number, branch, in the order of
      `rank_issues.py`) or that waits (blocked, costs money) with the reason.

   **Then the code starts, in the calling session**, on its own model: it runs `dev-code` on each
   ready issue of the block, one after the other, each with its own PR and hand-off
   (`reference/git-flow.md`, "כמה issues בריצה אחת"). There is no approval question: Dolev
   approves the code in the review of the PR. Before each, one line in the chat: the plan is
   written and the code starts, with the issue's link. A run that fails the test of
   `reference/chat-decisions.md` does the same.
   - **Blocked meanwhile** (an open "Blocked by" link on an issue Dolev named and asked to plan
     anyway, or one added between the plan and the code): it stays `status:ready-to-execute`,
     one line in the chat with its blocker, and on to the next.
   - **Costs money** (`costs-money`): its code waits for Dolev's approval of the expense; one
     line in the chat, and on to the next.
   - **An orchestrator's child** goes on to `dev-code` with no chat line, after the check of
     `reference/plan-child-before-code.md`. The exceptions above write their line as a comment
     on the issue instead.

## Golden rules

- When a task is opened, updated or closed, and by whom: `reference/who-opens-issues.md`.
- A dependency the plan relies on is a "Blocked by" link, not only a sentence in the plan, and
  an issue with an open link is never planned, unless Dolev named it and explicitly asked.
- The spec part is the approved "what": the plan never widens it. A wider request is a spec
  update first (`dev-spec`).
- A plan is never a gate: an open question is the only stop.
- Never touch an issue whose status is not Claude's turn, unless Dolev named it or chose it in
  the question window.
- A decision comes only from Dolev himself (`reference/chat-decisions.md`).
- A comment is for questions only. A change Dolev asks for is an edit to the plan with a line in
  its log, and content for another issue is an edit to that issue.
- Split for size, link for dependency (`reference/dependencies.md`).
- Never resolve an open question by picking the option that is easiest to implement. Ask,
  even when it costs a round trip.
