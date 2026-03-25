# Codebook Rationalisation — Test Plan

## Background

The loader (`build_codebook()` in `encoding.py`) and the runtime endpoints
(`build_codebook_from_rows()` in `store.py`) derive codebooks with different
code assignments. The loader uses a stack-based DFS that interleaves code
assignment across depth levels; the runtime enumerates `trie_nodes ORDER BY
suffix`, which is pure lexicographic order. These orderings diverge for any
trie deeper than one level. Because the loader's codebook is what writes the
`postings` table, codes returned by `/encode` and `/pair` do not match
`postings`, and `/search` gives wrong results.

The fix: the loader persists the codebook it actually uses to a new `codebook`
table. The runtime reads that table directly instead of re-deriving codes from
`trie_nodes`.

---

## 1. Integration Tests (new)

End-to-end tests for the workflow that is currently broken.

### `tests/api/test_encode_search_roundtrip.py`

**TestEncodeSearchRoundTrip**

| Test | Description |
|------|-------------|
| `test_encode_then_search_finds_segment` | Load corpus. Pick a segment's content. `handle_encode()` → codes → `handle_search()`. Assert original segment in results. |
| `test_encode_unique_segment_returns_only_that_line` | Encode text unique to one line. Search. Assert only that line returned. |
| `test_encode_shared_text_returns_all_matching_lines` | Encode text common to multiple lines. Search. Assert all matching lines returned. |
| `test_unknown_code_not_in_postings` | Encode string with unknown characters. Assert UNKNOWN_CODE (0) never appears in postings results. |

### `tests/api/test_pair_encode_consistency.py`

**TestPairEncodeConsistency**

| Test | Description |
|------|-------------|
| `test_pair_codes_match_encode_codes` | Load dual-language archive. `/pair` for a line. For each segment, `handle_encode()` with the segment content. Assert code sequences identical. |
| `test_pair_codes_match_postings` | For a segment, query its codes from `postings` directly. Assert they match `/pair` response codes. |

### `tests/server/test_app.py` (addition)

**TestEncodeSearchIntegration**

| Test | Description |
|------|-------------|
| `test_encode_search_round_trip_via_http` | GET `/encode` with segment text → extract committed codes → GET `/search` with those codes → assert original segment appears. |

---

## 2. Module-Level Regression Tests

### `tests/api/test_loader.py` (additions)

**TestCodebookPersistence**

| Test | Description |
|------|-------------|
| `test_codebook_table_created` | After `load_dataset()`, assert `codebook` table exists. |
| `test_codebook_row_count_matches_trie_nodes` | Same number of entries as `trie_nodes` for the dataset. |
| `test_codebook_codes_start_at_one` | Minimum code is 1 (0 reserved for unknown). |
| `test_codebook_codes_contiguous` | Codes are 1..N with no gaps. |
| `test_codebook_suffixes_match_trie_nodes` | Set of suffixes in `codebook` equals set in `trie_nodes`. |
| `test_codebook_matches_build_codebook` | Each `(code, suffix)` row matches `build_codebook(trie)` output. Definitive correctness check. |
| `test_postings_codes_subset_of_codebook` | Every code in `postings` appears in `codebook`. |
| `test_force_reload_replaces_codebook` | `force=True` drops and repopulates the codebook table. |

### `tests/api/test_store.py` (new)

**TestBuildCodebookFromRows**

| Test | Description |
|------|-------------|
| `test_reads_code_suffix_pairs` | Feed `(code, suffix)` rows. Assert CodeBook has exact mapping. |
| `test_preserves_code_assignment` | Output codes match input codes (not re-enumerated). |
| `test_width_calculation` | `ceil(log2(num_codes + 1))` for various sizes. |
| `test_empty_rows` | Returns empty CodeBook with width=0. |

### `tests/api/test_continuations.py` (unchanged)

Continuations still read from `trie_nodes`. Existing tests serve as regression
that the table and range-scan logic are unaffected by the change.

---

## 3. Existing Tests With Wrong Expectations

### `tests/api/test_codebook.py` — rewrite

| Test | Issue |
|------|-------|
| `test_matches_build_codebook_suffixes` | Checks suffix *set*, not code assignments. Rewrite to assert `(code, suffix)` pairs from the codebook table match `build_codebook()` exactly. |
| `test_width_matches` / `test_max_len_matches` | Pass by coincidence (same count → same width). Rewrite to compare against persisted codebook table. |
| `test_order_is_lexicographic` | Asserts lexicographic order, but the loader's DFS is *not* lexicographic. **Remove or change** to assert the order matches `build_codebook()`'s traversal order. |
| `test_deterministic_across_loads` | Conceptually valid. Update to use the new read path (codebook table). |

### `tests/api/test_pair.py` — augment

| Test | Issue |
|------|-------|
| `test_codes_match_encode_segment` | Both sides use the same (currently wrong) codebook, so they agree — false green. After the fix both use the correct codebook; augment with a postings cross-check (covered by new integration tests). |

### `tests/api/test_encode.py` — no change needed

`test_committed_codes_valid` checks codes are within range; structurally fine.
The new round-trip integration tests cover the gap.

### `tests/server/test_app.py` — no existing change needed

`TestSearchHappyPath` uses codes from postings directly, never from `/encode`.
The new HTTP round-trip test fills this gap.

---

## Summary

| Category | File | Action |
|----------|------|--------|
| Integration (new) | `test_encode_search_roundtrip.py` | 4 tests |
| Integration (new) | `test_pair_encode_consistency.py` | 2 tests |
| Integration (add) | `test_app.py` | 1 test |
| Regression (add) | `test_loader.py` | 8 tests |
| Regression (new) | `test_store.py` | 4 tests |
| Regression (keep) | `test_continuations.py` | No change |
| Fix expectations | `test_codebook.py` | Rewrite 4 tests |
| Fix expectations | `test_pair.py` | Augment 1 test |
