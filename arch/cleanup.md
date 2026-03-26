# Post-Implementation Cleanup

Items identified after the feature system completion (embedding feature, Dataset
abstraction, /encode neighbors, /pair code enrichment).

---

## Dead code

### `lru_continuations` in `store.py`

The `lru_continuations` decorator and its associated logic are unused. Caching
moved to `CachedDataset`, which wraps continuations in an LRU cache internally.
The decorator remains only because `tests/api/test_continuations.py::TestContinuationDecorator`
exercises it.

**Action:** Remove `lru_continuations` from `store.py` and delete
`TestContinuationDecorator` from `test_continuations.py`. Update
`arch/test_overview.md` accordingly.

---

## Spec staleness

### `arch/features/dataset_class.md`

References the pre-implementation signature `handle_encode(text, codebook,
get_continuations, *, dataset_id)` and notes a thread-safety gap. The handler
signatures have changed and `CachedDataset` is now the caching layer. The
thread-safety concern (single `sqlite3.Connection` shared across requests)
remains valid but is an `app.py` concern, not a Dataset concern.

**Action:** Update or archive this spec to reflect implemented signatures. Keep
the thread-safety note but relocate it to a deployment/app-level section.

### `arch/features/encode_neighbors.md` / `pair_enrichment.md`

These describe planned work that is now implemented. They may reference outdated
pseudocode or signatures.

**Action:** Review each spec and either update to reflect the final
implementation or mark as "implemented — see source" with a pointer to the
relevant module.

---

## Thread safety

`server/app.py` shares a single `sqlite3.Connection` across all Flask request
threads (`check_same_thread=False`). SQLite's default threading mode
(`serialized`) makes this safe for reads, but concurrent writes or long-running
transactions could block. The current API is read-only, so this is not an
immediate issue, but should be documented as a known limitation.

**Action:** Add a note to `app.py` or the deployment section of `README.md`.

---

## Test coverage gaps

### Embedding feature with real corpus

`TestEmbeddingLoad` in `tests/api/features/test_embedding.py` uses a 3-line
test corpus. The embedding quality is not validated beyond structural checks
(vector length, cluster bounds, neighbor ordering). This is intentional — the
underlying `train_embeddings` is tested in `tests/trie/test_embedding.py` with
similarity assertions — but a note in the test file would help future readers.

### `lru_continuations` tests

If `lru_continuations` is removed (see above), `TestContinuationDecorator` tests
should be deleted. The equivalent caching behavior is covered by
`TestCachedDataset` in `test_dataset.py`.
