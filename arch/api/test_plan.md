# Test Plan — `/encode` end-to-end

Tests mirror source tree: `langstats/api/` → `tests/api/`. One class per
behaviour. Inline trie construction for unit tests; `tmp_path` + small
zip archives for integration tests (following `test_corpus.py` patterns).

---

## Layer 1: Loader (`tests/api/test_loader.py`)

The loader builds a trie from a corpus archive, persists it into
`trie_nodes`, and populates `postings` + `segments`. All tests use a
small synthetic archive via `_make_archive(tmp_path, ...)` and an
in-memory or `tmp_path` SQLite database.

### TestSchemaCreation

- `test_creates_tables` — load into a fresh DB; assert `datasets`,
  `trie_nodes`, `postings`, `segments` tables exist.
- `test_datasets_row` — assert a row with the correct `archive`, `lang`,
  and a non-null `loaded_at` timestamp.

### TestTrieNodePersistence

- `test_nodes_match_trie` — build a trie in memory from the same corpus,
  build codebook, compare the set of suffixes in `trie_nodes` to the
  codebook's `code_to_suffix` values. Every codebook suffix should appear
  as a row, and vice versa.
- `test_visit_counts_positive` — all `visit_count` values > 0.
- `test_depth_matches_suffix_length` — for every row, `depth ==
  len(suffix)`.
- `test_sorted_order_is_lexicographic_dfs` — `SELECT suffix ORDER BY
  suffix` produces the same sequence as `build_codebook`'s
  `code_to_suffix` values sorted by code.

### TestPostingsAndSegments

- `test_segments_populated` — at least one segment row exists after load.
- `test_postings_reference_valid_codes` — every `code` in `postings`
  appears in `trie_nodes` (via the derived codebook), or is
  `UNKNOWN_CODE`.
- `test_segment_content_nonempty` — no segment has empty `content`.

### TestSkipLogic

- `test_skips_existing_dataset` — load twice without `--force`; assert
  only one row in `datasets`, second call is a no-op.
- `test_force_reloads` — load twice with `force=True`; assert the
  dataset row is refreshed (e.g. `loaded_at` changes or row count is
  consistent).

### TestMultipleLanguages

- `test_loads_both_languages` — load an `en-xx` archive without
  `--lang`; assert two rows in `datasets` (one per language).
- `test_lang_filter` — load with `lang="xx"`; assert only one row in
  `datasets`.

---

## Layer 2: Codebook derivation (`tests/api/test_codebook.py`)

Tests that building a `CodeBook` from sorted `trie_nodes` rows produces
identical results to `build_codebook(trie)`.

### TestCodebookFromRows

- `test_matches_build_codebook` — build a trie from a known string,
  persist to DB, derive codebook from sorted rows via `enumerate`.
  Assert `code_to_suffix` and `suffix_to_code` match
  `build_codebook(trie)` exactly.
- `test_width_matches` — `width` from row-derived codebook ==
  `build_codebook(trie).width`.
- `test_max_len_matches` — `max_len` consistent.
- `test_empty_trie` — zero rows → empty codebook, `width == 0`.

### TestCodebookOrderInvariant

- `test_order_is_lexicographic` — codes are assigned in strict
  lexicographic order of suffix. `code_to_suffix[1] <
  code_to_suffix[2] < ...` under string comparison.
- `test_deterministic_across_loads` — load the same archive twice
  (with `force`), derive codebooks from each; assert identical.

---

## Layer 3: Suffix walk (`tests/api/test_suffix_walk.py`)

Unit tests for `suffix_walk`. No DB — just a `suffix_to_code` dict
constructed inline.

### TestSuffixWalkBasic

- `test_single_known_char` — input `"a"` with codebook `{"a": 1}` →
  no committed codes, buffer = `BufferState("a", 1, ...)`.
- `test_two_chars_extend` — input `"ab"` with codebook
  `{"a": 1, "ab": 2}` → no committed, buffer text = `"ab"`,
  code = 2.
- `test_two_chars_break` — input `"ab"` with codebook `{"a": 1, "b": 2}`
  (no `"ab"`) → committed = `[code 1, suffix "a"]`, buffer = `"b"`.

### TestSuffixWalkCommit

- `test_full_consumption` — input where every character triggers a break
  (single-char codebook). All codes committed, buffer is `None`.
- `test_known_sequence` — `"ababab"` against a codebook derived from
  `SuffixTrie().insert_segment("ababab")`. Verify committed suffixes
  match `encode_segment` output.

### TestSuffixWalkUnknown

- `test_unknown_char` — input `"x"` not in codebook → committed with
  `code == UNKNOWN_CODE`, buffer is `None`.
