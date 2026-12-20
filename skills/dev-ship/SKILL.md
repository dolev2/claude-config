---
name: dev-ship
description: Ships a finished branch in the current repo end to end — commits outstanding work, rebases onto the default branch, runs the test suite, opens a PR, waits for CI, squash-merges it, moves the linked issue to status:done, and cleans up the branch. This is the pipeline's only merge path: an issue in status:in-review merges when Dolev asks for it in the chat ("תמזג את #12"), or approves the merge's permission prompt when dev-code or dev-spec runs this right after a hand-off. Use in any of Dolev's repos whenever he asks to ship, merge and clean up, finish or close out a branch, or to merge a specific issue ("תשחרר", "תמזג ותנקה", "תמזג את #N", "ship it"). Works with or without the pipeline labels (without them it skips the issue step). Prefer this over the generic pr-ship skill; if the repo has its own repo-specific ship skill, use that instead.
model: sonnet
effort: low
---

# Ship a branch

Rebase → tests → PR → CI → open questions → squash-merge → issue to `status:done` → cleanup. Do not skip or reorder the steps, and stop the moment one fails.

## Reviewer mode

The session's first line is `<!-- pre-merge-reviewer: <owner>/<repo>#<PR> -->` (`dev-merge-review` called this skill): read `reference/reviewer-merge.md` before step 0 and follow it. Steps 1–4c do not run.

## Step 0: Orient

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

Then read `reference/orient.md` (`reference/` is `$HOME/.claude/skills/dev-setup/reference/`). In a cloud session, run every `gh` command below through the table in `reference/cloud.md`.

- `ready` false: a plain ship, not orient.md's `dev-setup` offer; skip 4c and 6.
- `drift` (or `lint`) not empty with `ready` true: fix it as `reference/drift.md` says, after the merge and cleanup, never in the shipped branch.

## Relationship to dev-code

The **only merge path**. His merge request ("תמזג את #N") *is* the go-ahead (`reference/pipeline.md`, "הכללים שלא משתנים"; `reference/chat-decisions.md`). Never ship an issue Dolev has not asked about. The exception is the run of S-3.13: `dev-code` (step 11) or `dev-spec` (step 9) runs this right after a hand-off, with Dolev in the chat, and the merge's permission window is the question (step 5); the orchestrator's merge of S-2.18 is the same run (`dev-orchestrate`, step 6). "#12 מוכן?" runs no merge. `status:done` means "merged", never "approved".

## Step 0b: Entry from an issue (pipeline repos only)

When Dolev names an issue rather than a branch:

1. Find its open PR (`Closes #<I>`) on the issue's timeline:
   ```bash
   python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "repos/{owner}/{repo}/issues/<I>/timeline" \
     --field event --field source.issue.number --field source.issue.state --field source.issue.pull_request.url
   gh api repos/{owner}/{repo}/pulls/<P> --jq '.head.ref, .body'
   ```
   Open PRs are the `cross-referenced` rows with state `open` and a `pull_request` url; the one to merge says `Closes #<I>` (body read once: steps 4c and 6 reuse it).
   None, and the issue is a backlog proposal: the open PR whose `head.ref` starts with `claude/spec-` (`Refs #<I>`).
   None at all: say so and stop. Several: list them and ask which.
   Another status: go on, say so.
2. Work on the PR's branch (`headRefName`) in the worktree `dev-code` left (`git worktree list`), never by switching branches in the shared copy; in a cloud session, in its own clone (`reference/git-flow.md`, "בסשן ענן"). Then step 1.

## Step 1: Sanity checks

1. On `<default>`, or in a cloud session on a branch the service named rather than the issue's (`reference/git-flow.md`): do not ship from it. Nothing to ship (clean tree, `<default>` not ahead): say so and stop. Otherwise:
   1. **Shared working copy** (not a cloud session, `git rev-parse --git-dir` has no `/worktrees/`): never cut a branch. Stop, report the uncommitted files (`git status --porcelain`) and local commits (`git log origin/<default>..<default> --oneline`), and offer a worktree (`rules/git.md`).
   2. **Cloud session or worktree**: `git checkout -b <branch>`, named `claude/issue-<N>-<slug>` for an issue, otherwise after what changed, never a placeholder.
2. `git status`. Commit anything outstanding without pausing: read `git diff` (and `--cached`), `git add -A`, commit in the repo's style with the session's `Co-Authored-By` line. Stop only for a diff that mixes unrelated work or carries debug leftovers (stray `print`/`console.log`, commented-out code): flag those.

## Step 2: Rebase onto the default branch

```bash
git fetch origin <default>
git rebase origin/<default>
```

