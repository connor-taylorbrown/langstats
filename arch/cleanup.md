# Post-Implementation Cleanup

Items identified after the feature system completion (embedding feature, Dataset
abstraction, /encode neighbors, /pair code enrichment).

---

## Dead code — DONE

### `lru_continuations` in `store.py`

Removed. Caching is handled by `CachedDataset`. `TestContinuationDecorator`
deleted from `test_continuations.py`; equivalent caching behavior covered by
`TestCachedDataset` in `test_dataset.py`.

---

## Spec staleness — DONE

### `arch/features/dataset_class.md`

Marked as implemented with a pointer to `langstats/api/dataset.py` and
`langstats/api/store.py`.

### `arch/features/encode_neighbors.md` / `pair_enrichment.md`

Marked as implemented with pointers to the relevant source modules.

---

## Thread safety — DONE

Added inline comment to `server/app.py` documenting the single-connection
threading model and its limitations.

---

## Test coverage notes — DONE

### Embedding feature with real corpus

Added a comment to `tests/api/features/test_embedding.py` explaining that
structural checks are intentional and quality tests live in
`tests/trie/test_embedding.py`.