- `test_unknown_after_known` — input `"ax"` with `{"a": 1}` → committed
  `["a", unknown]`, buffer is `None`.
- `test_unknown_before_known` — input `"xa"` → committed `[unknown]`,
  buffer = `"a"`.

### TestSuffixWalkEmpty

- `test_empty_input` — returns `([], None)`.

### TestSuffixWalkConsistency

- `test_committed_offsets_contiguous` — for any input, the committed
  codes' `(offset, length)` spans are contiguous and non-overlapping,
  and their total length + buffer length == input length.

---

## Layer 4: Continuations (`tests/api/test_continuations.py`)

Tests the LRU-cached range-scan continuation lookup.

### TestContinuationsBasic

- `test_returns_subtree` — load a known trie with `"q"`, `"qu"`,
  `"que"`, `"qui"`. Query continuations for buffer `"q"` → returns
  suffixes `["qu", "que", "qui"]` (everything extending `"q"`).
- `test_deep_subtree` — buffer `"qu"` → returns `["que", "qui"]`
  (not `"q"` itself).
- `test_no_continuations` — buffer is a leaf node → returns `[]`.
- `test_buffer_not_in_trie` — buffer `"z"` not present → returns `[]`.
- `test_empty_buffer` — buffer `""` → returns all suffixes in the trie
  (everything extends the root).

### TestContinuationCodes

- `test_codes_match_codebook` — every `Continuation.code` in the result
  matches `suffix_to_code[continuation.suffix]`.

### TestContinuationCache

- `test_cache_hit` — call continuations twice with the same args; assert
  `cache_info().hits == 1` after the second call.
- `test_cache_miss_on_different_buffer` — different buffer values produce
  independent cache entries.
- `test_cache_miss_on_different_dataset` — same buffer, different
  `dataset_id` → separate cache entries.

### TestContinuationDecorator

- `test_decorator_transparent` — the decorated function returns the same
  results as calling the raw query + manual code resolution.
- `test_maxsize_eviction` — create a decorator with `maxsize=2`, call
  with 3 distinct buffers, assert `cache_info().misses == 3` and
  `cache_info().currsize == 2`.

---

## Layer 5: `/encode` endpoint integration (`tests/api/test_encode.py`)

End-to-end tests through `handle_encode`. Each test loads a small
archive into a `tmp_path` SQLite DB via the loader, then calls the
handler.

### Fixture

```python
def _setup(tmp_path, corpus_lines, lang="xx"):
    """Load a small archive and return (dataset_store, codebooks)."""
    archive = _make_archive(tmp_path, corpus_lines, corpus_lines)
    db_path = str(tmp_path / "test.db")
    load_dataset(archive, lang, db_path, prune_threshold=0.0)
    ...  # construct store, load codebook
    return dataset_store, codebooks
```

### TestEncodeEndToEnd

- `test_committed_plus_buffer_covers_input` — for any input, the sum of
  committed lengths + buffer text length == input length.
- `test_committed_codes_valid` — all committed codes appear in the
  codebook (or are `UNKNOWN_CODE`).
- `test_buffer_code_matches_suffix` — `buffer.code ==
  suffix_to_code[buffer.text]` when the buffer text is in the codebook.
- `test_continuations_extend_buffer` — every continuation suffix starts
  with the buffer text.
- `test_continuations_are_codebook_entries` — every continuation suffix
  exists in `suffix_to_code`.

### TestEncodeIncremental

Simulates keystroke-by-keystroke input, verifying the search-as-you-type
contract.

- `test_adding_char_extends_or_commits` — for input `"abc"`, call
  `handle_encode` with `"a"`, `"ab"`, `"abc"`. At each step, either the
  buffer extends (same committed list, longer buffer) or a new code is
  committed (committed list grows, buffer resets).
- `test_continuations_narrow_with_input` — continuations for `"a"` is a
  superset of (or equal to) continuations for `"ab"`.

### TestEncodeEdgeCases

- `test_empty_input` — returns empty committed, no buffer, continuations
  = all suffixes (root subtree).
- `test_all_unknown` — input entirely outside the codebook → all
  committed with `UNKNOWN_CODE`, no buffer.
- `test_invalid_dataset` — non-existent dataset raises or returns an
  error.
- `test_invalid_lang` — valid archive, wrong language → error.

### TestEncodeUnicode

- `test_hebrew_input` — load a Hebrew corpus archive, encode Hebrew
  text. Committed codes resolve to Hebrew suffixes.
- `test_mixed_script` — input mixing Latin and CJK. Codes and
  continuations are consistent with the codebook's content.
