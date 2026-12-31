---
name: dev-setup
description: Installs Dolev's GitHub × Claude Code issue pipeline in the current repo — the status:/area: labels, a check that the shared task and bug issue forms reach the repo, the close-out workflow, the open-questions gate, the sprint-goal guard, sprint milestones, and a pointer in CLAUDE.md — so that dev-issue, dev-next, dev-spec, dev-plan, dev-code and dev-ship work there — and moves a repo installed before the spec-first order onto it, or installed with a Project board off it. Use whenever Dolev asks to set up, install, bootstrap or add "the pipeline" / "הצינור" / "the workflow from CRM" to a repo, starts a new project and wants the same flow, or when another dev-* skill reports the pipeline is missing. Also holds the shared reference files and scripts the other dev-* skills use.
---

# Set up the pipeline in a repo

This folder is also the shared home of the pipeline: `reference/`, the scripts, the actions and the templates. What each file is: `README.md` here. Each step names the file it needs, in `reference/` (`$HOME/.claude/skills/dev-setup/reference/`): read it when you reach the step.

## Step 0: What is already there

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

`ready: True`, `missing_files: []`, `lint: []`, `netlify: []` and `drift: []`: it is installed and up to date. Say so and stop, writing nothing.
`ready: True` with a non-empty `drift`: an older install. Fix what copies fix as `reference/drift.md` says, and take its `report` lines to step 8 (spec-first order), step 3 (forms not checked) and step 6 (a Windows-only review-app command is offered as a task in that repo, `reference/review-app.md`).
Otherwise note what is missing; only that gets added. A repo with the pipeline and a non-empty `lint` goes through the lint parts of steps 1, 3 and 6 only. Never overwrite an existing workflow, script or issue form: show the diff and ask.

## Step 1: Agree on the setup before writing anything

Everything here writes to GitHub or to the repo. Show Dolev one list, and wait for his yes (what each item is for: `reference/setup.md`; sprints: `reference/pipeline.md`, "ספרינטים"):

| item | default | ask about |
|---|---|---|
| repo | from step 0 | — |
| `area:*` labels | `backend`, `frontend`, `both`, `infra` | fit this project? |
| milestones (sprints) | none | the names, in order, in Hebrew |
| CI tests workflow | only if the repo has none | which commands |
| lint | ruff for Python, eslint for React, by the files in the repo | — |
| "Automatically delete head branches" | on (`reference/git-flow.md`) | — |
| squash merge commit title | the PR title (`PR_TITLE`) | — |
| ruleset `protect-main` | on, in a public repo (from a cloud session: left to Dolev); a private one is skipped | — |
| file guide in `README.md` | only if `missing_files` names it | the description line |

There is no Project board: labels are the source of truth. A repo installed with a board gets step 4.

## Step 2: Labels

Names are exact (`reference/pipeline.md`, "אוצר המילים"). List what exists, create the missing pipeline labels (they live in `drift_check.py`, `LABELS`), then the `area:*` list Dolev agreed to (not necessarily these four):

```bash
python "$HOME/.claude/skills/dev-setup/scripts/gh_list.py" "repos/{owner}/{repo}/labels" --field name --field description
python "$HOME/.claude/skills/dev-setup/scripts/drift_check.py" --create-labels
gh label create "area:backend" --color 1d76db --description "צד שרת"   # likewise frontend b60205, both 5319e7, infra 006b75
```

Never `--force`. An existing label with the right name is kept; if its description differs, show both and change it only on his yes (`gh label edit <name> --description ...`).

## Step 3: Files

Issue forms are not copied: check `issue_forms` from step 0. `<owner>/.github`: nothing to do. `repo`: its own `ISSUE_TEMPLATE/` hides every shared form, so show the diff against `dolev2/.github` and offer to delete it. Empty: stop and tell Dolev that `<owner>/.github` is missing. `unknown`: `reference/setup.md`, "טפסי ה-issues".

