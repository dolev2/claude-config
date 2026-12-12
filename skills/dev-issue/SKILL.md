---
name: dev-issue
description: Opens new GitHub issues in the current repo in Dolev's pipeline format — tasks, bugs, backlog ideas, and the sub-issues of a task being split up — with the right body sections, labels, milestone, sub-issue links and native "Blocked by" dependency links. Use in any of Dolev's repos whenever he asks to open, add, file or split a task or bug ("תפתח משימה", "תפרק את זה ל-issues", "תוסיף לבקלוג"), to break an issue into sub-issues, to put an idea in the backlog, or to break a merged spec into one issue per part ("תפרק את האפיון"), and to update the issues of parts a merged spec change changed or deleted. Works in any repo that has the pipeline labels; if the repo has its own repo-specific issue skill, use that instead. Pairs with dev-plan, which picks up what this skill creates.
---

# Open issues

The entry point of Dolev's GitHub × Claude Code pipeline: everything `dev-plan` later plans
starts as an issue opened here or from the GitHub issue form. An issue opened here must be
indistinguishable from one opened through the form, plus the links the form cannot make.

## Step 0: Orient

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

- `repo_skills` lists a repo-specific skill for opening issues? Use it
  instead and stop here.
- `ready` is `False`? The pipeline is not installed in this repo. Offer `dev-setup` and stop.
- `drift` (or `lint`) not empty? Fix it as `reference/drift.md` says, then go on (S-1.87).
- In a cloud session (`CLAUDE_CODE_REMOTE=true`), run every `gh` command below through the table in `reference/cloud.md`.
- Note `area_labels`, `current_sprint`, and `issue_forms`.

## Read first

- **In `$HOME/.claude/skills/dev-setup/reference/`**: `pipeline.md` (the label vocabulary, milestones),
  `issue-body.md` (editing a body), `dependencies.md` ("Blocked by" links) and `specs.md`
  (the spec line, the breakdown of a merged spec into issues, and the update after a spec
  change).
- **The repo's `CLAUDE.md`**: its sources of truth, and its rules about business data. Do
  not invent prices, values or business rules. What is missing goes into "שאלות פתוחות" as an
  unticked box, not into the text.
- **The task and bug forms**: the exact sections of the body. `issue_forms` says where they
  live: `repo` is the repo's own `.github/ISSUE_TEMPLATE/`; `<owner>/.github` is the account's
  default forms, which GitHub serves to every repo without forms of its own:
  ```bash
  gh api repos/<owner>/.github/contents/.github/ISSUE_TEMPLATE/task.yml -H "Accept: application/vnd.github.raw"
  ```
  (`bug.yml` next to it.) `unknown (no access from this session)` is not a place: the API
  cannot reach `<owner>/.github` from here (a cloud session). Read the forms from a read-only
  clone instead, which the session's git proxy serves for a public repo without attaching it:
  `git clone --depth 1 https://github.com/<owner>/.github <scratchpad>/owner-github`.

## Step 1: Open directly, or agree on the list first

The list of a breakdown or a split is the "how" of what Dolev already approved, not a gate
(S-1.66; why: `~/.claude/docs/decisions/749-one-issue-lifecycle.md`). Deleting an issue
is not something this pipeline does, so the rule is which lists open with no question:
1. **Open with no question:** a breakdown of a spec (after its merge, `dev-ship` step 8 or
   the orchestrator; or "תפרק את האפיון"), a split Dolev asked for ("תפרק את #N"), a split a child proposed in the
   orchestrator (S-2.8), and a list Dolev dictated. The report of step 5 comes after the
   opening. An issue he does not want, he closes; a change to the split itself is a change to
   the spec (S-1.34).
