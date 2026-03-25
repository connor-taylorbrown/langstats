# `/pair` Code Enrichment — Spec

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
