# Trie Persistence — Relational vs. Document

## Motivation

Continuations should not be limited to one character ahead. The pruned trie
contains the complete set of valid suffixes reachable from any node. Given
the buffer `"qu"`, the trie can answer "what can come next?" at arbitrary
depth — `"que"`, `"ques"`, `"quest"`, `"questi"`, … — via a subtree
traversal from the node reached by `lookup("qu")`. This is O(m + k) where
m is the buffer length (to reach the node) and k is the subtree size.

The previous design derived the codebook in the loader and stored it flat.
Continuations required either a linear scan or a pre-built children map —
neither of which preserved the trie's depth. The revised design persists
the trie itself for continuations, and separately persists the codebook
produced by the loader so that runtime endpoints use the same code
assignments that back the `postings` table.

---

## Option A: Relational (materialized path)

```sql
CREATE TABLE trie_nodes (
    dataset_id    INTEGER NOT NULL REFERENCES datasets(id),
    suffix        TEXT NOT NULL,       -- full path from root, e.g. "qu"
    depth         INTEGER NOT NULL,    -- len(suffix), denormalized for range queries
    visit_count   INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, suffix)
);
```

**Why materialized path?** The suffix string *is* the path. A B-tree index
on `(dataset_id, suffix)` is a sorted prefix structure — `WHERE suffix
LIKE 'qu%'` becomes a range scan from `'qu'` to `'qu\xff'`, touching only
the relevant subtree. No recursive CTEs, no closure tables.

### Continuations query

```sql
-- All descendants of the buffer node (full subtree)
SELECT suffix, visit_count
  FROM trie_nodes
 WHERE dataset_id = :dataset_id
   AND suffix > :buffer
   AND suffix < :buffer_upper   -- buffer || X'FF' (exclusive upper bound)
 ORDER BY depth, suffix;
```

Or constrained to immediate children:

```sql
-- Direct children only (one character deeper)
SELECT suffix, visit_count
  FROM trie_nodes
 WHERE dataset_id = :dataset_id
   AND suffix > :buffer
   AND suffix < :buffer_upper
   AND depth = :buffer_depth + 1;
```

### Codebook: persisted by the loader, not derived at startup

Earlier versions of this document claimed that `ORDER BY suffix` produces
the same traversal order as `build_codebook()`'s sorted-children stack
walk, so that codes could be re-derived from `trie_nodes` with a simple
`enumerate`. **This was wrong.** The stack-based DFS in `build_codebook()`
assigns codes to all children of a node inside the `for` loop before
pushing them onto a LIFO stack, so subtrees are explored in reverse sorted
order. The result is a depth-interleaved ordering that diverges from
lexicographic order for any trie deeper than one level. Re-deriving codes
from `ORDER BY suffix` produced a different `suffix_to_code` mapping,
causing `/encode` and `/pair` to return codes that did not match the
`postings` table written by the loader.

The fix: the loader persists its codebook directly.

```sql
CREATE TABLE codebook (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    suffix      TEXT NOT NULL,
    PRIMARY KEY (dataset_id, code)
);
```

At startup the runtime reads the authoritative mapping in O(n):

```python
rows = db.query(
    "SELECT code, suffix FROM codebook"
    " WHERE dataset_id = ? ORDER BY code", dataset_id
)

code_to_suffix = {}
suffix_to_code = {}
for code, suffix in rows:
    code_to_suffix[code] = suffix
    suffix_to_code[suffix] = code
```

The `trie_nodes` table is **not** used for codebook derivation. It remains
the backing store for continuations, served by range scans on the B-tree
index with an LRU cache in front:

```python
# Per-request (LRU-cached): all suffixes extending the buffer
rows = db.query(
    "SELECT suffix FROM trie_nodes"
    " WHERE dataset_id = ? AND suffix > ? AND suffix < ? || X'FF'"
    " ORDER BY suffix",
    dataset_id, buffer, buffer
)
continuations = [
    Continuation(code=suffix_to_code[s], suffix=s)
    for (s,) in rows
]
```

Common (short) prefixes populate the cache immediately and stay resident.
Rare (deep) prefixes have small subtrees and are cheap range scans when
evicted. The Zipf distribution of prefix frequencies means a modest cache
size covers the vast majority of lookups.

### Strengths

- **Queryable at rest.** Ad-hoc SQL against the trie without loading it
  into memory — useful for diagnostics, data exploration, cross-dataset
  joins.
- **Partial load.** Can load a subtree (e.g. all suffixes starting with
  a given prefix) without reading the whole trie.
- **Atomic updates.** Standard transactional semantics — a loader can
  replace a dataset's trie within a single transaction.