2. **Agree first:** issues Claude proposes on its own, with no request and no merged spec
   behind them (the size split `dev-plan` proposes in its step 5 among them). Show Dolev, in
   chat, the issues you intend to open: title, one line of scope, kind (a task shows its part,
   "משימה (S-x.y)"; a bug; a backlog idea; a task with no open part shows "הצעה בבקלוג: אין
   חלק", step 2), milestone, parent, and blockers. Create them only after he agrees.

How to split a task, when that is the request:
- **One issue = one PR that can be reviewed on its own.** Split by user-visible capability (a
  screen, a page section, an endpoint group, a command, a module), not by layer ("the HTML",
  "the CSS").
- **Shared infrastructure goes into the issue that needs it first**, not into an issue of its
  own built ahead of any user. If an existing issue already owns that ground, extend its body
  instead of opening a new one.
- **Ideas outside the current scope** go to the backlog: the `Triage` milestone (`reference/pipeline.md`, "ספרינטים").

## Step 2: Write the body

Exactly the sections of the task form (`task.yml`, from where `issue_forms` says), in its order and with
its wording (Hebrew or English), because `dev-plan` and `open-questions-gate.yml` read them by
heading. Use the heading level the repo's existing issues use: issue-form bodies come out as
`###`, some repos write `##`. Take the dependency line's wording from CLAUDE.md if it gives one
(`Depends on:`). With the standard Hebrew template:

```markdown
### בשורה אחת

<one sentence, in the user's words: what can be done once this is finished>

### מה רוצים

<what should happen and why; for a sub-issue, which part of the parent it covers>
*בדיקה:* <how Dolev will know it works>

### הקשר / קישורים

<parent and source, with a link to the repo's source of truth from CLAUDE.md>
תלוי ב: #A, #B.
אפיון: docs/specs/<repo>.md S-<n>.<m>
מטרה בספרינט: <milestone> · <n>. <goal>

---
### Plan

_טרם נכתבה תוכנית._

### שאלות פתוחות

_אין שאלות פתוחות._
```

**The "בשורה אחת" section** (S-1.84) is one plain sentence a reader outside the code
understands: what can be done once the task is finished (a bug: what it breaks). No file or
function names. dolev-hub shows it in the sprint's progress, and `issue_body.one_line` reads
it. In a breakdown it comes from the part's first sentence. It is a section a person may edit,
so later rewrites keep it as it is (`reference/issue-body.md`).

**The `אפיון:` line** names the part the task implements (the format:
`$HOME/.claude/docs/specs/README.md`). **A task opens only with this line, to an open part**
(`reference/specs.md`, "מתי נכתב אפיון"): read the spec in `docs/specs/` on `origin/<default>`
and find the part. This holds for every task, a manual task included; a bug, a backlog idea, a
follow-up task (a backlog proposal, below), an umbrella and a decision are not tasks here.
1. **An open part fits:** the line names it, and the task opens as in step 3.
2. **No open part fits, or the task changes a part that is already Done:** it opens as a
   backlog idea instead (`status:backlog`, the `Triage` milestone, no `אפיון:` line), and the report of
   step 5 offers "תכתוב אפיון ל-#N". A change to a Done part is first a change to the spec.

**The `מטרה בספרינט:` line** (S-1.85): every issue that opens with a milestone, a bug, a
breakdown and a split included, says which goal of that sprint it serves. Read the
milestone's description (`repos/{owner}/{repo}/milestones/<number>`) and pick the one goal
the issue's "מה רוצים" advances most directly: `מטרה בספרינט: <milestone> · <n>. <goal>`,
the goal's words as the description has them. That line, or no line at all: never a line
without a goal number, such as "לא מתאימה למטרות הספרינט" (S-1.89). A bug copies the line of
the task in its "משימה קשורה" field, with the bug's sprint name, into its "הקשר / קישורים"
section (no such line to copy: pick a goal as for any issue). When no goal fits, Dolev decides in the question window, with the options for the issue's kind (a bug and a `process` task are never offered another sprint) (in a list that agrees
first, step 1 item 2, inside that same question); with no window (Dolev not in the chat, or a list that opens
with no question, S-1.66), or a milestone with no
numbered list, the issue opens with no line, and the report of step 5 says so. All the
cases: `reference/pipeline.md`, "מטרות הספרינט", item 5. A new goal written into the
milestone's description from a cloud session gets the service's signature: the report says
so, as in step 3. In `Triage`: no line. Moving
an issue to another sprint rewrites the line for it; taking it out of a sprint deletes the
line. The rule: `reference/pipeline.md`, "מטרות הספרינט".

The list of step 1, or the report of step 5, shows which of the two each item is: "משימה (S-x.y)", or "הצעה בבקלוג: אין חלק".
`dev-plan` sends a task without an open part back to the backlog, so a task opened without
the line only waits there.
A backlog idea gets no line: it is a proposal, and gets its spec when Dolev asks for one (`dev-spec`).

For a bug, follow `bug.yml` instead (with the standard template: בשורה אחת / משימה קשורה /
מה קורה / מה היה אמור לקרות / "הקשר / קישורים" / Plan / שאלות פתוחות).

