# Embedding Feature — Spec

## Summary

A loader feature that trains skip-gram code embeddings and persists the
resulting vectors and k-means cluster assignments to SQLite. Builds on the
existing `train_embeddings` and `CodeEmbedding.cluster` functions in
`langstats.trie.embedding`.

## Motivation

Code embeddings capture distributional similarity: codes that appear in
similar sequential contexts get similar vectors. Clustering these vectors
groups codes by syntactic role (e.g., vowel clusters, consonant clusters,
function-word clusters). Persisting the trained vectors and cluster labels
in the database makes them available to the API without retraining on every
server startup.

The embedding feature depends on code sequences from the encoded corpus.
The index feature already streams `encode_corpus` — the embedding feature
will independently stream it a second time to collect sentences. This keeps
the two features decoupled (no inter-feature data passing), at the cost of
a second corpus pass. The corpus is streamed, so memory cost is constant
regardless.

## CLI Arguments

Registered by `setup(parser)`:

| Flag               | Type  | Default | Description |
|--------------------|-------|---------|-------------|
| `--embed-dim`      | int   | 128     | Embedding dimensionality |
| `--embed-window`   | int   | 5       | Skip-gram context window |
| `--embed-min-count` | int  | 1       | Minimum token frequency |
| `--embed-epochs`   | int   | 5       | Training passes |
| `--embed-clusters` | int   | 32      | Number of k-means clusters |
| `--embed-seed`     | int   | 42      | Random seed for reproducibility |
| `--embed-neighbors` | int  | 10      | k nearest neighbors per code |
| `--embed-sim-threshold` | float | 0.0 | Minimum cosine similarity to persist |
| `--no-embed`       | flag  | off     | Skip embedding training entirely |

All flags are prefixed `--embed-` to avoid collision with other features.

## Database Schema

```sql
CREATE TABLE IF NOT EXISTS embeddings (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    vector      BLOB NOT NULL,        -- float32 array, dim * 4 bytes
    PRIMARY KEY (dataset_id, code)
);

CREATE TABLE IF NOT EXISTS clusters (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    cluster_id  INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, code)
);

CREATE INDEX IF NOT EXISTS ix_clusters_cluster
    ON clusters(dataset_id, cluster_id);

CREATE TABLE IF NOT EXISTS neighbors (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    neighbor    INTEGER NOT NULL,
    similarity  REAL NOT NULL,          -- cosine similarity
    PRIMARY KEY (dataset_id, code, neighbor)
);
```

### Storage format

Embedding vectors are stored as raw `float32` blobs (`vector.tobytes()`).
This avoids JSON overhead and allows direct reconstruction via
`np.frombuffer(blob, dtype=np.float32)`. Each blob is `dim * 4` bytes
(512 bytes at the default dim=128).

Only codes with nonzero embeddings are persisted (codes that never appeared
in training produce zero vectors and are excluded). This keeps the table
sparse for large codebooks where many codes are below `min_count`.

## Feature Implementation

```
langstats/api/features/embedding.py
```

### `setup(parser)`

Registers the CLI arguments listed above.

### `schema()`

Returns the DDL for `embeddings`, `clusters`, and `neighbors` tables.

### `reload(con, dataset_id)`

```sql
DELETE FROM embeddings WHERE dataset_id = ?;
DELETE FROM clusters WHERE dataset_id = ?;
DELETE FROM neighbors WHERE dataset_id = ?;
```

### `load(con, dataset_id, codebook, corpus, args)`

```
if args is not None and args.no_embed:
    return

# 1. Collect code sequences
sentences = []
for _, content, _, _, codes in encode_corpus(corpus, codebook):
    if content and codes:
        sentences.append(codes)

# 2. Train embeddings
embedding = train_embeddings(
    sentences,
    vocab_size=1 << codebook.width,
    dim=args.embed_dim,
    window=args.embed_window,
    min_count=args.embed_min_count,
    epochs=args.embed_epochs,
    seed=args.embed_seed,
)

# 3. Persist nonzero vectors
norms = np.linalg.norm(embedding.vectors, axis=1)
active = np.where(norms > 0)[0]
con.executemany(
    "INSERT INTO embeddings (dataset_id, code, vector) VALUES (?, ?, ?)",
    [(dataset_id, int(code), embedding.vectors[code].tobytes())
     for code in active],
)

# 4. Cluster and persist labels
labels = embedding.cluster(k=args.embed_clusters)
con.executemany(
    "INSERT INTO clusters (dataset_id, code, cluster_id) VALUES (?, ?, ?)",
    [(dataset_id, code, cluster_id)
     for code, cluster_id in labels.items()],
)

# 5. Compute and persist nearest neighbors
k_neighbors = args.embed_neighbors
sim_threshold = args.embed_sim_threshold
for code in active:
    pairs = embedding.nearest(int(code), k=k_neighbors)
    con.executemany(
        "INSERT INTO neighbors (dataset_id, code, neighbor, similarity)"
        " VALUES (?, ?, ?, ?)",
        [(dataset_id, int(code), neighbor, sim)
         for neighbor, sim in pairs
         if sim >= sim_threshold],
    )
```

### Default args handling

When `load` is called from tests (where `args` is `None`), use defaults:

