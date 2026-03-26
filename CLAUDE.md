# CLAUDE.md

Read `README.md` for codebase structure, API docs, and examples.
Read `ui/CLAUDE.md` before working on UI code.

## Commands

```
./venv/bin/python -m pytest tests/ -v          # run tests
./venv/bin/python -m pytest tests/ -v -W error # run tests, warnings as errors
```

Use `./venv/bin/python -m` (not bare `python3 script.py`) so imports resolve correctly and all dependencies are available.

## Dependencies

All deps live in `requirements.txt`. When adding a dependency, install into the venv and update `requirements.txt` in the same change:

```
./venv/bin/pip install <package>
```

## Conventions

- Tests mirror source tree: `langstats/trie/foo.py` -> `tests/trie/test_foo.py`
- One test class per behaviour, named `TestDescriptiveName`
- Test methods: `test_<specific_case>`
- Plain `assert` statements (no unittest-style `self.assert*`)
- No project-level `conftest.py`; fixtures are local helpers in each test file
- Temp files via pytest `tmp_path` fixture
- Small test archives via `_make_archive(tmp_path, ...)` helper (see `test_corpus.py`)
- Inline trie construction for unit tests: `trie = SuffixTrie(); trie.insert_segment("...")`
- Pre-commit runs ruff — fix lint before committing
- Before adding, removing, or restructuring tests, read `arch/test_overview.md` for a map of existing coverage
- Red-green TDD: write a failing test first, then write the minimum code to make it pass. Do not write production code without a failing test driving it

## Writing specs

Specs live in `arch/`. Before writing one, read the source files you're speccing against — don't rely on summaries or memory alone.

- Read the current implementation of any function/module being changed or extended
- Read the existing tests (`arch/test_overview.md` has the map) to understand what's already covered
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

## Definition of done

A feature is complete when:

1. All new tests pass (`./venv/bin/python -m pytest tests/ -v -W error`)
2. No existing tests broken
3. Ruff lint passes (pre-commit runs this)
4. OpenAPI spec (`arch/api/openapi.yaml`) updated if API surface changed
5. Test overview (`arch/test_overview.md`) updated if tests added/removed/restructured
6. README.md updated if API behaviour, parameters, or response shapes changed
7. Spec in `arch/` marked as implemented or removed if fully delivered
