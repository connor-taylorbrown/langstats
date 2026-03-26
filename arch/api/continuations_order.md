# Continuations Query: ORDER BY Code

**Status:** implemented (codebook-bfs branch, 2026-03-26)

## Summary

Change `SqliteStore.continuations` to order results by codebook code instead of
lexicographic suffix. With BFS code assignment (see `codebook_bfs.md`), ordering
by code returns shorter, more frequent suffixes first — exactly what the UI's
continuation dropdown needs.

## Before

```python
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
```

Continuations returned in lexicographic suffix order. The UI would need
client-side reordering to show useful completions first.

## After

```python
def continuations(self, dataset_id, buffer, suffix_to_code):
    if buffer == "":
        rows = self._con.execute(
            "SELECT t.suffix, c.code"
            " FROM trie_nodes t"
            " JOIN codebook c ON c.dataset_id = t.dataset_id"
            " AND c.suffix = t.suffix"
            " WHERE t.dataset_id = ?"
            " ORDER BY c.code",
            (dataset_id,),
        ).fetchall()
    else:
        rows = self._con.execute(
            "SELECT t.suffix, c.code"
            " FROM trie_nodes t"
            " JOIN codebook c ON c.dataset_id = t.dataset_id"
            " AND c.suffix = t.suffix"
            " WHERE t.dataset_id = ? AND t.suffix > ?"
            " AND t.suffix < ? || X'FF'"
            " ORDER BY c.code",
            (dataset_id, buffer, buffer),
        ).fetchall()
    return [
        Continuation(code=suffix_to_code[r[0]], suffix=r[0])
        for r in rows
    ]
```

The JOIN against `codebook` lets us `ORDER BY c.code`. Since BFS assigns lower
codes to shallower/more frequent suffixes, the first N results are the most
useful continuations. The UI slices `continuations[0:5]` with no reordering.

## Why JOIN instead of sorting in Python

The `suffix_to_code` dict is available in Python, so we could sort after the
query. The JOIN approach is preferred because:

1. The database returns only matching rows — no wasted transfer of rows that
   would be discarded after a LIMIT (future optimisation).
2. A future `LIMIT` clause on the query avoids scanning the full subtree.
3. The codebook table already has `(dataset_id, suffix)` as a unique constraint,
   so the JOIN is index-backed.

## Performance

The JOIN adds a lookup per row against the codebook's unique index. For typical
continuation sets (10-100 rows), this is negligible. For the empty-buffer case
(all trie nodes), the cost is proportional to trie size — same as before, with
one index probe per row.

## Test coverage

| Test | File | Validates |
|------|------|-----------|
| `TestSqliteStoreContinuations::test_ordered_by_code` | `tests/api/test_store.py` | Continuation codes are in ascending order |

Existing continuation tests (`test_subtree_results`, `test_empty_buffer`,
`test_leaf_buffer`) continue to pass — they assert set membership and do not
depend on order.