```python
dim = getattr(args, "embed_dim", 128) if args else 128
```

Or define a helper that extracts embedding params from args with fallbacks.

## Registration

```python
# langstats/api/features/__init__.py
from langstats.api.features.index import IndexFeature
from langstats.api.features.embedding import EmbeddingFeature

FEATURES = [
    IndexFeature(),
    EmbeddingFeature(),
]
```

Order matters: index runs first, but the embedding feature is independent
(it streams `encode_corpus` itself rather than reading from the `segments`
table).

## Test Plan

```
tests/api/features/test_embedding.py
```

### TestEmbeddingLoad

| Method | Asserts |
|---|---|
| `test_embeddings_populated` | `embeddings` table has rows after load |
| `test_vector_length_matches_dim` | Each blob is `dim * 4` bytes |
| `test_only_active_codes_persisted` | All persisted codes have nonzero vectors |
| `test_codes_subset_of_codebook` | All codes in `embeddings` exist in `codebook` |
| `test_clusters_populated` | `clusters` table has rows after load |
| `test_cluster_codes_match_embedding_codes` | Same code set in both tables |
| `test_cluster_ids_bounded` | All cluster IDs in `[0, k)` |
| `test_neighbors_populated` | `neighbors` table has rows after load |
| `test_neighbor_similarity_descending` | Per-code neighbors ordered by similarity |
| `test_neighbor_codes_in_codebook` | Both `code` and `neighbor` exist in `codebook` |
| `test_neighbor_similarity_above_threshold` | All rows meet the threshold |
| `test_neighbor_count_bounded` | At most k neighbors per code |
| `test_zero_neighbors_skips` | `--embed-neighbors 0` produces empty `neighbors` table |
| `test_deterministic` | Two loads with same seed produce identical vectors, labels, and neighbors |

### TestEmbeddingReload

| Method | Asserts |
|---|---|
| `test_reload_clears_embeddings` | Table empty after `reload()` |
| `test_reload_clears_clusters` | Table empty after `reload()` |
| `test_reload_clears_neighbors` | Table empty after `reload()` |
| `test_reload_preserves_other_dataset` | Second dataset survives |

### TestEmbeddingSkip

| Method | Asserts |
|---|---|
| `test_no_embed_flag_skips` | With `--no-embed`, both tables remain empty |

### TestEmbeddingSetup

| Method | Asserts |
|---|---|
| `test_registers_arguments` | Parser has all `--embed-*` flags after `setup()` |
| `test_defaults` | Parsed empty args have expected defaults |

## Complexity

| Pass | Time | Notes |
|------|------|-------|
| Corpus streaming | O(S) | S = total tokens across all segments |
| Training (Word2Vec) | O(S · d · w · E) | d = dim, w = window, E = epochs |
| Persist vectors | O(n · d) | n = active codes |
| K-means clustering | O(n · k · d · I) | I = iterations (typically ~20) |
| Nearest neighbors | **O(n² · d)** | n cosine scans of length n·d |
| Persist neighbors | O(n · k_n) | k_n = neighbors per code |

The neighbors pass dominates for large n. Each call to `embedding.nearest`
computes cosine similarity against all n active codes — O(n · d) per code,
O(n² · d) total. At the default d=128:

- n = 2,000 (typical pruned codebook): ~500M FLOPs — subsecond
- n = 10,000: ~13G FLOPs — a few seconds
- n = 50,000+: ~320G FLOPs — minutes, and memory for the n×n similarity
  matrix becomes significant

The current `nearest()` implementation recomputes norms and similarities
from scratch on each call. A batch implementation that precomputes the
normalised matrix and uses `argpartition` per row would reduce constant
factors but not the O(n²·d) scaling.

### CLI gates

The `--no-embed` flag already gates all embedding work. No additional gate
is needed for the neighbors pass specifically — the pass is fast relative to
training for any codebook size where training is feasible. If n is large
enough that O(n²·d) becomes a bottleneck, training itself (O(S·d·w·E)) is
already the dominant cost. The `--embed-neighbors 0` value can serve as an
implicit skip for the neighbors pass without adding another flag.

## Design Decisions

1. **Second corpus pass.** The embedding feature re-streams `encode_corpus`
   rather than reading code sequences from the index feature's `postings`
   table. Postings store unordered code sets per segment, not ordered
   sequences — skip-gram training requires the original token order.
   Re-streaming is cheap (corpus is streamed, not materialised).

2. **Blob storage for vectors.** JSON or CSV encoding would be simpler to
   inspect but 3-4x larger and slower to deserialise. Raw float32 blobs
   are compact and reconstruct with a single `np.frombuffer` call.

3. **Sparse persistence.** Only codes with nonzero embeddings are stored.
   For pruned codebooks this is typically all codes, but for large unpruned
   codebooks with aggressive `min_count`, many codes may have zero vectors.

4. **`--no-embed` flag.** Training is the slowest part of the loader by a
   large margin (gensim Word2Vec over the full corpus). Making it optional
   lets users skip it when they only need the inverted index.

5. **`args` fallback.** Tests call `load_dataset` without CLI args. The
   feature must handle `args=None` gracefully by using defaults. This is
   consistent with the index feature (which ignores args entirely).
