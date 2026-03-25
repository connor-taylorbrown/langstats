# `/encode` Neighbors Enhancement — Spec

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
