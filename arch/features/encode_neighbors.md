# `/encode` Neighbors Enhancement — Spec

> **Status: Implemented.** See `langstats/api/encode.py` (handle_encode,
> EncodeResult, NeighborEntry) and `tests/api/test_encode.py` for the
> implementation and tests. The spec below is the original design sketch.

## Summary

Add a `neighbors` list to each `CommittedCode` and to `BufferState` in the
`/encode` response. For each code emitted by the suffix walk, return its
k nearest codes (by cosine similarity) from the pre-computed
[`neighbors` table](embedding.md#database-schema). This surfaces
distributional similarity alongside the encoding, giving insight into the
user's semantic/syntactic intent as they type.

Continuations are out of scope for this change — they already serve a
different purpose (trie-structural extensions of the buffer).

## Parameters

New optional query parameters on `GET /encode`:

| Param       | Type    | Default | Description |
|-------------|---------|---------|-------------|
| `neighbors` | integer | 5       | Max neighbors per code (0 disables) |
| `min_sim`   | float   | 0.3     | Minimum cosine similarity to include |

Defaults are aggressive: 5 neighbors at a 0.3 threshold keeps the response
compact while surfacing only meaningfully similar codes. Clients that don't
need neighbors can pass `neighbors=0`.

These are query-time filters over pre-computed data in the `neighbors`
table. The table stores up to `--embed-neighbors` (default 10) per code
at load time, so the query-time `neighbors` cap must be <=
`--embed-neighbors`. The `min_sim` filter is applied at query time via a
`WHERE similarity >= ?` clause — no recomputation needed.

## Response Changes

### `CommittedCode` — add `neighbors`

```json
{
  "code": 12,
  "suffix": "th",
  "offset": 0,
  "length": 2,
  "neighbors": [
    {"code": 8, "suffix": "wh", "similarity": 0.92},
    {"code": 15, "suffix": "sh", "similarity": 0.87}
  ]
}
```

### `BufferState` — add `neighbors`

```json
{
  "text": "qu",
  "code": 44,
  "offset": 4,
  "neighbors": [
    {"code": 31, "suffix": "gu", "similarity": 0.81}
  ]
}
```

When `code` is `UNKNOWN_CODE` (0), `neighbors` is an empty list.

When the embedding feature has not been loaded (no `neighbors` table rows
for this dataset), `neighbors` is an empty list for all codes. No error —
the field degrades gracefully.

## SQL

A single batch query per encode request, not per code:

```sql
SELECT code, neighbor, similarity
  FROM neighbors
 WHERE dataset_id = :dataset_id
   AND code IN (:code1, :code2, ..., :codeN)
   AND similarity >= :min_sim
 ORDER BY code, similarity DESC;
```

Post-query, group by `code` and truncate to `neighbors` per group. The
`suffix` for each neighbor is resolved from the in-memory codebook via
`codebook.code_to_suffix[neighbor]` — O(1) dict lookup, no additional
query.

The set of codes to query is the union of all committed codes plus the
buffer code (if non-zero). This is typically < 20 codes per request, so
the `IN` clause is small.

## Implementation

### `encode.py` — `handle_encode`

After the suffix walk, collect all distinct non-zero codes from
`committed` + `buffer`. Run the batch query. Build a
`dict[int, list[NeighborEntry]]` grouped by code. Attach to each
`CommittedCode` and `BufferState`.

### `walk.py` — no changes

The suffix walk is purely about codebook matching. Neighbor resolution
is a post-walk concern owned by `encode.py`.

### `server/app.py` — serialisation

Extend the committed/buffer JSON serialisation to include the `neighbors`
list. Read `neighbors` and `min_sim` from `request.args`.

### Data flow

```
request  →  parse neighbors, min_sim from query params
         →  suffix_walk (unchanged)
         →  collect code set from committed + buffer
         →  batch query neighbors table
         →  group + truncate + resolve suffixes from codebook
         →  attach to CommittedCode / BufferState
         →  serialise
```

## Test Plan

Tests are split across three levels: handler unit tests (with a stub
`Dataset`), handler integration tests (with `SqliteStore`-backed
`Dataset`), and HTTP integration tests (via Flask test client).

### `tests/api/test_encode.py` (REVISED)

Existing tests exercise the suffix walk and encode behaviour. The
`_setup` helper changes to return a `Dataset` per the
[Dataset class sketch](dataset_class.md). Existing assertions remain
valid — they test `committed`, `buffer`, and `continuations`, which are
unchanged. New tests cover the `neighbors` field.

#### TestEncodeNeighbors (NEW — stub Dataset)

Uses a `Dataset` with an injected `neighbors_fn` that returns a fixed
dict, so tests are independent of embeddings and the database.

| Method | Asserts |
|---|---|
| `test_committed_has_neighbors_key` | Every committed code dict has a `neighbors` list |
| `test_buffer_has_neighbors_key` | Buffer (when non-null) has a `neighbors` list |
| `test_neighbors_match_injected_data` | Committed code's neighbors match the stub return |
| `test_unknown_code_has_empty_neighbors` | `UNKNOWN_CODE` committed entries have `neighbors: []` |
| `test_neighbors_zero_disables` | With `neighbors_k=0`, all `neighbors` lists are empty |
| `test_neighbors_have_suffix` | Each neighbor entry has a `suffix` resolved from codebook |
| `test_neighbors_have_similarity` | Each neighbor entry has a float `similarity` |

#### TestEncodeNeighborsGraceful (NEW — stub Dataset, empty neighbors)

| Method | Asserts |
|---|---|
| `test_no_embeddings_returns_empty` | `neighbors_fn` returning `{}` produces empty lists — no error |
| `test_buffer_unknown_code_empty` | Buffer with `UNKNOWN_CODE` has `neighbors: []` |

#### TestEncodeNeighborsIntegration (NEW — SqliteStore Dataset)

End-to-end with a loaded database (no embeddings loaded). Verifies
graceful degradation against real SQL.

| Method | Asserts |
|---|---|
| `test_empty_neighbors_without_embedding_feature` | All `neighbors` lists are `[]` when no embedding data exists |

### `tests/server/test_app.py` (EXTENDED)

HTTP-level integration tests for the new query parameters. Uses the
existing `client` fixture (no embeddings loaded — graceful degradation).

#### TestEncodeNeighborsHTTP (NEW)

| Method | Asserts |
|---|---|
| `test_default_response_has_neighbors` | `committed[*].neighbors` and `buffer.neighbors` keys present in 200 response |
| `test_neighbors_param_zero` | `?neighbors=0` produces empty `neighbors` lists |
| `test_neighbors_param_custom` | `?neighbors=3&min_sim=0.5` accepted without error |
| `test_neighbors_are_lists` | Each `neighbors` value is a list (may be empty) |

### Existing tests that need revision

| Test | Change |
|---|---|
| `TestEncodingValid.test_codes_in_codebook_or_unknown` | Currently indexes `seg["codes"]` as flat ints — must adapt to structured objects once `/pair` enrichment also lands; no change needed for `/encode` neighbors (neighbors is a new field, not a change to existing fields) |
| `TestEncodeEndToEnd.*` | Call signature changes from `handle_encode(text, cb, get_cont, dataset_id=)` to `handle_encode(text, dataset, ...)` — mechanical update |
| `TestEncodeIncremental.*` | Same signature change |
| `TestEncodeEdgeCases.*` | Same signature change |
| `TestEncodeMultipleDatasets.*` | `_setup_two_datasets` returns `Dataset` instead of tuple |

### Known gaps

1. **Neighbor count truncation.** No test that the response respects the
   `neighbors` param as a cap (vs. the load-time `--embed-neighbors`).
   Requires a database with embeddings loaded — deferred until the
   embedding feature is implemented.

2. **min_sim filtering.** No test that `min_sim` actually filters results,
   for the same reason. The stub tests verify the field passes through;
   the SQL filter is tested at the `SqliteStore` level
   ([dataset_class.md](dataset_class.md#testsqlitestoreneighbors)).

3. **Serialisation fidelity.** No test that `similarity` is serialised as
   a float (not rounded to int). Covered implicitly by the HTTP tests if
   embeddings are loaded, but not with the current test corpus.

## Related Documentation

- [Embedding feature spec](embedding.md) — `neighbors` table schema and
  loader-time population
- [API overview](../api/overview.md) — `/encode` endpoint spec and
  pseudocode
- [OpenAPI spec](../api/openapi.yaml) — `CommittedCode`, `BufferState`
  schema definitions
- [walk.py](../../langstats/api/walk.py) — `CommittedCode`, `BufferState`
  dataclasses
- [encode.py](../../langstats/api/encode.py) — `handle_encode`,
  `EncodeResult`