Copy from `$HOME/.claude/skills/dev-setup/templates/.github/` into `.github/`, only what is missing: `workflows/open-questions-gate.yml`, `close-out.yml` and `sprint-goal-guard.yml`, as they are (each calls a shared action; what each does: `reference/setup.md`, "האוטומציות"). A repo with an old `.github/scripts/check_open_questions.py`: replace its workflow with the template and delete the script, after showing the diff. `sync-project.yml` is step 4.
No CI and Dolev agreed to one: build `tests.yml` from the template, with the repo's real test commands (`reference/tests.md`); never invent commands.
Lint and Netlify, by what step 0 listed: `reference/repo-files.md`, "lint" and "Netlify". Fixing what lint finds in existing code is the repo's lint task, not a setup run.

## Step 4: Take a board off

Only when the repo has `sync-project.yml` or a `PROJECT_NUMBER` variable; otherwise skip. Follow `reference/board.md`: propose each item, and do it only on Dolev's yes for that item. Only the board is deleted: never an issue, label or milestone.

## Step 5: Milestones and repo settings

```bash
gh api repos/{owner}/{repo}/milestones -f title="<name>" -f description="<goals>"
gh api -X PATCH repos/{owner}/{repo} -F delete_branch_on_merge=true -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=COMMIT_MESSAGES
```
Titles are in Hebrew. The description is the sprint's goals, a numbered list with nothing after it (`reference/pipeline.md`, "מטרות הספרינט"). Create milestones in sprint order, the lowest number is the current sprint, and the `Triage` milestone too: exactly that title, description `1. כל משימה כאן משובצת בספרינט אמיתי.`

Protect the default branch: `reference/protect-main.md`.

## Step 6: CLAUDE.md

Add a short section to the repo's `CLAUDE.md` (create the file only if Dolev agrees):

```markdown
## צינור העבודה
משימות מנוהלות כ-issues ב-<owner/repo>, עם תוויות `status:*`, בלי לוח Project.
ה-milestones הם הספרינטים. המנגנון: הסקילים `dev-issue`, `dev-next`, `dev-plan`, `dev-code`,
`dev-ship`, ולפניהם `dev-spec` לאפיון (ב-`~/.claude/skills/`), והמסמך `dev-setup/reference/pipeline.md`.
האפיונים ב-`docs/specs/`.
```

Then "הרמה לסקירה", in the format of `reference/review-app.md`: ask Dolev for the command, the ports with the variable that moves each, and the URL, or write `אין אפליקציה.` A Windows-only command (`.ps1`, `.cmd`): also ask for one that runs on Linux (`פקודה`), and write the Windows one as `פקודה ב-Windows`; without it, offer a task in that repo for the Linux one.
Keep `CLAUDE.md` to what is specific to the repo (`rules/code-general.md`). The spec exemption line (`reference/specs.md`, "מי פטור מאפיון") only when Dolev asks. A rule already in `~/.claude/rules/` and repeated there: tell Dolev, do not delete it.
It also needs a tests section with the exact commands, lint included (`reference/tests.md`); none: ask, never guess.
`missing_files` names `README.md (file guide)` or `lint` names the check: `reference/repo-files.md`, "מדריך הקבצים" and "בדיקת המדריך". Fill the guide from the files actually in the repo, never guess a file's purpose.

## Step 7: Verify and hand over

```bash
python "$HOME/.claude/skills/dev-setup/scripts/pipeline_info.py"
```

Expect `ready: True`, `missing_files: []` and `lint: []`. The file changes are uncommitted: offer to ship them with `dev-ship`. Tell Dolev what is left for him: the first issues (`dev-issue`), what step 4 left for his computer, and the ruleset line (`reference/protect-main.md`, "מה נשאר לדולב").

## Step 8: Move to the spec-first order (a repo installed before it)

Found by either sign (a repo marked exempt, `spec_exempt.py` exit 0, needs only the size check):

```bash
grep -n "spec-check" .github/workflows/tests.yml
python "$HOME/.claude/skills/dev-setup/scripts/spec_check.py"
```

No `spec-check` step, a warning that an open issue has no spec line, or "N spec files": propose and wait for Dolev's yes, then follow `reference/specs.md`, "ריפו שהותקן לפני הסדר החדש". Until it is done, step 7 lists what is left.
No `size-check` step (`grep -n "size-check" .github/workflows/tests.yml`): `reference/repo-files.md`, "בדיקת הגודל".

## Golden rules

- Nothing is written to GitHub before Dolev agrees to the list in step 1.
- Never overwrite an existing workflow, script, issue form or label description silently.
- Never handle the token.
- Label names are a contract with the scripts: exact text only.
