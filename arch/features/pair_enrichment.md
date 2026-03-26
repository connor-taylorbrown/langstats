# `/pair` Code Enrichment — Spec

> **Status: Implemented.** See `langstats/api/pair.py` (handle_pair) and
> `tests/api/test_pair.py` for the implementation and tests. The spec
> below is the original design sketch.

## Summary

Replace the flat `codes: [int]` list in each `/pair` segment with a list
of structured objects carrying the code, its suffix length, and its cluster
assignment. This gives the client enough context to render colour-coded
syntactic annotations without additional round-trips.

## Response Changes

### Before

```json
{
  "content": "the quick brown fox",
  "open_punc": "",
  "close_punc": ".\n",
  "codes": [12, 7, 3, 44]
}
```

### After

```json
{
  "content": "the quick brown fox",
  "open_punc": "",
  "close_punc": ".\n",
  "codes": [
    {"code": 12, "length": 2, "cluster": 4},
    {"code": 7,  "length": 2, "cluster": 4},
    {"code": 3,  "length": 1, "cluster": 0},
    {"code": 44, "length": 2, "cluster": 7}
  ]
}
```

| Field     | Type    | Source | Description |
|-----------|---------|--------|-------------|
| `code`    | integer | `encode_segment` output | The codepoint |
| `length`  | integer | `codebook.code_to_suffix[code]` | Suffix length in characters — O(1) dict lookup |
| `cluster` | integer \| null | `clusters` table | Cluster assignment, or `null` if not available |

`cluster` is `null` when:
- The embedding feature was not loaded (`--no-embed`)
- The code has no cluster assignment (e.g., `UNKNOWN_CODE` = 0)

## SQL

Cluster labels are fetched with a single query per dataset, not per
segment or per code:

```sql
SELECT code, cluster_id
  FROM clusters
 WHERE dataset_id = :dataset_id;
```

This returns all cluster assignments for the dataset. Build a
`dict[int, int]` in Python and use it for O(1) lookup per code. The
query runs once per `(dataset_id)` in the request — for a two-language
pair, that's two queries total.

This is preferable to a per-segment `IN` query because:
- The cluster table is small (one row per active code, typically < 5k rows)
- Loading it fully avoids repeated round-trips for segments on the same
  line
- The dict stays useful if the `/pair` handler is later extended to
  batch multiple lines

## Implementation

### `pair.py` — `handle_pair`

In the existing per-dataset loop, after building the codebook, fetch the
cluster map:

```python
cluster_rows = con.execute(
    "SELECT code, cluster_id FROM clusters WHERE dataset_id = ?",
    (dataset_id,),
).fetchall()
cluster_map = {code: cid for code, cid in cluster_rows}
```

Then in the segment-building loop, replace the flat codes list:

```python
codes = encode_segment(content, codebook)
segments.append({
    "content": content,
    "open_punc": open_punc,
    "close_punc": close_punc,
    "codes": [
        {
            "code": c,
            "length": len(codebook.code_to_suffix.get(c, "")),
            "cluster": cluster_map.get(c),
        }
        for c in codes
    ],
})
```

`cluster_map.get(c)` returns `None` (serialised as JSON `null`) for codes
absent from the clusters table.

### `server/app.py` — no changes

The `/pair` route already passes `handle_pair`'s dict straight to
`jsonify`. The response shape change is entirely within the handler.

### Caching

The `cluster_map` could be cached alongside the codebook in
`_pair_codebooks`. This is a minor optimisation — the query is cheap and
runs at most twice per request — but would be natural if a
`DatasetContext` object is introduced later.

## Breaking Change

This is a **breaking change** to the `/pair` response schema. The `codes`
field changes from `array[integer]` to `array[object]`. Clients that
currently index into the codes array by position will need to update to
read `.code` from each object.

## Related Documentation

- [Embedding feature spec](embedding.md) — `clusters` table schema and
  loader-time population
- [API overview](../api/overview.md) — `/pair` endpoint spec, SQL queries,
  pseudocode
- [OpenAPI spec](../api/openapi.yaml) — `PairSegment` schema definition
- [pair.py](../../langstats/api/pair.py) — `handle_pair` implementation
- [encoding.py](../../langstats/trie/encoding.py) — `CodeBook` dataclass
  (`code_to_suffix` dict)

## Test Plan

Tests are split across handler unit tests (with a stub `Dataset`), handler
integration tests (with `SqliteStore`-backed `Dataset`), and HTTP integration
tests (via Flask test client).

### `tests/api/test_pair.py` (REVISED)