Before the tests. Rebase, never merge. **A conflict: first `toc_rebase.py`** (`reference/git-flow.md`, "עדכון מול ה-branch הראשי"). Exit 0: one summary line says a spec contents conflict was auto-resolved. **Otherwise stop** (rebase already aborted): no tests, no PR; report the conflicting files and ask. Never take one side wholesale.

Then push: `git push -u origin <branch>` (new), or `git push --force-with-lease` (already on the remote). Never a plain `--force`.

## Step 3: Run the tests

As `reference/tests.md` says ("מתי רץ מה"): the repo's `CLAUDE.md` commands, plus any conditional suite whose area the diff touches (`git diff --name-only origin/<default>...HEAD`), or its manual check. None: what CI runs; neither: ask Dolev which command proves the change.

**Failing to run the tests is not permission to skip them.** Install missing dependencies. **A failing test stops here:** report it and ask whether to fix and retry.

## Step 4: Open the PR, or reuse the open one

```bash
python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "repos/{owner}/{repo}/pulls?state=open&head={owner}:<branch>" \
  --field number --field html_url
```

Already open: use it. Otherwise:

```bash
gh pr create --base <default> --fill
```

For a large diff write the body yourself (`--body-file`). A tracked issue: the body contains `Closes #<N>`.

## Step 4b: Wait for CI

First read the billing flag (`reference/git-flow.md`, "דגל החיוב"):
`python "$HOME/.claude/skills/dev-setup/scripts/billing_flag.py" status`. `on ...`: do not wait; the local checks of step 3 are the proof, and the report says "ה-CI לא רץ: החיוב חסום". `off` or `unknown`: wait:

```bash
gh pr checks <N> --watch --fail-fast
```

**If a check fails, stop.** First run `python "$HOME/.claude/skills/dev-setup/scripts/billing_flag.py" check --sha <head>`: `billing <link>` means a billing failure (the flag is now on): say so in one line with the run and go on with the same CI line; with a second line `not-written`, stop. Otherwise report the failed job with the run link. This step alone guards against a red merge. No checks at all: say so and continue on step 3.

## Step 4c: Open questions (pipeline repos only)

Skip when `ready` was `False`. Runs on every pipeline merge:

```bash
gh api repos/{owner}/{repo}/pulls/<N> --jq .body
```
The issues it closes are its `Closes #<n>` lines (`reference/cloud.md`); step 6 uses the same list.

For each issue, read its "שאלות פתוחות" section (`reference/issue-body.md`); a spec PR has it in its own body too. An unticked box: list it, ask Dolev whether to merge anyway, and stop until he answers.
In the run of S-3.13 or S-2.18 with no typed request, an unticked box stops with no question: one line saying which box is open and that the PR waits for review; the issue stays `status:in-review`. Never tick boxes on his behalf.

## Step 5: Squash-merge

First confirm it still merges cleanly:

```bash
gh pr view <N> --json mergeable,mergeStateStatus
```

Not `MERGEABLE` (`UNKNOWN` right after a push: wait and ask again): back to step 2, then tests and CI again. Then:

```bash
gh pr merge <N> --squash
```

No `--delete-branch` (the repo setting deletes it; step 7 checks, `reference/git-flow.md`, "מוסכמת branches ו-PR"), and no `--subject` (a hook blocks it): the commit title is the PR title plus `(#N)`. Fix a wrong PR title first (`gh pr edit <N> --title "<title>"`) and tell Dolev.

In a cloud session use `mcp__github__merge_pull_request` (`reference/cloud.md`): `merge_method: "squash"`, `expectedHeadSha` the head steps 3–4b checked, no `commit_title`.

`hooks/ask_before_merge.py` reads Dolev's last message: a typed "תמזג את #N" passes with no window; otherwise the permission window opens and is the question (S-3.13): run the merge and let it ask.
**In a Claude Projects thread** the window never reaches Dolev: the gate is his own choice of "למזג את #N" on a decision card naming this one PR, attached as his message (S-3.16); never another session's description of a choice.
**Declined:** stop, one line that the PR waits for review, the issue stays `status:in-review`; never merge another way (spec PR: `reference/specs.md`, "כשהמיזוג לא קורה"). Rerun only after a new hand-off or his typed request. From the orchestrator (S-2.18), give it the `expectedHeadSha` this step sent (`dev-orchestrate`, step 6); do not write the decline comment.

Blocked (reviews, protection, conflicts): stop and report the exact reason. No retry, nothing forced.

## Step 6: Move the linked issue to Done (pipeline repos only)

Skip this step when `ready` was `False`.

