---
name: dev-next
description: Picks the next issue to work on in the current repo — the first open issue of the current sprint (milestone) in its order (bugs, tasks Dolev labelled priority:high, process tasks, the sub-issues of an umbrella that has started, then the rest; in each group the one fewest sprint issues wait on through "Blocked by" links), never one Dolev paused — and routes it to dev-plan or dev-code by its status, or says plainly when it is waiting for Dolev. Use in any of Dolev's repos whenever he says "let's work on the next task", "בוא נעבוד על המשימה הבאה", "מה הבא", "what's next", or asks what is blocking the sprint. Also use it when he asks to review or fix the order of the sprint ("תבדוק את סדר הספרינט", "review the sprint order"): a full review of the sprint's "Blocked by" links that proposes links to add or remove and issues to merge. Works in any repo that has the pipeline labels; if the repo has its own repo-specific next-issue skill, use that instead.
model: sonnet
effort: low
---

# The next issue

An entry point, not a phase: this skill decides **which** issue, then hands it to the phase
that owns its status. It writes no plan and no code itself.

## Step 0: Orient

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

- `repo_skills` lists a repo-specific next-issue skill? Use it instead.
- `ready` is `False`? Offer `dev-setup` and stop.
- `drift` (or `lint`) not empty? Fix it as `reference/drift.md` says, then go on (S-1.87).
- In a cloud session (`CLAUDE_CODE_REMOTE=true`), run every `gh` command below through the table in `reference/cloud.md`.
- When routing in step 3, prefer the repo's own plan/code skills over `dev-plan` /
  `dev-code` if `repo_skills` has them.

## Read first

In **`$HOME/.claude/skills/dev-setup/reference/`**: `pipeline.md` (the labels, the sprint) and `dependencies.md`: the
ranking rule and why this skill ranks without status tiers, while the phases put the status
tier first. In both, a `bug` comes before any new task, then `priority:high` issues (a bug with it stays a bug, S-1.62), then `process` issues, then the sub-issues
of an umbrella that has started, then the rest, and in each group the lowest weight comes first
(a repair, `needs-repair`, stays first in the phases; there `priority:high` also goes above the tier, like a bug). Why: a topic is finished before the next (S-1.3).
Its sub-section "בדיקת הסדר" holds what the audit below finds, and the rule for merging.
The review of the sprint order edits issue bodies, so it also reads `issue-body.md` there.
Asking Dolev for his step in the question window (step 4) follows `chat-decisions.md`.

## Steps