The area is a label only (`area:*`, below), not a section of the body. Older issues may still
carry an `אזור` section; leave it as it is.

**To change an issue's state, change its labels only.** The labels are the source of truth,
and there is no board (`reference/setup.md`).

Write the body to a file with LF line endings and pass `--body-file`, never an inline string
with `\n` (`reference/issue-body.md`).

A business detail a person still owes (a price, a client's answer) is an unticked open
question in the body, not a "Blocked by" link to some other issue.

## Step 3: Create, with labels and milestone

| kind | labels | milestone |
|---|---|---|
| task, with the `אפיון:` line to an open part (step 2) | `task`, `area:*`, `status:explore` | the sprint it belongs to |
| bug | `bug`, `area:*`, `status:ready-to-execute` | always `current_sprint` |
| process (work management, rules, aligning with claude-config) | `process` added to the task's labels | always `current_sprint` |
| manual task (only Dolev can do it: Claude has no access) | `task`, `area:*`, `status:plan-questions`, with what he must check or answer as unticked boxes in the open-questions section (`reference/pipeline.md`, the `status:plan-questions` row) | the sprint it belongs to |
| backlog idea, and a task with no open part to point at (step 2) | `task`, `area:*`, `status:backlog` | `Triage`: `triage.py --ensure-milestone` first, which opens it when the repo has none |
| follow-up task of a hand-off (`reference/follow-ups.md`), product or process: the body's "בשורה אחת" is its field "מה רוצים, במשפט אחד", "מה רוצים" holds its fields (a process task: its five fields, `reference/process-tasks.md`), "הקשר / קישורים" the issue it came from | `task`, `area:*`, `status:backlog`, plus `process` for a process task; a product task in the repo being worked on, a process task in dolev2/claude-config, unless its rule lives only in a file of the repo being worked on (`reference/process-tasks.md`, "באיזה ריפו") | the sprint Dolev chose in the question window ("לבקלוג, בספרינט <שם>" or "לבקלוג, בספרינט הנוכחי", `reference/follow-ups.md`; that choice is the agreement of step 1); otherwise `Triage` |
| umbrella (parent split into sub-issues) | keeps `task`, `area:*`; becomes `status:backlog` | unchanged |
| decision (only if the repo has a `decision` label) | `decision`, no `status:*` (Dolev's turn by its kind) | the sprint that waits on it |

Add `process` to any task that is about how the work is managed rather than the project itself: the pipeline, compliance with the rules in `~/.claude/rules/`, or aligning the repo with claude-config (a lint drift, a missing file guide). The definition is in the vocabulary table of `reference/pipeline.md`. Not in claude-config itself, where every issue is one.

Use only `area:*` labels that exist in the repo (`area_labels`). A decision issue's body has
only the goal and context sections: it is closed by Dolev's decision in a comment, not by a PR.
If the repo's CLAUDE.md says new issues or decisions are also recorded elsewhere (a tracker
doc), do that too.

```bash
gh issue create --title "<title>" --body-file <file> \
  --label task --label area:frontend --label status:explore \
  --milestone "<milestone>"
```

The milestone is Dolev's call: use, in this order, the one he named, the one the parent
carries, or the proposal's, when the breakdown has a proposal with a milestone (from the
orchestrator, or after any spec merge). A bug or a `process` issue goes
into `current_sprint`, without asking (the sprint rule: `reference/pipeline.md`).
**No source, in a list that opens with no question** (step 1, item 1; S-1.66, "מה נפתח" 5):
an issue never opens without a milestone.
1. Read the open milestones: `python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "repos/{owner}/{repo}/milestones?state=open" --field number --field title`.
   Pick the one whose title is the topic of the parts (the spec chapter, or the proposal's
   name).
