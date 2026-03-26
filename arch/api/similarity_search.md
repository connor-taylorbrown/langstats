# Similarity Search for `/search`

## Summary

Replace strict AND intersection with similarity-scored search. Query codes are
expanded to include their embedding neighbors, and results are scored by the sum
of similarities. Exact matches score highest (similarity = 1.0 per code); fuzzy
matches score lower but still surface. Results are returned in descending score
order.

## Motivation

Strict AND requires every query code to appear verbatim in a segment. This is
fragile: a user searching for `"th"` + `"cat"` will miss segments containing
`"the"` (a neighbor of `"th"`) because the exact code wasn't present. Expanding
queries through the neighbor graph turns search into a soft retrieval step where
exact matches dominate but near-misses are still reachable.

## Scoring model

For a segment `s` and query codes `Q = {q_1, ..., q_n}`:

```
score(s) = sum over q_i in Q of max(sim(q_i, c) for c in codes(s) if sim(q_i, c) >= min_sim)
```

Where `sim(q, c)` is:
- **1.0** if `q == c` (exact match — the code is posted in the segment)
- **cosine similarity** from the `neighbors` table if `c` is a neighbor of `q`
- **0.0** otherwise (no contribution)

Each query code contributes at most once per segment (its best-matching code in
that segment). This means:

- A segment matching all `n` query codes exactly scores `n.0` (maximum)
- A segment matching `n-1` exactly and one via a 0.8-similarity neighbor scores
  `n - 1 + 0.8`
- A segment matching only one query code via a 0.5-similarity neighbor scores
  `0.5` (minimum non-zero)

The previous AND semantics is the special case where `min_sim = 1.0` (only exact
matches contribute) and results are filtered to `score == n`.

## Parameters

| Param   | Type   | Default | Description                                          |
|---------|--------|---------|------------------------------------------------------|
| codes   | string | req.    | Comma-separated query codes                          |
| min_sim | float  | 1.0     | Minimum similarity for neighbor expansion (1.0 = AND)|
| limit   | int    | 50      | Max results                                          |
| offset  | int    | 0       | Pagination offset                                    |

**Backwards compatibility:** `min_sim` defaults to `1.0`, which produces exact
AND behavior identical to the current implementation. Callers must explicitly
lower `min_sim` to enable fuzzy matching.

## Database query

The implementation expands query codes to a `(code, similarity)` set in Python,
then joins against `postings` in a single query.

### Step 1: Expand query codes

```python
def _expand_codes(con, dataset_id, codes, *, min_sim):
    """Return {code: {segment_code: similarity}} for each query code."""
    expanded = {}
    for q in codes:
        expanded[q] = {q: 1.0}  # exact match always included

    if min_sim < 1.0:
        placeholders = ",".join("?" for _ in codes)
        rows = con.execute(
            "SELECT code, neighbor, similarity FROM neighbors"
            f" WHERE dataset_id=? AND code IN ({placeholders})"
            " AND similarity >= ?",
            (dataset_id, *codes, min_sim),
        ).fetchall()
        for code, neighbor, sim in rows:
            expanded[code][neighbor] = sim

    return expanded
```

### Step 2: Score segments

Collect all candidate codes (union of all expanded sets), find segments
containing any of them, then score in Python:

```python
def _score_segments(con, dataset_id, expanded, *, limit, offset):
    # All codes that could contribute to a match
    all_codes = set()
    for code_map in expanded.values():
        all_codes.update(code_map.keys())

    if not all_codes:
        return 0, []

    placeholders = ",".join("?" for _ in all_codes)

    # Fetch segment_id -> set of matching codes
    rows = con.execute(
        "SELECT segment_id, code FROM postings"
        " WHERE dataset_id=? AND code IN ({})".format(placeholders),
        (dataset_id, *all_codes),
    ).fetchall()

    # Build segment_id -> set of posted codes
    seg_codes = {}
    for seg_id, code in rows:
        seg_codes.setdefault(seg_id, set()).add(code)

    # Score each segment
    scored = []
    for seg_id, posted in seg_codes.items():
        score = 0.0
        for q, code_map in expanded.items():
            best = max(
                (code_map[c] for c in posted if c in code_map),
                default=0.0,
            )
            score += best
        if score > 0:
            scored.append((seg_id, score))

    scored.sort(key=lambda x: (-x[1], x[0]))
    total = len(scored)
    page = scored[offset:offset + limit]
    return total, page
```

### Step 3: Fetch content and return