1. First close the parents that are done (S-1.108): a parent of the current sprint whose
   sub-issues are all closed, in any way, closes by itself, and each line it prints is said to
   Dolev before the choice. Exit 1: one line that the check did not run, and go on.
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/close_parents.py"
   ```
   Then the workflows' jobs on the sprint, so no label waits on GitHub Actions (S-1.113):
   `done` for an issue closed by hand, and the sprint-goal guard on every open issue. Its
   lines are said the same way, and so is its exit 1.
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/sprint_upkeep.py"
   ```
   Then rank the whole sprint:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/rank_issues.py"
   ```
   `bug` issues come first, then `priority:high` issues, then `process` issues, then the sub-issues of an umbrella that has
   started, then the rest; in each group, the fewest waiting first. Each row is `#N`, how many
   sprint issues wait on it, its status, its kind (`process`, `bug` or `-`), its title,
   `FROM STARTED UMBRELLA #U` for a sub-issue of a started umbrella, `HIGH PRIORITY` for an issue
   labelled `priority:high`, and
   `BLOCKED by #…` if it has an open blocker (`#M (paused)` for a blocker Dolev paused). The first line names the sprint. Issues
   labelled `costs-money` are not ranked, and a line lists them
   (`On hold, costs-money: …`). Issues labelled `paused` are not ranked either, and the line
   `Paused by Dolev: …` lists them. Never pick one of either (the labels: `reference/pipeline.md`); an issue
   Dolev names labelled `costs-money` works as usual, and its label stays. One labelled `paused`: before anything else, ask the question of
   `reference/chat-decisions.md` ("משימה מושהית שדולב ביקש במספר"; the reason:
   `pause_reason.py <N>`), then route it in step 3 with his choice. "לא להתחיל", or no window:
   stop (rules 4 and 6 there). A line `No milestone, move to Triage …` lists open
   issues that have no milestone at all: no scan reaches them, so step 6 moves them.
   No current sprint while issues wait in `Triage`: say so with their count, and that
   placing them in a sprint is Dolev's; `Triage` is never the sprint (`reference/pipeline.md`).

   Then check the links behind that ranking:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/audit_sprint.py"
   ```
   Then the checks of "Before routing" below, before the pick.

   Mention each finding to Dolev in one line, before routing. A finding about the issue you
   pick (a `MENTION` of something it may need, an `OUTSIDE` blocker) comes first: it can mean
   the issue is not really next. Fix nothing here; findings are signals, and the fixes are the
   full review below, on his request. `(no findings)`: say nothing.

2. Pick the first row, top down, that (after "Before routing"):
   - has no `BLOCKED by`. A blocked issue is never the next one. What blocks it can stand
     below it, since it carries more weight; the pick is still the first row that is not
     blocked. The head of a chain is in the ranking, unless it is paused, costs money, or
     sits in another repo: then the chain waits, and step 2 says on what. This holds for planning
     too: a blocked issue is not routed to `dev-plan` (`reference/dependencies.md`, #253). A blocker of another
     repo (`owner/name#N`) is not in the ranking at all: the issue waits on that repo;
   - is not `status:backlog` with `0 waiting`. That is a sprint umbrella or an idea nobody
     waits on, not work to pick up;
   - is not a `decision` issue (no status) with `0 waiting`, unless nothing
     else is left. A decision that others wait on is a real bottleneck and stays a candidate.

   Next to the pick, say why it was picked, from its row: "באג", "עדיפות גבוהה" (`HIGH PRIORITY`, not a bug), "process", "ממטרייה #U שהתחילה"
   (`FROM STARTED UMBRELLA #U`), or "הכי פחות חוסמת" (none of these).

   When the bottleneck is an issue on hold (a row is `BLOCKED by` one), say so: the hold is
   what stops that work, and lifting it is Dolev's call. A blocker marked `(paused)`: say
   "מחכה למשימה מושהית #M".

   **An issue still waiting for Dolev in "Before routing" is not picked**, and the report says why; one whose line was just written is picked as usual.

   No row left means nothing in the sprint can move. Say so, show the ranking, and stop.
   Never reach outside the milestone (`reference/pipeline.md`).

3. Route it by status. The status alone says whose turn it is (`reference/pipeline.md`):

   | status | whose turn | what to do |
   |---|---|---|
   | `explore` | Claude | run **dev-plan** on this issue only (a plan with no open question then starts the code, S-1.64) |
   | `ready-to-execute`, `needs-repair` | Claude | run **dev-code** on this issue |
   | none (`decision`) | Dolev | his decision, closed with a comment |
   | `plan-questions` | Dolev | his answers, in the issue's "שאלות פתוחות"; then it goes back to `status:explore` |
   | `in-review` | Dolev | his review of the PR, then a fix (`needs-repair`) or his request in the chat to merge it (dev-ship) |
   | `backlog` | Dolev | his "תכתוב אפיון ל-#N", which runs **dev-spec** (`reference/specs.md`) |

   Before routing, tell Dolev in Hebrew, in one or two lines, which issue you picked and why: whether it
   is a bug (say "באג: נבחר לפני משימה חדשה"), labelled `priority:high` (say "עדיפות גבוהה: דולב סימן אותה לראש הסדר"), or a `process` issue, how many issues wait on it, and the next one or two below it.
   Next to the issue, its part in the spec: the id and the part's name, from the `אפיון:` line
   of its body (`gh issue view <N> --json body`) and the heading in that file on
   `origin/<default>`; no line: "בלי אפיון". The ranking does not change for it. Then invoke the phase skill with the
   issue number, and, for a paused issue asked about in step 1, his choice there: the phase
   skill does not ask again. Both phase skills take the issue Dolev named over their own ranking, and
   still apply every gate of their own (the WIP gate, the blocked check, the sprint).

4. **When the top issue waits for Dolev, do not route around it silently.** Say what it
   waits for (the table above), with a link to the issue, then name the first row in Claude's
   turn below it that step 2 would pick, and ask whether to work on that one meanwhile. Doing
   his part (answering, merging, relabelling) is never yours. When he is in the chat (the one
   test of `reference/chat-decisions.md`, S-1.70), you may ask him for it in the question
   window and carry out what he chooses there; never decide it for him. An answer he gives there sends
   the issue back to `status:explore`: route it to `dev-plan`, which finishes the plan and starts
   the code.

