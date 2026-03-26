# CLAUDE.md

Read `README.md` for codebase structure, API docs, and examples.

## Packages

- Read `server/CLAUDE.md` before working on Python code.
- Read `ui/CLAUDE.md` before working on UI code.

## Red-green TDD

Non-negotiable. For every behaviour change:

1. **Red:** Write a failing test. Run it and confirm it fails.
2. **Green:** Write the minimum production code to make it pass.
3. **Refactor** only once green.

Do not write production code without a failing test driving it. Alternate: one
test, then the code to pass it.

## Writing specs

Specs live in `arch/`. Before writing one, read the source files you're speccing against — don't rely on summaries or memory alone.

- Read the current implementation of any function/module being changed or extended
- Read the existing tests (`arch/api/test_overview.md` or `arch/ui/test_overview.md`) to understand what's already covered
- Read the DB schema (grep for `CREATE TABLE`) — don't invent columns or tables that don't exist
- Read `arch/api/openapi.yaml` and `README.md` for current API surface
- Show concrete signatures (before/after), SQL, and pseudocode — not just prose descriptions
- Include a test plan as a table: test name | what it validates
- Note backwards compatibility: default values that preserve existing behavior
- Note performance characteristics: what's bounded, what could blow up

## Agent permissions

Claude permissions that agents need (e.g. `Bash(npm:*)`, `Bash(npx:*)`) must be
added to `~/.claude/settings.json`, not to repo-level `.claude/settings.json` or
`.claude/settings.local.json`. Repo-level settings are not available inside
agent worktrees. The user-level file is the only scope agents reliably inherit.

Worktree symlink config (`worktree.symlinkDirectories`) also lives in
`~/.claude/settings.json` for the same reason.
