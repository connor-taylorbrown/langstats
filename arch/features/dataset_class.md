# Dataset Class — Design Sketch & Test Plan

> **Status: Implemented.** See `langstats/api/dataset.py` (Dataset,
> CachedDataset), `langstats/api/store.py` (SqliteStore), and
> `tests/api/test_dataset.py` / `tests/api/test_store.py` for the
> implementation and tests. The spec below is the original design sketch
> and may not reflect all details of the final implementation (e.g.,
> `segments_fn` was added to Dataset, `lru_continuations` was removed).

## Problem

Data access and caching for request handlers is ad-hoc and inconsistent:

- [`encode.py`](../../langstats/api/encode.py): `setup_dataset` builds a
  codebook and a closure with its own LRU cache, returning a tuple of
  unrelated objects
- [`pair.py`](../../langstats/api/pair.py): builds codebooks on the fly,
  accepts an external `codebooks` dict for caching, queries `segments`
  directly
- [`server/app.py`](../../server/app.py): maintains two independent caches
  (`_cache` for encode, `_pair_codebooks` for pair) that can hold the same
  codebook in separate dict entries

Adding neighbors and cluster lookups
([encode_neighbors.md](encode_neighbors.md),
[pair_enrichment.md](pair_enrichment.md)) would require a third and fourth
cache, or more ad-hoc stitching. The handlers should not care how data is
fetched or whether it is cached.

## Design

### `Dataset` — the handler's view

A handler receives a `Dataset` and calls methods on it. It does not know
whether the results come from SQLite, a cache, or a test fixture.

```python
class Dataset:
    """Read-only view of a single (archive, lang) dataset.

    Constructed with fetch callables that provide the raw data.
    Handlers call the public methods; they never see a connection
    or a dataset_id.
    """

    def __init__(self, dataset_id, *, codebook_fn, continuations_fn,
                 clusters_fn, neighbors_fn):
        self._dataset_id = dataset_id
        self._codebook_fn = codebook_fn
        self._continuations_fn = continuations_fn
        self._clusters_fn = clusters_fn
        self._neighbors_fn = neighbors_fn

    @property
    def dataset_id(self):
        return self._dataset_id

    def codebook(self):
        return self._codebook_fn(self._dataset_id)

    def continuations(self, buffer):
        """Return Continuation list for the given buffer prefix."""
        codebook = self.codebook()
        return self._continuations_fn(
            self._dataset_id, buffer, codebook.suffix_to_code,
        )

    def clusters(self):
        """Return {code: cluster_id} dict."""
        return self._clusters_fn(self._dataset_id)

    def neighbors(self, codes, *, k, min_sim):
        """Return {code: [(neighbor, suffix, similarity), ...]} dict."""
        return self._neighbors_fn(
            self._dataset_id, codes, k=k, min_sim=min_sim,
        )
```

Constructor injection means tests can pass lambdas or stubs for any fetch
function, without touching a database.

### `CachedDataset` — the decorator

Wraps a `Dataset` and memoises results. The codebook and cluster map are
fetched once and held for the instance's lifetime. Continuations use an
LRU cache keyed by buffer prefix. Neighbors are not cached (the query
filters by different `(codes, k, min_sim)` each time).

```python
class CachedDataset(Dataset):
    """Caching decorator for Dataset.

    Shares the same public interface. Handlers don't know
    whether they hold a Dataset or a CachedDataset.
    """

    def __init__(self, inner, *, continuations_maxsize=4096):
        self._inner = inner
        self._codebook_cache = None
        self._clusters_cache = None
        self._continuations_lru = lru_cache(maxsize=continuations_maxsize)(
            self._inner.continuations
        )

    @property
    def dataset_id(self):
        return self._inner.dataset_id

    def codebook(self):
        if self._codebook_cache is None:
            self._codebook_cache = self._inner.codebook()
        return self._codebook_cache

    def continuations(self, buffer):
        return self._continuations_lru(buffer)

    def clusters(self):
        if self._clusters_cache is None:
            self._clusters_cache = self._inner.clusters()
        return self._clusters_cache

    def neighbors(self, codes, *, k, min_sim):
        # Not cached — query params vary per request
        return self._inner.neighbors(codes, k=k, min_sim=min_sim)

    def cache_info(self):
        """Expose LRU stats for monitoring."""
        return self._continuations_lru.cache_info()
```

