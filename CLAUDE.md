# CLAUDE.md

Read `README.md` for codebase structure, API docs, and examples.

## Commands

```
python3 -m pytest tests/ -v          # run tests
python3 -m pytest tests/ -v -W error # run tests, warnings as errors
```

Use `python3 -m` (not bare `python3 script.py`) so imports resolve correctly.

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