The `_load_both` helper changes to return `{lang: Dataset}` dicts per the
[Dataset class sketch](dataset_class.md). The `handle_pair` call signature
changes from `handle_pair(con, dataset=, line=, codebooks=)` to
`handle_pair(datasets=, line=)`.

#### TestPairCodesStructure (NEW — stub Dataset)

Uses a `Dataset` with an injected `clusters_fn` that returns a fixed dict,
so tests are independent of embeddings and the database.

| Method | Asserts |
|---|---|
| `test_codes_are_objects` | Each entry in `seg["codes"]` is a dict, not an int |
| `test_code_objects_have_code_key` | Every code object has an integer `code` field |
| `test_code_objects_have_length_key` | Every code object has an integer `length` field |
| `test_code_objects_have_cluster_key` | Every code object has a `cluster` field (int or None) |
| `test_length_matches_suffix` | `length` equals `len(codebook.code_to_suffix[code])` |
| `test_cluster_matches_injected_data` | `cluster` matches the stub cluster map |
| `test_cluster_null_when_no_embeddings` | With `clusters_fn` returning `{}`, all `cluster` values are `None` |
| `test_unknown_code_cluster_null` | `UNKNOWN_CODE` entries have `cluster: None` |
| `test_code_values_match_flat_encoding` | Extracting `[c["code"] for c in seg["codes"]]` matches `encode_segment` output |

#### TestPairCodesIntegration (NEW — SqliteStore Dataset)

End-to-end with a loaded database (no embeddings loaded). Verifies graceful
degradation against real SQL.

| Method | Asserts |
|---|---|
| `test_codes_are_objects_with_real_db` | Each code entry is a dict with `code`, `length`, `cluster` keys |
| `test_cluster_null_without_embedding_feature` | All `cluster` values are `None` when no embedding data exists |
| `test_code_values_match_encode_segment` | `[c["code"] for c in seg["codes"]]` matches `encode_segment(content, codebook)` |

### `tests/server/test_app.py` (EXTENDED)

HTTP-level integration tests for the enriched response. Uses the existing
`pair_client` fixture (no embeddings loaded — graceful degradation).

#### TestPairCodesHTTP (NEW)

| Method | Asserts |
|---|---|
| `test_codes_are_objects_in_response` | Each `seg["codes"]` entry is a dict in the 200 JSON response |
| `test_code_objects_have_all_keys` | Every code object has `code`, `length`, `cluster` keys |
| `test_cluster_null_without_embeddings` | All `cluster` values are `null` (no embeddings in test corpus) |
| `test_codes_are_lists` | Each segment's `codes` value is a list (may be empty) |

### Existing tests that need revision

| Test | Change |
|---|---|
| `TestEncodingValid.test_codes_in_codebook_or_unknown` | Currently indexes `seg["codes"]` as flat ints — must change to `seg["codes"][i]["code"]` |
| `TestEncodingCorrect.test_codes_match_encode_segment` | Currently compares `seg["codes"] == expected` — must extract `[c["code"] for c in seg["codes"]]` |
| `TestPairHappyPath.test_segments_have_expected_keys` | Currently asserts `isinstance(seg["codes"], list)` — still valid, but add check that elements are dicts |
| `TestBothLanguages.*` | Call signature changes from `handle_pair(con, ...)` to `handle_pair(datasets=, line=)` — mechanical update |
| `TestMissingParams.*` | Same signature change (error handling may move to app.py if handler no longer receives `con`) |
| `TestUnknownArchive.*` | Same signature change |
| `TestSingleLanguage.*` | Same signature change; `_load_both` returns `Dataset` dict |
| `TestNonExistentLine.*` | Same signature change |
| `TestSegmentOrder.*` | Same signature change |
| `TestPunctuationRoundTrip.*` | Same signature change |
| `TestAsymmetricSegmentation.*` | Same signature change |

### Known gaps

1. **Cluster correctness with real embeddings.** No test that `cluster`
   values actually match the `clusters` table, because the test corpus has
   no embeddings loaded. The stub tests verify the field passes through;
   the SQL lookup is tested at the `SqliteStore` level
   ([dataset_class.md](dataset_class.md#testsqlitestoreclusters)).

2. **Length for UNKNOWN_CODE.** `codebook.code_to_suffix.get(0, "")` returns
   `""` → length 0. No explicit test that `UNKNOWN_CODE` produces `length: 0`.
   Covered implicitly by `test_length_matches_suffix` if any segment contains
   an unknown code.

3. **Serialisation fidelity.** No test that `cluster` serialises as JSON
   `null` rather than being omitted. Covered implicitly by the HTTP tests
   (`test_cluster_null_without_embeddings` checks for `None` in parsed JSON).