### `SqliteStore` — the fetch implementation

A single object that provides the four fetch callables from a SQLite
connection. Constructed once at app startup.

```python
class SqliteStore:
    def __init__(self, con):
        self._con = con

    def codebook(self, dataset_id):
        rows = self._con.execute(
            "SELECT code, suffix FROM codebook"
            " WHERE dataset_id=? ORDER BY code",
            (dataset_id,),
        ).fetchall()
        return build_codebook_from_rows(rows)

    def continuations(self, dataset_id, buffer, suffix_to_code):
        if buffer == "":
            rows = self._con.execute(
                "SELECT suffix FROM trie_nodes"
                " WHERE dataset_id=? ORDER BY suffix",
                (dataset_id,),
            ).fetchall()
        else:
            rows = self._con.execute(
                "SELECT suffix FROM trie_nodes"
                " WHERE dataset_id=? AND suffix > ? AND suffix < ? || X'FF'"
                " ORDER BY suffix",
                (dataset_id, buffer, buffer),
            ).fetchall()
        return [
            Continuation(code=suffix_to_code[r[0]], suffix=r[0])
            for r in rows
        ]

    def clusters(self, dataset_id):
        rows = self._con.execute(
            "SELECT code, cluster_id FROM clusters"
            " WHERE dataset_id=?",
            (dataset_id,),
        ).fetchall()
        return {code: cid for code, cid in rows}

    def neighbors(self, dataset_id, codes, *, k, min_sim):
        if not codes:
            return {}
        placeholders = ",".join("?" for _ in codes)
        rows = self._con.execute(
            "SELECT code, neighbor, similarity FROM neighbors"
            f" WHERE dataset_id=? AND code IN ({placeholders})"
            " AND similarity >= ?"
            " ORDER BY code, similarity DESC",
            (dataset_id, *codes, min_sim),
        ).fetchall()
        result = {}
        for code, neighbor, sim in rows:
            bucket = result.setdefault(code, [])
            if len(bucket) < k:
                bucket.append((neighbor, sim))
        return result
```

### Wiring in `app.py`

```python
def create_app():
    ...
    store = SqliteStore(con)
    _datasets = {}   # single cache, replaces _cache + _pair_codebooks

    def get_dataset(dataset, lang):
        key = (dataset, lang)
        if key not in _datasets:
            row = con.execute(
                "SELECT id FROM datasets WHERE archive=? AND lang=?",
                (dataset, lang),
            ).fetchone()
            if row is None:
                return None
            ds = Dataset(
                row[0],
                codebook_fn=store.codebook,
                continuations_fn=store.continuations,
                clusters_fn=store.clusters,
                neighbors_fn=store.neighbors,
            )
            _datasets[key] = CachedDataset(ds, continuations_maxsize=cache_maxsize)
        return _datasets[key]
```

Both `/encode` and `/pair` call `get_dataset` and receive the same
`CachedDataset` instance. The codebook is fetched once, regardless of
which endpoint triggered the first access.

### Revised handler signatures

**`handle_encode`**

```python
def handle_encode(text, dataset, *, neighbors_k=5, min_sim=0.3):
    codebook = dataset.codebook()
    committed, buffer = suffix_walk(text, codebook.suffix_to_code)

    buffer_text = buffer.text if buffer is not None else ""
    continuations = dataset.continuations(buffer_text)

    # Neighbor resolution
    code_set = {c.code for c in committed if c.code != UNKNOWN_CODE}
    if buffer is not None and buffer.code != UNKNOWN_CODE:
        code_set.add(buffer.code)
    neighbor_map = dataset.neighbors(
        list(code_set), k=neighbors_k, min_sim=min_sim,
    ) if code_set else {}

    return EncodeResult(
        committed=committed,
        buffer=buffer,
        continuations=continuations,
        neighbor_map=neighbor_map,
    )
```

