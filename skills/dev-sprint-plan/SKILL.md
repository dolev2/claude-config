---
name: dev-sprint-plan
description: Plans a sprint before work starts in it, in the current repo — reads the sprint's goals, the logic of its "Blocked by" links and the links it lacks, contradictions, the Triage issues that belong in it, the structure of every issue, the gaps, issues to merge or split, and issues that belong in another sprint — then shows one report and asks Dolev which proposals to apply, applies only what he chose, then explains the sprint and every change it made and asks him before starting the orchestrator on it. Use in any of Dolev's repos whenever he says "תתכנן את הספרינט", "בוא נתכנן את הספרינט <שם>", "plan the sprint", or asks to review or fix the order of the sprint ("תבדוק את סדר הספרינט", "review the sprint order"). Works on the sprint he names, also when it is not the current one. Not for picking the next issue (dev-next) or for planning one issue (dev-plan). Works in any repo that has the pipeline labels.
---

# Plan a sprint

Before a sprint runs: its goals are clear, its issues are in the right shape and the right
order, and nothing in it belongs elsewhere. This skill **reports and proposes**; it
changes nothing until Dolev chooses in the question window, and it starts the orchestrator only
on his "כן" at the end (step 5). It writes no spec, no Plan and no
code, and it never merges.

## Step 0: Orient

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

Then read `reference/orient.md` (what to do with the output; `reference/` is
`$HOME/.claude/skills/dev-setup/reference/`). In a cloud session (`CLAUDE_CODE_REMOTE=true`),
run every `gh` command below through the table in `reference/cloud.md`.

Each step and check below names the file and section it needs, in `reference/`. Read it when
you reach it, not before. The repo's **`CLAUDE.md`** is read before check 1.

- **The sprint:** the milestone Dolev named (naming it is his scope, `reference/pipeline.md`,
  "ספרינטים"), else `current_sprint`. `Triage` is never the sprint planned here (check 4 reads
  it as a source). A name no open milestone has: say so, list the open milestones, and stop.
  Below, `<sprint>` is its title, always in quotes on a command line.

## Step 1: Read the sprint in one pass

The sprint scope and its goals: `reference/pipeline.md`, "ספרינטים".

```bash
S="$HOME/.claude/skills/dev-setup/scripts"
python "$S/gh_list.py" "repos/{owner}/{repo}/milestones?state=open" --field number --field title --field description
python "$S/audit_sprint.py" --milestone "<sprint>" --json
python "$S/rank_issues.py" --milestone "<sprint>"
python "$S/gh_list.py" "repos/{owner}/{repo}/issues?state=open&milestone=<number>" --no-pulls
python "$S/gh_list.py" "repos/{owner}/{repo}/issues?state=open&milestone=<Triage number>" --no-pulls
python "$S/goal_line.py" <every open issue of the sprint>
```

The full bodies come from the issues lists. Open comments, sub-issues and linked PRs only
where the body is not enough to judge (`reference/issue-body.md`, "לפני שנוגעים ב-issue"). An issue in `status:in-review`
or `status:needs-repair` is already in the works: it gets findings, never a proposal to merge,
split or move it.

## Step 2: The eight checks

Run them in this order. Each finding names the issues with their titles and says why in one
line. A finding is a proposal only where Claude can apply it after a yes (step 4); the rest is
a question or a line in the report.

1. **The goals.** The milestone's numbered list (`reference/pipeline.md`, "מטרות הספרינט"). Find: a goal
   no issue serves, a vague goal, two goals that overlap, and an issue whose goal line is not
   valid (`goal_line.py`). No numbered list: propose one from the issues (as
   `sprint_goal_fix.py` case 3), and run the other checks against it, saying so.
2. **The dependencies,** by the pipeline's own rule, never one of this skill's:
   `dependencies.md`, "תלויות": link only when the work itself cannot start until the other
   issue closes; a person's missing detail is an open question, not a link; shared files alone
   are never a link ("בדיקת הסדר").
   1. **Every existing link:** does the rule hold? A link where it does not: propose removing it.
   2. **Every issue, both ways** (as `dev-issue` step 4 asks at opening): what must
      close before it can start, and what cannot start before it closes. Go issue by issue
      through the whole sprint, not only through the script's findings. An issue that builds
      on what another delivers is a link: a test scenario on the review of its skill, a review
      on the spec it reads, a Plan on a decision issue. Propose each missing link, with that
      reason in one line.
   3. **The findings of `audit_sprint.py`**, judged as "בדיקת הסדר" says (`MENTION`,
      `OVERLAP`, `LINE-MISMATCH`, `REASON-REF`, `OUTSIDE`, `CYCLE`).
   4. **The order:** the `rank_issues.py` order as it is, and the order once every
      proposed link is in (the same rule by hand, `dependencies.md`, "סדר בתוך הספרינט": a
      blocked issue waits, the weight is how many issues wait on it), each issue with its
      blockers. Both go into the report.
3. **Contradictions.** Two issues that ask for opposite things, or an issue that contradicts
   a done part of the spec or a rule in `~/.claude/rules/` or an owner doc. Read the spec only
   in the parts the issues name (`reference/specs.md`, "קריאת האפיון"; `spec_part.py`), never
   the whole file. A contradiction is a question for Dolev, never a fix of either side.
4. **The Triage.** Every open issue in `Triage`, against the sprint's goals. One that serves a
   goal directly: propose moving it in, with the goal it serves.
