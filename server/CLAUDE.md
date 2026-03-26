# Server (Python)

Read the root `CLAUDE.md` for repo-wide policies before reading this file.

## Commands

```
uv run pytest tests/ -v              # run tests
uv run pytest tests/ -v -W error     # run tests, warnings as errors
```

Run from `server/`. Use `uv run` (not bare `python3`) so imports resolve
correctly and all dependencies are available.

## Dependencies

Dependencies are declared in `pyproject.toml`. To add a dependency:

```
uv add --package langstats <package>
```

This updates `pyproject.toml` and `uv.lock` in one step.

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
- Before adding, removing, or restructuring tests, read `arch/api/test_overview.md` for a map of existing coverage

## Preflight check

```
uv run pytest tests/api/test_search.py::TestSearchNoMatches -v
```

## Definition of done

A feature is complete when:

1. All new tests pass (`uv run pytest tests/ -v -W error`)
2. No existing tests broken
3. Ruff lint passes (pre-commit runs this)
4. OpenAPI spec (`arch/api/openapi.yaml`) updated if API surface changed
5. Test overview (`arch/api/test_overview.md`) updated if tests added/removed/restructured
6. README.md updated if API behaviour, parameters, or response shapes changed
7. Spec in `arch/` marked as implemented or removed if fully delivered
