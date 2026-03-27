# AGENTS.md

Instructions for agents working in isolated worktrees on this repo.

## Preflight check

Before doing anything else, run these checks in order. If any fails, **STOP
IMMEDIATELY** and report the error. Do not read files, do not write code — just
report the failure and exit.

1. Check `arch/journal/` is empty. If it contains entries, stop — the
   orchestrator must reconcile them before agents can proceed.
2. Run the package-specific preflight (see that package's `CLAUDE.md`).

## Before you start

1. Read root `CLAUDE.md` for repo-wide policies.
2. Read the `CLAUDE.md` in the package you're working on (`server/` or `ui/`).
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
- Run the full test suite and lint before committing — see the package's
  `CLAUDE.md` for commands.

## Definition of done

Before committing, verify every item in the package's `CLAUDE.md` § Definition
of done.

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