2. None fits: open one named for the topic, in Hebrew, like every milestone title
   (`reference/pipeline.md`, "ספרינטים", S-6.5):
   `gh api -X POST repos/{owner}/{repo}/milestones -f title="<topic>" -f description="<goals>"`,
   the description a numbered list of the sprint's goals, from the parts or the proposal,
   and nothing after the list, no signature either (`reference/pipeline.md`, "מטרות
   הספרינט"). The new issues' `מטרה בספרינט:` lines point at them.
3. The report of step 5 says which milestone each issue went into, and that a milestone was
   opened. In a cloud session it adds that the service signed the new description, and
   that Dolev removes the signature from the desktop (`reference/cloud.md`, item 4). Then `pipeline_info.py` again: when its `current_sprint` is now the chosen milestone
   (it is numbered below the old one, or no lower milestone still has an open issue), the
   report says it became the current sprint.
In a list that agrees first (step 1, item 2), a missing milestone is part of the question. If the repo numbers its tasks in titles, sub-issues continue the
parent's numbering (`13א.`, `13ב.`), so lists read in order.

## Step 4: Link

1. **Sub-issue**: attach each one to its parent (the API takes the child's `id`, not its
   number):
   ```bash
   CID=$(gh api repos/{owner}/{repo}/issues/<child> --jq .id)
   gh api -X POST repos/{owner}/{repo}/issues/<parent>/sub_issues -F sub_issue_id=$CID
   ```
2. **Blocked by**: one link per `#B` on the `תלוי ב:` line, with the commands in
   `reference/dependencies.md`. The line and the links must list the same issues.
   Link a sub-issue to its own blockers, not only through the parent: Execute checks the
   issue it is about to start.
3. **The parent's body**: when splitting, rewrite the parent's "מה רוצים" as an umbrella: a
   checklist of the sub-issues (`- [ ] #29 ...`) and what stayed out of scope. Then relabel
   it as an umbrella (labels only). Each sub-issue carries the parent's `אפיון:` line in its
   own "הקשר / קישורים".
4. **Who waits for it** (S-1.84): read the open issues of the same milestone (their goal and
   Plan) and find any that cannot finish before the new one. Such a dependency is never a
   guessed link: it is a question in the question window, one per issue found, when Dolev is
   in the chat (the one test of `reference/chat-decisions.md`, S-1.70), as a missing
   dependency of a breakdown is (S-1.66). "כן" makes the link (`reference/dependencies.md`)
   and adds the `#N` to that issue's `תלוי ב:` line; in a breakdown it first updates the spec
   (`dev-spec`), and the link waits for that merge. The test fails, or the call is refused:
   no link, and the dependency is a line in the report.

## Step 5: Verify and report

```bash
S="$HOME/.claude/skills/dev-setup/scripts"
python "$S/gh_list.py" "repos/{owner}/{repo}/issues/<parent>/sub_issues" --field number --field title
python "$S/gh_list.py" "repos/{owner}/{repo}/issues/<N>/dependencies/blocked_by" --field number
gh issue view <N> --json labels,milestone --jq '[.labels[].name], .milestone.title'
```

Report each new issue to Dolev, in Hebrew, one line each: a link with its title, its part
(`S-x.y`), its milestone, its blockers, and who waits for it (step 4, item 4; none: "אף אחד
לא מחכה לו"); then a line for each milestone this run opened
(step 3).
An issue that opened in a sprint with no `מטרה בספרינט:` line: its report line says it has
no goal line, with the reason: "אין מטרה שמתאימה", or "לספרינט אין מטרות ממוספרות" (step 2; S-1.89). The goal
guard marks it until the line is written.
A task that opened as a backlog idea for lack of an open part gets the offer "תכתוב אפיון ל-#N"
(step 2). A task opened for an open part that has no status line yet: a line that the next
spec PR writes it (`reference/specs.md`, "ה-PR של האפיון", item 6.4); no PR of its own.

## Mode: breaking down a spec (פירוק אפיון)

After a spec merges, for a proposal with several parts (`dev-ship` step 8, or the
orchestrator's backup), or when Dolev asks to break a spec into issues. It opens with no
question (step 1, item 1). The rules: `reference/specs.md`, "אחרי המיזוג". A proposal with
one part opens nothing: it goes on to planning itself (`dev-ship` step 8, item 1.1).

1. **Read the file** from `origin/<default>` (`git fetch` first), and list the parts:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py" --table --ref origin/<default>
   ```
   With a proposal: the parts whose status line names it, that no child of it points at yet.
   On Dolev's request with no proposal: the rows in state "אין issue".
2. **The milestone, once for all the children, before the first one opens:** the
   parent's, which Dolev already chose (`gh issue view <parent> --json milestone`). The
   parent is the proposal; a spec written for a task has no proposal, and the task is the
   parent in the same way, here and below. No parent, or a parent with none: the one he
   named, or one that fits the topic, or a new one named for it (step 3, "No source").
3. **Open the children with no list to approve first, one part at a time, in the spec's
   order.** For each part, these three actions, in this order, before the next part:
   1. **Write the body** as step 2: the title is the part's name, "בשורה אחת" from the
      part's first sentence, and "מה רוצים" says in a line or two which part it implements
      and how Dolev will know it works, without copying the part. "הקשר / קישורים" links
      the parent and holds the `אפיון:` line (`אפיון: <file> <S-x.y>`, this part only)
      and the `תלוי ב:` line.
   2. **Create it** with the labels of a task and the milestone of item 2, both in the
      create command itself (step 3).
   3. **Attach it to the parent as a sub-issue** right away (step 4, item 1).
4. **Blocked by links, once every child exists:** a blocker comes **only** from a
   dependency written in the spec ("תלוי ב-S-1.2": blocked by the issue of S-1.2, new or
   existing), with the commands of step 4, item 2. **A dependency that seems missing** is
   never a guessed link: the issues open without it, and after the report it is a question
   in the question window, when Dolev is in the chat (the one test of
   `reference/chat-decisions.md`, S-1.70). "כן" updates the spec first (`dev-spec`), and the
   link is made only after that merge. The test fails, or the call is refused: the question
   is text in the report (`reference/chat-decisions.md`, rule 7), and the issues are already
   open.
5. **The parent becomes an umbrella** (S-1.102), once every child is its sub-issue: its
   "מה רוצים" becomes the umbrella checklist (step 4, item 3; each child keeps the
   `אפיון:` line of its own part, item 3.1, not the parent's), it stays `status:backlog`,
   and its "הקשר / קישורים" gets an `אפיון:` line with all its parts, so the status lines
   that name it point back. It does not close, and its blockers stay where they are: an
   issue that waits for it waits for its last child. The parts' status lines keep its
   number (no PR writes them).
6. **Verify, then report** as in step 5: each child shows in the parent's `sub_issues`,
   with the milestone of item 2 and its `אפיון:` line; fix what is missing before the
   report. The report: a line per new issue (link, title, part, milestone, blockers, who
   waits for it), a line that the proposal is now their parent, a line per milestone
   opened, and the questions left, in the window.

## Mode: update after a spec change (עדכון אחרי שינוי באפיון)

Only after Dolev approved the list in `dev-ship` step 8, and only on that list. The rules:
`reference/specs.md`, "אחרי שינוי באפיון". Comments from the orchestrator open with the
`<!-- orchestrator -->` marker, like every `dev-ship` comment there (`reference/orchestrate.md`).

1. **`close`** (the part was deleted): a comment that says the part was deleted from the spec,
   in which PR, and, when the issue has an open PR, that the PR stays open for Dolev. Then:
   ```bash
   gh issue comment <N> --body-file <file>
   gh api -X PATCH repos/{owner}/{repo}/issues/<N> -f state=closed -f state_reason=not_planned
   ```
2. **`explore`** (the part changed, the issue is before the code): a comment that says what
   changed in the part, in a sentence or two, with the link to the spec PR. Then
   `--add-label "status:explore"` and `--remove-label` its current status label. An issue
   already in `status:explore` gets the comment only. `dev-plan` revises its plan from there.
3. **`ask`** (in the code, in review, or no status label): what Dolev chose in step 8 for that
   issue: the comment only, or the comment and the move to `status:explore`. Never without his
   choice.
4. **Report** a line per issue: what was done to it, with its link.

## Golden rules

- Create only issues Dolev asked for, or that a merged spec or a child in the orchestrator
  justifies (step 1, item 1); what Claude proposes on its own waits for his agreement. Never
  delete one. Close one only in the
  "עדכון אחרי שינוי באפיון" mode, on the list he approved.
- Never invent business data in an issue; missing data is an unticked open question.
- Every `תלוי ב:` entry has a matching "Blocked by" link, and the other way round.
- In a breakdown, a link comes only from a dependency written in the spec; never guess one.
- A task opens only with an `אפיון:` line to an open part; without one, it is a backlog idea.
- Never assign a milestone on your own judgement, except `current_sprint` for a bug or a
  `process` issue, the proposal's milestone in a breakdown, a
  milestone with no source in a list that opens with no question (step 3), and `Triage`
  for what has no real sprint (S-1.86). Never move an issue out of `Triage`: that is Dolev's.