**`handle_pair`**

```python
def handle_pair(*, datasets, line):
    """
    Parameters
    ----------
    datasets : dict[str, Dataset]
        {lang: Dataset} for every loaded language in this archive.
    line : int
    """
    result = {}
    for lang, dataset in datasets.items():
        codebook = dataset.codebook()
        cluster_map = dataset.clusters()
        seg_rows = ...  # segments query still needs con
        ...
    return result
```

Note: `handle_pair` still needs a connection for the segments query. This
can be supplied via an additional method on `Dataset` (e.g.,
`dataset.segments(line)`) or by keeping the `con` parameter alongside
the `datasets` dict. The segments query is dataset-scoped and read-only,
so adding it to `Dataset` is natural and consistent.

## File Structure

```
langstats/api/
    dataset.py     — Dataset, CachedDataset
    store.py       — SqliteStore (replaces current build_codebook_from_rows
                     + lru_continuations; those move here or are absorbed)
    encode.py      — handle_encode(text, dataset, ...) — revised signature
    pair.py        — handle_pair(datasets, line) — revised signature
    walk.py        — unchanged
    feature.py     — unchanged
    features/      — unchanged
```

`store.py` currently contains `build_codebook_from_rows`, `Continuation`,
and `lru_continuations`. Under this change:

- `build_codebook_from_rows` stays (used by `SqliteStore.codebook`)
- `Continuation` stays (used by `SqliteStore.continuations` and handlers)
- `lru_continuations` is removed — caching moves to `CachedDataset`

## What This Replaces

| Current | Replacement |
|---|---|
| `encode.setup_dataset` returning `(codebook, get_continuations)` | `get_dataset` returning a `CachedDataset` |
| `app.py._cache` | `app.py._datasets` (single dict) |
| `app.py._pair_codebooks` | Same `_datasets` dict — codebook lives on the Dataset |
| `lru_continuations` decorator | `CachedDataset._continuations_lru` |
| `pair.handle_pair(con, dataset=, line=, codebooks=)` | `pair.handle_pair(datasets=, line=)` |
| `encode.handle_encode(text, codebook, get_cont, dataset_id=)` | `encode.handle_encode(text, dataset, ...)` |

---

## Test Plan

### File structure

```
tests/api/
    test_dataset.py     — Dataset, CachedDataset unit tests
    test_store.py        — SqliteStore tests (expanded from current)
    test_encode.py       — revised to use Dataset
    test_pair.py         — revised to use Dataset
    test_continuations.py — cache behaviour moves to test_dataset.py
```

### `test_dataset.py` (NEW)

#### TestDataset

Tests the base `Dataset` class with injected stub functions.

| Method | Asserts |
|---|---|
| `test_codebook_delegates_to_fn` | `codebook()` calls `codebook_fn` with `dataset_id` |
| `test_continuations_delegates_to_fn` | `continuations(buffer)` calls `continuations_fn` |
| `test_clusters_delegates_to_fn` | `clusters()` calls `clusters_fn` with `dataset_id` |
| `test_neighbors_delegates_to_fn` | `neighbors(codes, k=, min_sim=)` calls `neighbors_fn` |
| `test_dataset_id_exposed` | `dataset.dataset_id` returns the constructor value |

#### TestCachedDataset

Tests the caching decorator.

| Method | Asserts |
|---|---|
| `test_codebook_cached` | Second call returns same object without calling inner |
| `test_clusters_cached` | Second call returns same object without calling inner |
| `test_continuations_lru_hit` | Same buffer returns cached result |
| `test_continuations_lru_miss` | Different buffer calls inner |
| `test_continuations_lru_eviction` | Exceeding maxsize evicts oldest |
| `test_neighbors_not_cached` | Each call delegates to inner |
| `test_cache_info_exposed` | `cache_info()` returns LRU stats |
| `test_shares_codebook_across_calls` | `codebook()` called from both `codebook()` and `continuations()` returns the same instance |

