---
name: ship-issue
description: Ship the current issue's work. Refuse if ruff, format, mypy or pytest fail; otherwise commit, push, open a PR that closes the issue with per-criterion evidence, and tick the verified checkboxes on the issue.
argument-hint: "[issue]"
disable-model-invocation: true
---

Ship the work for one GitHub issue. Arguments: `$ARGUMENTS`.

Calling this skill is the user's request to commit and push. Do nothing beyond the steps below; never merge.

## 0. Issue number
- If the arguments contain a number, that is the issue.
- Otherwise, take it from the branch: `git branch --show-current` must match `^[a-z]+/(\d+)-` (format `<type>/<number>-<slug>`, e.g. `feat/6-rules-engine`).
- If neither gives a number (on `main`, or a branch that doesn't match), ask the user for the issue number and stop until they answer.

## 1. Read the issue
`gh issue view <N> --json number,title,body,comments,state`. If it is closed, stop and tell the user. The acceptance criteria are the checkboxes in the body plus every requirement added in the comments.

## 2. Refuse on failing checks
Run each command and keep its output:
```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests evals .claude/hooks
uv run pytest
```
If any of them fails, stop. Show the failing command and its output, and do not commit, push, or touch GitHub.

## 3. Branch
If on `main`, create `<type>/<N>-<slug>`, where `<type>` is one of `feat`, `fix`, `docs`, `chore`, `refactor` or `test` and fits the issue, and `<slug>` is a short kebab-case title. Otherwise stay on the current branch.

## 4. Commit
- Run `git status` and stage only the files that belong to the issue, by name.
- Never stage `.env`, `.claude/settings.local.json` or other secrets. If one shows up, stop and ask.
- Commit with a Conventional Commits message in English, like `feat: coverage rules engine`. Do not add `(#N)`: the squash merge adds the PR number.
- End the message with the attribution lines this session's instructions give for commits.

## 5. Push
`git push -u origin <branch>`.

## 6. Pull request
Write the body file in the scratchpad. Check `gh pr view --json url,state` for the branch:
- **An open PR exists** (a re-run after review fixes): `gh pr edit --body-file <file>`.
- **None exists:** `gh pr create --base main --title "<same as the commit subject>" --body-file <file>`.

The body contains:
- `Closes #<N>` on the first line.
- A one-paragraph summary of the change.
- An **Acceptance criteria** section with one entry per criterion, from the body and the comments, in the issue's order:
  - the criterion
  - how it was verified: the exact command and the relevant part of its output (in a fenced block), or the file:line that meets it when no command can show it
  - whether it is met.

  Mark anything not fully met, or met as amended by the user, as such and explain why; never call it met.
- The output of the four checks from step 2 (summary lines are enough, e.g. `8 passed`).
- The attribution line this session's instructions give for PR descriptions.

## 7. Tick the issue
- Fetch the current body with `gh issue view <N> --json body -q .body` into a file in the scratchpad.
- Change `- [ ]` to `- [x]` only for the criteria step 6 lists as met with evidence. Leave all other text unchanged.
- Run `gh issue edit <N> --body-file <file>`.
- Criteria that appear only in comments have no checkbox. The PR lists them.

## 8. Report
Give the PR URL, the branch, and which checkboxes were ticked and which were left unticked, and why.