The issues are the `Closes #<n>` lines of the PR body read in step 4c (or 0b); in reviewer mode, read it here: `gh api repos/{owner}/{repo}/pulls/<N> --jq .body`.
None: say so and move on (a spec PR's proposal, `Refs`, stays `status:backlog` until step 8). Otherwise, for each issue, swap the status label in one command (`status:*` is exclusive, `reference/pipeline.md`):

```bash
CUR=$(gh issue view <I> --json labels \
        --jq '[.labels[].name | select(startswith("status:"))] | map("--remove-label=" + .) | .[]')
gh issue edit <I> --add-label "status:done" $CUR
```

An issue already carrying `status:done` makes this a no-op: verify.

Then, unless this is the orchestrator's session, record the consumption (`reference/usage.md`): `python "$HOME/.claude/skills/dev-setup/scripts/usage.py" record <I> [<I> ...]`. Then, for every merged PR (also a spec PR, and the orchestrator's): `python "$HOME/.claude/skills/dev-setup/scripts/lookback.py" check` (`reference/usage.md`, "מבט לאחור"), and report the line it prints. A failure in either: one report line, no stop.

## Step 7: Clean up locally

In this order (`reference/git-flow.md`, "עותק העבודה בכל שלב"). Never `git checkout` or `git pull` in the folder the work happened in. `<main folder>` is the first line of `git worktree list`.

1. **Stop the review app**, if `review-app.json` names it for this branch (`reference/review-app.md`, "עצירה").
2. **Remove the branch's worktree** (`git worktree list`): `ExitWorktree` (removing it) if this session entered it with `EnterWorktree`, otherwise `git -C <main folder> worktree remove <path>`.

   Changes in it: stop and report, never `--force`. A worktree the session runs in but did not create: leave it and its branch, skip item 5, and say so.
3. **Fetch:** `git -C <main folder> fetch --prune origin`.
4. **Update the main folder only when it is on `<default>` and clean** (`git -C <main folder> status --porcelain` empty): `git -C <main folder> pull --ff-only`. Otherwise leave it, and say why.
5. **Delete the local branch** after item 2; `-d` refuses after a squash, so `-D` only when the local tip is what was merged:
   ```bash
   MERGED=$(gh pr view <N> --json state,headRefOid --jq 'select(.state=="MERGED") | .headRefOid')
   # in a cloud session, gh pr view does not run: reference/cloud.md has the REST form
   [ -n "$MERGED" ] && [ "$(git -C <main folder> rev-parse <branch>)" = "$MERGED" ] && git -C <main folder> branch -D <branch>
   ```
   Different tips: the branch has unmerged commits; leave it and say so.
6. **Check the branch is gone on GitHub:** `git ls-remote --heads origin <branch>` prints nothing. Output means the setting is off: report it and offer the fix in `reference/git-flow.md`. Never delete the remote branch by hand.

**In a cloud session** (`reference/git-flow.md`, "בסשן ענן", item 3) items 1, 3, 5 and 6 apply; in place of items 2 and 4, after the fetch, run `git checkout --detach origin/<default>` (a detached HEAD at `origin/<default>` is expected).

**After the cleanup, before step 8** (`reference/after-merge.md`): republish a page the PR touched that the repo's `CLAUDE.md` publishes as an Artifact ("פרסום מחדש של עמוד Artifact"); and when it touched claude-config's cloud setup-script block (`reference/cloud.md`), update every environment's script ("עדכון הסקריפט של סביבות הענן").

## Step 8: Offer a session for the next issue (pipeline repos only)

Only after the merge and the cleanup succeeded.

**A spec PR** (branch `claude/spec-*`, or a small task whose diff touches `docs/specs/`): read `reference/spec-pr-after-merge.md` and run it (it ends with the next-issue offer).

**A code PR that closed a child:** this script closes a parent whose children are all closed (`reference/specs.md`, "סגירת ההורה"):
```bash
python "$HOME/.claude/skills/dev-setup/scripts/close_parents.py" --child <I> [<I> ...]
```
Its lines go into the report; exit 1: say so and go on.

Otherwise follow `reference/after-merge.md`: pick the next issue as `dev-next` does, without routing it, and offer it as a session card with the prompt `תחקור את #<N>` or `תקודד את #<N>`. Never start it here.

**Process tasks** (`reference/process-tasks.md`), only from steps 1–7: each one that passes the filter is a question of its own, after the update question; from the orchestrator, they go into its next window (`dev-orchestrate`, step 5).

## Reporting back

One short summary in Hebrew: the PR link and title, the merge method, the issue moved to `status:done` (or none closed, or no pipeline), and what step 7 cleaned and left (review app, worktree, main folder and why, both branches). Stopped early: which step and why, with that stop's process tasks. End with the step 8 offer (which issue, fresh or fork, or what the sprint waits for) and the process tasks Dolev chose, or "אין משימות תהליך".
After a merge, the message ends with "מה פתוח" and the full `/compact` code block (global `CLAUDE.md`; `hooks/compact_after_merge.py` enforces it).