### `test_store.py` (EXPANDED)

Current tests for `build_codebook_from_rows` remain. Add tests for
`SqliteStore` methods.

#### TestSqliteStoreCodebook

| Method | Asserts |
|---|---|
| `test_returns_codebook` | Result is a `CodeBook` with correct suffixes |
| `test_matches_build_codebook` | Same as `build_codebook(trie)` output |

#### TestSqliteStoreContinuations

| Method | Asserts |
|---|---|
| `test_returns_subtree` | Results start with buffer prefix |
| `test_empty_buffer` | Returns all suffixes |
| `test_leaf_buffer` | Returns empty list |

#### TestSqliteStoreClusters

| Method | Asserts |
|---|---|
| `test_returns_dict` | Result is `{int: int}` |
| `test_empty_when_no_embeddings` | Returns `{}` before embedding feature loads |

#### TestSqliteStoreNeighbors

| Method | Asserts |
|---|---|
| `test_returns_grouped_dict` | Result is `{code: [(neighbor, sim), ...]}` |
| `test_respects_min_sim` | No entries below threshold |
| `test_respects_k` | At most k entries per code |
| `test_empty_codes` | Returns `{}` for empty input |
| `test_empty_when_no_embeddings` | Returns `{}` before embedding feature loads |

### `test_encode.py` (REVISED)

The `_setup` helper changes from returning
`(con, dataset_id, codebook, get_continuations)` to returning a `Dataset`
(backed by `SqliteStore` for integration, or stubs for unit tests).

All existing test assertions remain valid — they test the suffix walk and
encode behaviour, which is unchanged. The signature of `handle_encode`
changes, so call sites update.

#### New tests

| Method | Asserts |
|---|---|
| `test_encode_uses_dataset_codebook` | `handle_encode` calls `dataset.codebook()` |

### `test_pair.py` (REVISED)

`handle_pair` no longer receives `con` + `codebooks` dict. Instead it
receives a `{lang: Dataset}` dict. The `_load_both` helper builds Dataset
instances.

All existing test assertions remain valid.

### `test_continuations.py` (REVISED)

The LRU cache behaviour tests (`TestContinuationDecorator`) move to
`test_dataset.py::TestCachedDataset`, since caching is now owned by
`CachedDataset` rather than a standalone decorator.

`TestContinuationsBasic` and `TestContinuationCodes` remain, but exercise
`SqliteStore.continuations` directly (or via `_raw_query` as today).

### Migration summary

| Current location | Destination | Rationale |
|---|---|---|
| `test_continuations.py::TestContinuationDecorator` | `test_dataset.py::TestCachedDataset` | Caching moves from `lru_continuations` to `CachedDataset` |
| `test_encode.py::_setup` | Revised to return `Dataset` | Handler signature changes |
| `test_pair.py::_load_both` | Revised to build `{lang: Dataset}` | Handler signature changes |
| `test_store.py` (current) | Expanded with `SqliteStore` tests | Store absorbs fetch functions |

### Known gaps

1. **Thread safety.** `CachedDataset` is not thread-safe (the codebook/
   cluster caches use bare attribute assignment). Flask's dev server is
   single-threaded, but a production deployment with threads would need
   locks or `threading.local`. Not tested.

2. **Dataset lifetime.** No test for what happens when a `CachedDataset`
   is held across a `--force` reload of the same `(archive, lang)`. The
   server would need to invalidate or rebuild the `_datasets` dict. Not
   in scope — the server is currently restart-on-reload.

3. **`handle_pair` segments query.** The spec notes that `handle_pair`
   still needs a connection for the segments query. If this is added to
   `Dataset` (e.g., `dataset.segments(line)`), it needs its own tests.
   Deferred until implementation.