5. **The structure.** Read the task form the repo's issues follow (`issue_forms`),
   `reference/pipeline.md`, "אוצר המילים" (the labels), and `reference/specs.md`,
   "issue בלי אפיון" and "באג". Every issue against the repo's template
   (`reference/issue-body.md`): the sections
   of its kind, a `status:*` label and its kind's labels (`dev-issue`, step 3), an `area:*`
   label, the `אפיון:` line where the issue needs one (`specs.md`, "issue בלי אפיון"), the goal
   line, and a `תלוי ב:` line that matches the links. Propose the fix for what Claude may
   write; never rewrite a section a person wrote.
6. **The gaps.** Work a goal needs that no issue holds: a step between two issues, a test, a
   doc or owner file the change must update, a spec part that must exist first. Propose a new
   issue for each, opened through `dev-issue` after the yes.
7. **Merge or split.** Two issues that together are still one PR that can be reviewed on its
   own (`dependencies.md`, the merging rule; an `OVERLAP` with `merge-candidate`): propose a
   merge. An issue bigger than one PR (several parts, several skills, a Plan that reads as two
   tasks): propose a split, by `dev-issue`'s rules.
8. **What leaves the sprint.** An issue that serves no goal, or that waits on work of a later
   sprint: propose another open sprint (one with a goal it serves) or `Triage`.

## Step 3: The report and the questions

One message, in Hebrew, by the global rules (`~/.claude/CLAUDE.md`): the sprint and its goals
first, then a short section per check, in the order above. A check with no finding is one line,
"תקין". Each issue is a link with its title.
The dependencies section always shows both orders of check 2.4, also when no link is proposed.

Then the proposals, when Dolev is in the chat (the test of `reference/chat-decisions.md`, "המבחן של 'דולב בצ'אט'"):
`AskUserQuestion`, one question per check that has proposals, multiple choice, the ones you
recommend first with "(מומלץ)", each option the change and its issues in one line. More than
four questions: another window after his answer, never a filtered list. A contradiction (check
3) is its own question, with the ways to settle it. The test fails: the proposals stay as text
in the report, with your recommendation, and nothing changes.

## Step 4: Apply only what he chose

His choice in the window is his decision (`reference/chat-decisions.md`), also for moving an issue out of
`Triage`. Every edit of an issue body follows `reference/issue-body.md`, "עריכת הגוף" (read the body
fresh first). Apply each by its owner:

1. **A link added or removed:** the link and the `תלוי ב:` line together (`dependencies.md`);
   the reason of an added one comes from the line you gave Dolev for it (step 2, check 2), in a
   few words and without an issue number.
2. **A move into or out of the sprint:** the milestone, then the goal line rewritten for the
   new sprint, or deleted for `Triage` (`pipeline.md`, "מטרות הספרינט", item 3).
3. **A merge:** `dev-issue`'s rules; the surviving issue's body takes the other's goal, and a
   Plan it had goes back to `status:explore`.
4. **A split or a new issue:** `dev-issue`, in the sprint, with its goal line.
5. **A goal added or reworded:** a new goal at the end of the milestone's description, never a
   renumbering (`pipeline.md`, "מטרות הספרינט", item 1; a `PATCH` with `--input`, `cloud.md`).
6. **A structure fix:** only the lines Claude writes (labels, the goal line, the `אפיון:` and
   `תלוי ב:` lines); a section a person wrote stays as it is.

Then run `rank_issues.py --milestone "<sprint>"` again, and report what was applied, a link to
every issue that changed, and the new order.

## Step 5: Explain the sprint, then ask before the orchestrator

Always, also when Dolev chose nothing or there were no proposals ("מה דולב רואה", items 4 and 5, in the spec). One message, in Hebrew, by the global rules:
1. **The sprint in plain words:** what it is about, its goals, how many issues, which runs
   first and what comes after it (the `rank_issues.py` order of step 4), and what waits for
   Dolev before it starts (an answer, a review, a merge).
2. **What this run did on GitHub:** every change of step 4, one line each with its link: an
   issue opened, a link added or removed, an issue moved, a goal added, a label or line fixed, a
   merge or a split. Nothing changed: one line that says so.

Then one question, when Dolev is in the chat (`reference/chat-decisions.md`, "המבחן של 'דולב בצ'אט'"): "להריץ את המתזמר על
הספרינט?". Recommend running it, unless an open question of his blocks the first issue; then
recommend "לא עכשיו".
1. **"כן":** invoke `dev-orchestrate` in this session. It decides by itself where it can run
   (a project thread, the cloud, the desktop: its "Where it runs").
2. **"לא עכשיו":** nothing starts and nothing changes.
3. **The sprint is not `current_sprint`:** no question, since the orchestrator runs only the
   current sprint; one line says so.
4. **The test fails:** the summary and the question are text, and nothing starts.

## Golden rules

- When a task is opened, updated or closed, and by whom: `reference/who-opens-issues.md`.
- Nothing changes before Dolev's choice in the question window: no link, milestone, body or goal.
- Never touch an issue in review or repair beyond a line in the report.
- Never pick or start an issue: the next issue is `dev-next`'s, its Plan `dev-plan`'s.
- Never start the orchestrator without Dolev's "כן" to the question of step 5.
- A contradiction is a question, never a quiet fix of one side.
- Each change follows its owner file; this skill holds no rule of its own about links, goals or issue bodies.