```python
def handle_search(con, dataset_id, *, codes, min_sim=1.0, limit=50, offset=0):
    if not codes:
        return {"total": 0, "segments": []}

    expanded = _expand_codes(con, dataset_id, codes, min_sim=min_sim)
    total, page = _score_segments(con, dataset_id, expanded, limit=limit, offset=offset)

    if not page:
        return {"total": total, "segments": []}

    seg_ids = [seg_id for seg_id, _ in page]
    score_map = {seg_id: score for seg_id, score in page}

    id_placeholders = ",".join("?" for _ in seg_ids)
    rows = con.execute(
        "SELECT segment_id, line, content FROM segments"
        " WHERE dataset_id=? AND segment_id IN ({})".format(id_placeholders),
        (dataset_id, *seg_ids),
    ).fetchall()

    content_map = {r[0]: (r[1], r[2]) for r in rows}

    segments = [
        {
            "segment_id": seg_id,
            "line": content_map[seg_id][0],
            "content": content_map[seg_id][1],
            "score": round(score_map[seg_id], 4),
        }
        for seg_id in seg_ids
        if seg_id in content_map
    ]

    return {"total": total, "segments": segments}
```

## Response changes

Each segment gains a `score` field. Results are ordered by descending score,
then ascending `segment_id` for ties.

```json
{
  "total": 42,
  "segments": [
    {"segment_id": 801, "line": 12, "content": "the cat sat", "score": 2.0},
    {"segment_id": 930, "line": 301, "content": "the question", "score": 1.82}
  ]
}
```

## `app.py` changes

Read `min_sim` from `request.args` and pass to `handle_search`:

```python
min_sim = request.args.get("min_sim", 1.0, type=float)
result = handle_search(
    con, ds.dataset_id, codes=codes,
    min_sim=min_sim, limit=limit, offset=offset,
)
```

## OpenAPI changes

Add `min_sim` parameter to `/search` and `score` field to `SearchHit`:

```yaml
# Under /search parameters:
- name: min_sim
  in: query
  required: false
  schema:
    type: number
    format: float
    default: 1.0
  description: >
    Minimum cosine similarity for neighbor expansion.
    1.0 = strict AND (default). Lower values enable fuzzy matching.

# SearchHit gains:
score:
  type: number
  format: float
  description: Sum of best similarities for each query code
```

## Test plan

### `tests/api/test_search.py`

**TestSimilaritySearch (new)**

| Test                               | Validates                                                     |
|------------------------------------|---------------------------------------------------------------|
| `test_default_min_sim_is_and`      | `min_sim=1.0` (default) matches only segments with all codes  |
| `test_fuzzy_returns_more_results`  | `min_sim=0.3` returns >= results of `min_sim=1.0`             |
| `test_score_descending_order`      | Results sorted by `score` descending                          |
| `test_exact_match_scores_n`        | Segment with all exact codes scores `len(codes)`              |
| `test_score_field_present`         | Each segment has a float `score` field                        |
| `test_neighbor_contributes_score`  | Segment with neighbor match has `0 < score < n`               |
| `test_no_embeddings_same_as_and`   | Without embeddings, fuzzy search degrades to AND              |

**TestSimilarityPagination (new)**

| Test                               | Validates                                                     |
|------------------------------------|---------------------------------------------------------------|
| `test_total_reflects_all_matches`  | `total` counts all scored segments, not just the page          |
| `test_offset_skips_top_results`    | `offset=1` skips the highest-scoring result                   |

### `tests/server/test_app.py`

**TestSearchSimilarityHTTP (new)**

| Test                               | Validates                                                     |
|------------------------------------|---------------------------------------------------------------|
| `test_default_is_and_behavior`     | Without `min_sim`, response matches current AND behavior       |
| `test_min_sim_param_accepted`      | `?min_sim=0.5` returns 200                                    |
| `test_score_in_response`           | JSON response segments have `score` field                     |

### Existing tests

All existing `TestSearch*` classes should pass without modification because the
default `min_sim=1.0` preserves AND semantics. The only change is that response
segments gain a `score` field (always `== len(codes)` for exact AND matches),
which existing assertions don't check.

## Performance notes

The expansion step adds one query to the `neighbors` table (already indexed by
`(dataset_id, code)`). The postings query widens to include neighbor codes, but
the additional codes are bounded by `k * len(codes)` where `k` is the neighbor
count per code (default 5). For a typical 2-3 code query, this means ~15 extra
codes in the `IN` clause — negligible.

Scoring is done in Python over the candidate set. For large candidate sets this
could be slow, but the postings index naturally limits candidates to segments
containing at least one relevant code. If performance becomes an issue, the
scoring could move to a SQL window function or a precomputed score table.