- **Schema enforcement.** The `visit_count` column, depth, foreign keys
  are all validated by the database.

### Weaknesses

- **Row count.** A pruned trie with 10k nodes = 10k rows. Modest, but
  larger than a single serialized blob.
- **No native tree awareness.** The DB doesn't "know" this is a tree.
  But the materialized-path approach sidesteps this — the B-tree index
  over suffix strings *is* a trie, and range scans *are* subtree
  traversals. No recursive CTEs needed.

---

## Option B: Document (serialized blob)

```sql
CREATE TABLE trie_blobs (
    dataset_id  INTEGER PRIMARY KEY REFERENCES datasets(id),
    format      TEXT NOT NULL,       -- 'json' | 'msgpack'
    blob        BLOB NOT NULL
);
```

The trie is serialized as a nested structure and stored as a single blob.
On startup, deserialize → derive codebook.

### Serialization format

```json
{
  "v": 1,
  "c": {
    "t": {"v": 820, "c": {
      "h": {"v": 415, "c": {
        "e": {"v": 200, "c": {}}
      }}
    }},
    "q": {"v": 50, "c": {
      "u": {"v": 48, "c": {
        "e": {"v": 30, "c": {}},
        "i": {"v": 18, "c": {}}
      }}
    }}
  }
}
```

(`"v"` = visit_count, `"c"` = children.)

### Continuations

Entirely in-memory via `trie.lookup(buffer).children` — recursive descent
through the subtree. No query at all.

### Strengths

- **Zero impedance mismatch.** The serialized form mirrors the in-memory
  structure exactly. Deserialize and go.
- **Single read.** One blob fetch loads the entire trie. No row assembly.
- **Compact.** msgpack of a 10k-node trie is typically smaller than 10k
  rows with per-row overhead (index entries, page slack).
- **Native tree ops.** Subtree traversal, depth queries, etc. are all
  pointer chasing in memory — no SQL.

### Weaknesses

- **Opaque at rest.** Cannot query the trie's contents with SQL. Any
  inspection requires deserializing into application code.
- **All-or-nothing load.** Must read the entire blob even if you only
  need one subtree. (For pruned tries this is fine — they're small.)
- **No partial update.** Changing one node means rewriting the entire
  blob. (Irrelevant here since loaders do full rebuilds, but worth
  noting.)
- **Schema-free.** Structural invariants (every child's suffix extends
  its parent's) are enforced only by the serializer, not the DB.

---

## Comparison

| Criterion                | Relational (materialized path)  | Document (blob)               |
|--------------------------|-------------------------------|-------------------------------|
| Codebook derivation      | O(n) — read `codebook` table  | O(n) — enumerate after deser. |
| In-memory trie needed?   | No — range scans + LRU cache  | Yes — must deserialize blob   |
| Continuations            | Range scan (LRU-cached)       | In-memory subtree traversal   |
| Ad-hoc queryability      | Full SQL                      | None (opaque blob)            |
| Storage efficiency       | ~10k rows + indexes           | Single compact blob           |
| Partial subtree load     | Yes (range query)             | No (all or nothing)           |
| Loader complexity        | INSERT per node               | Serialize + single INSERT     |
| Cross-dataset joins      | Natural                       | Requires deserialize          |
| Schema integrity         | DB-enforced                   | Application-enforced          |

---

## Recommendation

**Use the relational model.** Rationale:

1. **Codebook and trie serve distinct roles.** The `codebook` table stores
   the authoritative code↔suffix mapping written by the loader; the
   `trie_nodes` table backs continuation range scans. Both are small
   (1k–50k rows), and the loader writes both in a single transaction.
2. **No in-memory trie.** Continuations are range scans on the B-tree
   index — the index *is* the trie. An LRU cache in front amortises
   common-path lookups: short prefixes (large subtrees, high frequency)
   stay resident; rare deep prefixes (small subtrees) are cheap scans
   when evicted. The cache converges to near-complete by construction
   under Zipf-distributed prefix access.
3. **Diagnostic access.** Being able to `SELECT suffix, visit_count FROM
   trie_nodes WHERE dataset_id = 3 AND suffix LIKE 'th%'` is valuable
   during development and for ad-hoc analysis.
4. **Pruned tries are small.** A typical pruned trie has 1k–50k nodes.
   The row overhead is negligible. Codebook derivation is O(n).
5. **Consistency with the rest of the schema.** The codebook, postings, and
   segments tables are all relational. Mixing in a blob column for the trie
   alone adds conceptual weight without a compelling performance reason.

The document model would be preferable if the trie needed to be held in
memory for other reasons (e.g. mutable online updates) — but with a
read-only API backed by indexed range scans, there is no reason to
reconstruct the tree at all.
