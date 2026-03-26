# AGENTS.md

Instructions for agents working in isolated worktrees on this repo.

## Preflight check

Before doing anything else, run these two commands:

```
ls ./venv/bin/python
./venv/bin/python -m pytest tests/api/test_search.py::TestSearchNoMatches -v
```

If either fails, **STOP IMMEDIATELY** and report the error. Do not read files,
do not write code — just report the failure and exit.

## Before you start

1. Read `CLAUDE.md` — it has commands, conventions, and the definition of done.
2. Read the spec you've been assigned (under `arch/`).
3. Read the source files the spec touches — don't work from the spec alone.

## Red-green TDD

This is non-negotiable. For every behaviour change:

1. **Red:** Write a failing test. Run it and confirm it fails.
2. **Green:** Write the minimum production code to make it pass.
3. **Refactor** only once green.

Do not write production code without a failing test driving it. Do not write
all tests up front — alternate: one test, then the code to pass it.

## Workflow

- Work on a named branch (not `main`). Do not merge.
- Run `./venv/bin/python -m pytest tests/ -v -W error` before committing.
  All tests — not just yours — must pass.
- Fix ruff lint issues before committing (pre-commit runs ruff).
- Make a single commit covering the full feature. Use a descriptive message.

## Definition of done

Before committing, verify every item in `CLAUDE.md` § Definition of done:

1. All tests pass (new and existing), warnings as errors
2. Ruff clean
3. `arch/api/openapi.yaml` updated if API surface changed
4. `arch/test_overview.md` updated if tests added/removed
5. `README.md` updated if API behaviour/params/responses changed

Do NOT merge to main. Leave the branch for review.

## What not to do

- Don't add features beyond the spec.
- Don't refactor code you didn't change.
- Don't add comments, docstrings, or type annotations to untouched code.
- Don't create a conftest.py — fixtures are local helpers.
- Don't install new dependencies without explicit spec requirement.
