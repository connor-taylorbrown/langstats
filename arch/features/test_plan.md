# Feature System — Test Plan

## File Structure

```
tests/api/
    test_loader.py              — orchestrator tests (restructured)
    test_feature.py             — feature protocol contract tests
    features/
        __init__.py
        test_index.py           — index feature unit tests
```

Tests mirror the source tree per project convention:

- `langstats/api/feature.py` -> `tests/api/test_feature.py`
- `langstats/api/features/index.py` -> `tests/api/features/test_index.py`
- `langstats/api/loader.py` -> `tests/api/test_loader.py` (existing, restructured)

---

## `tests/api/test_feature.py` — Feature Protocol Contract (NEW)

Parameterised over every entry in `FEATURES`. Verifies that each registered
feature satisfies the interface contract without exercising feature-specific
logic.

### TestFeatureInterface

| Method | Asserts |
|---|---|
| `test_has_name` | `feature.name` is a non-empty string |
| `test_setup_accepts_parser` | `setup()` runs without error on a fresh `ArgumentParser` |
| `test_schema_returns_valid_sql` | `schema()` output is accepted by `sqlite3.executescript` |
| `test_reload_on_empty_db` | `reload()` does not raise on an initialised-but-empty database |
| `test_schema_tables_are_unique` | No two features declare the same table name |

---

## `tests/api/features/test_index.py` — Index Feature (NEW, extracted)

Unit tests for `IndexFeature`. Exercises `load()` and `reload()` against a
real SQLite database with a small corpus.

Uses the same `_make_archive` / `_connect` helpers and `CORPUS` fixture as the
current `test_loader.py`.

### TestIndexLoad

Migrated from current `TestPostingsAndSegments`:

| Method | Asserts |
|---|---|
| `test_segments_populated` | Segment count > 0 for the dataset |
| `test_postings_reference_valid_codes` | All posting codes are in the codebook or `UNKNOWN_CODE` |
| `test_segments_have_line` | Every segment has `line >= 0` |
| `test_segments_have_punctuation` | At least one segment has non-empty `close_punc` |
| `test_segment_content_nonempty` | No empty-string content rows |

### TestIndexReload (NEW)

| Method | Asserts |
|---|---|
| `test_reload_clears_segments` | After `reload()`, no segments for that dataset_id |
| `test_reload_clears_postings` | After `reload()`, no postings for that dataset_id |
| `test_reload_preserves_other_dataset` | A second dataset_id's rows survive `reload()` on the first |
| `test_reload_then_load_repopulates` | `reload()` + `load()` produces identical rows to a fresh load |

---

## `tests/api/test_loader.py` — Orchestrator (RESTRUCTURED)

Tests that remain here exercise the orchestrator's own responsibilities.
Feature-specific assertions (postings, segments) are removed; integration
tests verify the orchestrator-to-feature boundary.

### TestSchemaCreation (revised)

| Method | Asserts |
|---|---|
| `test_creates_tables` | Core tables (`datasets`, `trie_nodes`, `codebook`) plus all feature tables exist after `init_db` |
| `test_datasets_row` | Unchanged: correct archive, lang, timestamp |

### TestTrieNodePersistence (unchanged)

| Method | Asserts |
|---|---|
| `test_nodes_match_trie` | DB suffixes match in-memory codebook |
| `test_visit_counts_positive` | All visit counts > 0 |
| `test_depth_matches_suffix_length` | `depth == len(suffix)` for all rows |
| `test_sorted_order_is_lexicographic` | Suffixes in sorted order |

### TestCodebookPersistence (unchanged)

| Method | Asserts |
|---|---|
| `test_codebook_table_created` | `codebook` table in `sqlite_master` |
| `test_codebook_row_count_matches_trie_nodes` | Same count |
| `test_codebook_codes_start_at_one` | `MIN(code) == 1` |
| `test_codebook_codes_contiguous` | Codes are `range(1, n+1)` |
| `test_codebook_suffixes_match_trie_nodes` | Suffix sets equal |
| `test_codebook_matches_build_codebook` | DB mapping matches `build_codebook()` output |
| `test_postings_codes_subset_of_codebook` | Cross-table integrity (integration) |
| `test_force_reload_replaces_codebook` | Codebook identical after force reload |

### TestSkipLogic (revised)

| Method | Asserts |
|---|---|
| `test_skips_existing_dataset` | Unchanged: one row after double load |
| `test_force_reloads` | Unchanged: timestamp updated |
| `test_force_calls_feature_reload` | **(NEW)** After force reload, feature tables are repopulated (not stale) |

### TestMultipleLanguages (unchanged)

| Method | Asserts |
|---|---|
| `test_loads_both_languages` | Two dataset rows after loading en + xx |
| `test_lang_filter` | Only the specified language is loaded |

### TestFeatureIntegration (NEW)

End-to-end tests that verify the orchestrator drives features correctly.

| Method | Asserts |
|---|---|
| `test_all_feature_tables_created` | After `init_db`, every table from every registered feature exists in `sqlite_master` |
| `test_load_populates_feature_tables` | After `load_dataset`, feature tables have rows |
| `test_force_clears_feature_tables` | Force reload empties then repopulates feature tables |

---

## Migration Summary

| Current location | Destination | Rationale |
|---|---|---|
| `TestPostingsAndSegments.*` | `features/test_index.py::TestIndexLoad` | Tests the index feature's output, not the orchestrator |
| `TestCodebookPersistence.test_postings_codes_subset_of_codebook` | Stays in `test_loader.py` | Cross-table integrity is an integration concern |
| `TestCodebookPersistence.test_force_reload_replaces_codebook` | Stays in `test_loader.py` | Force-reload is orchestrator behaviour |
| All other classes | Stay in `test_loader.py` | Test orchestrator-owned tables and logic |

---

## Known Gaps

1. **Feature ordering.** No test verifying that features fire in declared list
   order. Matters once a second feature depends on the first's tables. Not
   needed until the embedding feature lands.

2. **`setup()` argument conflicts.** No test asserting that two features don't
   register the same argparse flag. Low risk with one feature; becomes real
   with embeddings adding `--dim`, `--window`, etc.

3. **`args` passthrough.** No test verifying that feature-specific CLI args
   actually reach `load()`. The index feature has no custom args today, so
   there's nothing to assert. The embedding feature will be the first real
   consumer of this path.

4. **Schema migration.** No test for loading a database created before a
   feature was registered (missing feature tables). `CREATE TABLE IF NOT
   EXISTS` handles this implicitly, but there is no explicit coverage.

5. **Feature error handling.** No test for what happens if `feature.load()`
   raises mid-transaction. The orchestrator does a single `con.commit()` at
   the end, so a failure leaves the DB clean, but this is not tested.