5. If the ranking shows an issue in `status:needs-repair` that you did not
   pick, mention it: a repair is work Dolev already reviewed, and `dev-code` on its own would
   take it first.

6. If the ranking ends with `No milestone, move to Triage …`, run
   `python "$HOME/.claude/skills/dev-setup/scripts/triage.py"`: it moves each of them into
   `Triage`, with a comment (S-1.86). Report each in the same message: a link with its
   title, and that it now waits in `Triage`. They fell out of every sprint, often on the way
   into the pipeline (claude-config #55). Which real sprint they belong to is Dolev's call:
   never move one out of `Triage`, and never pick one of them as the next issue.

## Before routing

Checks that run before an issue goes to planning or code (S-6.4,
`docs/decisions/660-checks-before-dispatch.md`). Each item is one check, and its rule lives in
its owner file.

1. **The sprint-goal line** (`pipeline.md`, "מטרות הספרינט", item 7). Run
   `python "$HOME/.claude/skills/dev-setup/scripts/sprint_goal_fix.py"`: an old name or wording
   is already rewritten, with no question.
   1. `choose`: pick one goal by `pipeline.md`, "מטרות הספרינט", item 4, and write it with
      `sprint_goal_fix.py <N> --goal <K>`.
   2. No goal fits: ask in the question window, with the options of `pipeline.md`, item 5.1 by
      the issue's kind (`current_sprint_only`). What he chose: a new goal is written first at
      the end of the milestone's description (`PATCH` with `--input`, `cloud.md`), another
      sprint replaces the milestone; then `--goal`.
   3. `sprint_goals`: write a numbered list of goals from the sprint's issues, and propose it
      in the window. After the yes, `PATCH` the description (the cloud adds its signature: say
      so in the report), and run the script again on those issues (now case 2).
   4. No window (the one test of `chat-decisions.md`): cases 1 and 2 are fixed; the rest stays
      marked, and the report writes each as a question in text, with the options.
   5. Never take the label off: the edit runs the guard (S-6.2), which does.
   6. `changed`, `no_context` or `not_open` in the script's answer: nothing was written. Say so in
      the report and leave the issue marked.

## Review of the sprint order

On Dolev's request only, instead of the steps above. It picks no issue.

1. Read the sprint in one pass:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/audit_sprint.py" --json
   ```
   Each issue's goal, the files its Plan lists, its open blockers, whether it has a PR, its
   parent (`#N`, `owner/name#N` for one in another repo, or `null`), and the findings. Open
   the full body of an issue only where the goal is not enough to judge.
2. Judge every pair that could depend on each other, not only the findings: does one need
   something the other delivers before it can start? Judge each finding too:
   - `MENTION`: a dependency, or only a reference?
   - `OVERLAP`: a collision risk, never a link by itself. When it says `merge-candidate`,
     check whether both together are still one PR that can be reviewed on its own; if so,
     propose merging them.
   - `LINE-MISMATCH`, `OUTSIDE`, `CYCLE`: which link is wrong.
3. Show the proposals as one table: the change (add a link, remove a link, merge), the
   issues with their titles, and why, in one line each. Ask with the questions tool which to
   apply (multiple choice, the ones you recommend first).
4. Apply only what he chose: a link and the `תלוי ב:` line together (`reference/dependencies.md`); a merge through `dev-issue`'s rules, the surviving issue's body taking the
   other's goal and its Plan sent back to `status:explore`. Then run `rank_issues.py` again
   and show what moved.

## Golden rules

- One issue per run of this skill, handed to one phase (`reference/git-flow.md`).
- Never pick a blocked issue (not for planning either), an issue outside the current sprint, one in `Triage`, or one without a milestone. An issue
  Dolev names is the exception, as always (`reference/pipeline.md`).
- Never take Dolev's step for him because it is the bottleneck. Report it, or ask him in the
  question window and do only what he chose there.
- The ranking lives in `rank_issues.py`. Do not re-derive it by hand.
- A link, a removed link or a merge from the review is applied only after Dolev chose it.
