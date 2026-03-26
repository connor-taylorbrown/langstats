# AGENTS.md

Instructions for agents working in isolated worktrees on this repo.

## Preflight check

Before doing anything else, run the appropriate preflight for your task.
If any command fails, **STOP IMMEDIATELY** and report the error. Do not read
files, do not write code — just report the failure and exit.

### Python preflight

```
ls ./venv/bin/python
./venv/bin/python -m pytest tests/api/test_search.py::TestSearchNoMatches -v
```

### UI preflight

```
test -d ui/node_modules || (cd ui && npm install)
cd ui && npx tsc --noEmit
cd ui && npx vitest run --passWithNoTests 2>&1 | tail -5
```

`ui/node_modules` is normally symlinked into worktrees via
`~/.claude/settings.json` (`worktree.symlinkDirectories`). The `npm install`
fallback handles the case where the symlink is missing.

## Before you start

1. Read `CLAUDE.md` — it has commands, conventions, and the definition of done.
2. For UI work, also read `ui/CLAUDE.md` — it has feature architecture rules,
   TDD workflow, and the UI definition of done.
3. Read the spec you've been assigned (under `arch/`).
4. Read the source files the spec touches — don't work from the spec alone.

## Red-green TDD

This is non-negotiable. For every behaviour change:

1. **Red:** Write a failing test. Run it and confirm it fails.
2. **Green:** Write the minimum production code to make it pass.
3. **Refactor** only once green.

Do not write production code without a failing test driving it. Do not write
all tests up front — alternate: one test, then the code to pass it.

## Workflow

- Work on a named branch (not `main`). Do not merge.
- Make a single commit covering the full feature. Use a descriptive message.

### Python workflow

- Run `./venv/bin/python -m pytest tests/ -v -W error` before committing.
  All tests — not just yours — must pass.
- Fix ruff lint issues before committing (pre-commit runs ruff).

### UI workflow

- Red-green TDD: one failing test, then the minimum code to pass it.
- Run `npx tsc --noEmit` after each red-green cycle — type errors are bugs.
- Run `npm test` to confirm tests pass.
- Run `npm run lint` before committing — can be deferred to the end but must
  pass before the commit lands.

## Definition of done

### Python

Before committing, verify every item in `CLAUDE.md` § Definition of done:

1. All tests pass (new and existing), warnings as errors
2. Ruff clean
3. `arch/api/openapi.yaml` updated if API surface changed
4. `arch/test_overview.md` updated if tests added/removed
5. `README.md` updated if API behaviour/params/responses changed

### UI

Before committing, verify every item in `ui/CLAUDE.md` § Definition of done:

1. `npx tsc --noEmit` — type check clean
2. `npm test` — all vitest tests pass
3. `npm run lint` — eslint clean

Do NOT merge to main. Leave the branch for review.

## Cleanup

After committing, remove your worktree so the branch can be checked out for
review:

```
git worktree remove --force <worktree-path>
```

Worktree removal does not affect the branch — commits are stored in refs, not
in the worktree directory.

## What not to do

- Don't add features beyond the spec.
- Don't refactor code you didn't change.
- Don't add comments, docstrings, or type annotations to untouched code.
- Don't create a conftest.py — fixtures are local helpers.
- Don't install new dependencies without explicit spec requirement.
