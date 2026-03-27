# langstats

Multilingual plain-text segmentation and analysis toolkit with a React search UI.

## Quick start

### Prerequisites

- Python 3.11+
- Node.js 20+
- [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`)

### Install dependencies

```bash
uv sync --package langstats --all-extras   # Python (creates .venv/ at root)
npm install                                 # Node (creates node_modules/ at root)
```

### Load a dataset

```bash
cd server

# Quick test: 5 pages only
uv run python -m langstats.api.loader --archive-dir ../data/subs --db ../search.db --cutoff 5

# Full corpus
uv run python -m langstats.api.loader --archive-dir ../data/subs --db ../search.db

# Skip embedding computation (faster, disables fuzzy search)
uv run python -m langstats.api.loader --archive-dir ../data/subs --db ../search.db --no-embed
```

The loader is idempotent — it skips already-loaded (archive, lang) pairs unless `--force` is passed.

### Configure

Copy `.env.example` to `.env` and adjust:

```
DB_PATH=search.db
LRU_CACHE_MAXSIZE=4096
```

| Variable            | Default  | Description                               |
|---------------------|----------|-------------------------------------------|
| `DB_PATH`           | required | Path to the SQLite database               |
| `LRU_CACHE_MAXSIZE` | `4096`   | Max entries in the continuation LRU cache |

### Run

Start the API server and UI dev server in separate terminals:

```bash
# Terminal 1: Flask API
cd server
uv run flask --app app:create_app run

# Terminal 2: React UI
cd ui
npx vite
```

The UI dev server proxies API requests to Flask on port 5000. Open
`http://localhost:5173` in your browser.

## Tests

```bash
# Python
cd server && uv run pytest tests/ -v -W error

# TypeScript
cd ui && npm test

# Type check
cd ui && npx tsc --noEmit

# Lint (both)
cd ui && npm run lint              # eslint
# Python lint runs via pre-commit hook
```

## Structure

```
server/
  langstats/
    segmentation/
      rules.py       — punctuation rule maps (open/close, per script)
      segment.py     — segment(text) -> nonclustered index
    trie/
      nodes.py       — TrieNode, SuffixTrie (LZW-style dictionary)
      counting.py    — build_trie(text, segments) -> SuffixTrie
      pruning.py     — prune(trie, threshold) -> SuffixTrie
      encoding.py    — build_codebook(trie), encode_segment(content, codebook)
      clustering.py  — js_divergence, build_cluster_tree (AHC over transition rows)
      landmark_clustering.py — two-phase landmark clustering for large matrices
      embedding.py       — skip-gram code embeddings (train, nearest, cluster)
    analysis/
      loader.py      — segment_file(path), encode_file(path, codebook) -> DataFrame
      trie_frame.py  — trie_to_frame(trie) -> DataFrame
      corpus.py      — CorpusConfig (archive iterator with paging/cutoff)
      pipeline.py    — build_corpus_trie, encode_corpus, build_transition_matrix
    api/
      loader.py      — orchestrator: CLI, dataset lifecycle, codebook persistence
      feature.py     — Feature ABC (standard interface for loader extensions)
      features/
        index.py     — inverted index feature (segments + postings tables)
        embedding.py — embedding feature (vectors, clusters, neighbors tables)
      dataset.py     — Dataset, CachedDataset (unified data access layer)
      store.py       — SqliteStore (fetch callables), build_codebook_from_rows
      walk.py        — suffix_walk (LZW-style, character-at-a-time)
      encode.py      — handle_encode (suffix walk + neighbor resolution)
  app.py             — Flask REST API
  tests/             — parallel test tree
ui/                  — React search app (Vite + Vitest + MSW)
  src/
    features/
      dataset-select/  — archive/language selector
      encode-input/    — incremental suffix encoding with continuations
      search-results/  — similarity-scored search results
      neighbors/       — neighbor tag display
    app/             — top-level composition
    lib/             — shared utilities (API client)
data/                — test corpus (English, Hebrew, mixed)
data/subs/           — OpenSubtitles parallel corpus archives
arch/                — specs and design docs
```

## Segmentation

`segment(text)` returns a list of `(offset, open_len, close_offset, phrase_len)` tuples — a nonclustered index into the source text. Phrases are delimited by prosodic punctuation (periods, commas, question marks, etc.) with script-aware disambiguation:

- **Latin**: full stop closes only before whitespace/EOF/quotes (not mid-abbreviation)
- **CJK**: ideographic full stop and brackets close unconditionally
- **Hebrew**: geresh/gershayim disambiguated by context (acronym vs. quotation)

## Usage

```python
from langstats.analysis.loader import segment_file

df = segment_file("data/english.txt")
df.head()
```

Columns: `offset`, `open`, `phrase`, `close`. Concatenating `open + phrase + close` reconstructs the original text.

## Trie

`build_trie(text, segments)` constructs an LZW-style suffix trie from segment content spans (excluding open/close punctuation). Each node tracks `visit_count` — how many times the LZW walk passed through it across all segments. The walk resets to root on each dictionary miss, re-consuming the breaking character.

```python
from langstats.segmentation.segment import segment
from langstats.trie.counting import build_trie
from langstats.analysis.trie_frame import trie_to_frame

text = open("data/english.txt").read()
trie = build_trie(text, segment(text))
df = trie_to_frame(trie)
df.head()
```

Columns: `suffix`, `visit_count`. Sorted by visit count descending.

## Pruning

`prune(trie, threshold)` returns a new trie containing only nodes whose marginal probability meets the threshold. For each node, `P(suffix) = node.visit_count / total`, where `total` is the root's visit count (sum of all root children). Nodes below the threshold are removed along with their entire subtree. Since a child's visit count is always <= its parent's, ancestor survival is guaranteed. The original trie is not modified.

```python
from langstats.trie.pruning import prune

pruned = prune(trie, threshold=0.1)
df = trie_to_frame(pruned)
df.head()
```

## Encoding

`build_codebook(trie)` assigns a fixed-width integer code to each node via BFS by descending visit count (code 0 is reserved for unknown characters). Within each depth level, more frequent suffixes receive lower codes, so code order is a meaningful proxy for frequency. The code width is `ceil(log2(num_codes))`, derived from the pruned trie's size. `encode_segment(content, codebook)` walks the trie greedily — on a miss, it emits the code for the longest match and re-consumes the breaking character.

```python
from langstats.trie.encoding import build_codebook, encode_segment

codebook = build_codebook(pruned)
codes = encode_segment("Hello", codebook)
codebook.width        # bits per code
codebook.code_to_suffix  # int -> str mapping
```

`encode_file` and `encode_corpus` provide file-level and corpus-level convenience wrappers:

```python
from langstats.analysis.loader import encode_file
from langstats.analysis.pipeline import encode_corpus

# Single file -> DataFrame with codes column
df = encode_file("data/english.txt", codebook)

# Corpus -> generator of (line, content, open_punc, close_punc, codes) tuples
for line, content, open_punc, close_punc, codes in encode_corpus(corpus, codebook):
    ...
```

## Transition matrix

`build_transition_matrix(config, codebook)` streams encoded segments and counts code-to-code transitions into a `2^width × 2^width` numpy matrix. Transitions do not cross segment boundaries.

```python
from langstats.analysis.pipeline import build_transition_matrix

matrix = build_transition_matrix(config, codebook)
matrix.shape  # (2**codebook.width, 2**codebook.width)
```

## Clustering

`build_cluster_tree(matrix)` performs agglomerative hierarchical clustering over the transition matrix rows using Jensen-Shannon divergence with complete linkage. Rows are additively smoothed and normalised to probability distributions. Codes with no transitions are excluded. Returns a list of `(left, right, distance)` merge triples with non-decreasing distances.

```python
from langstats.trie.clustering import build_cluster_tree

merges = build_cluster_tree(matrix)
for left, right, dist in merges:
    print(f"merge {left} + {right}  (JSD = {dist:.4f})")
```

For large matrices (n > ~10⁴), `cluster_two_phase` avoids the O(n²) pairwise distance matrix by clustering a frequency-weighted landmark sample and assigning remaining codes to the nearest cluster centroid:

```python
from langstats.trie.landmark_clustering import cluster_two_phase

full_labels, merges = cluster_two_phase(
    matrix,
    m=2000,          # landmark sample size
    threshold=0.2,   # JSD cut threshold for flat clusters
    seed=42,         # reproducible sampling
)
# full_labels: {row_index: cluster_id} for every active code
# merges: dendrogram over the landmark subset
```

Landmarks are sampled without replacement with probability proportional to row frequency (total transition count), so high-frequency codes — which have better-estimated distributions — are preferentially included. The landmark subset is clustered with full agglomerative complete linkage via `build_cluster_tree`, then the dendrogram is cut at `threshold` to produce flat clusters. Remaining codes are assigned to the nearest cluster centroid by JSD.

## Embeddings

`train_embeddings` trains skip-gram (word2vec) embeddings on code sequences, producing a `CodeEmbedding` that maps each code to a dense vector. Codes appearing in similar sequential contexts get similar embeddings.

```python
from langstats.trie.embedding import train_embeddings

sentences = [codes for *_, codes in encode_corpus(config, codebook)]
embedding = train_embeddings(
    sentences,
    vocab_size=1 << codebook.width,
    dim=128,        # embedding dimensionality
    window=5,       # context window
    min_count=1,    # minimum token frequency
    epochs=5,       # training passes
    seed=42,        # reproducibility
)

embedding[42]                   # vector for code 42
embedding.nearest(42, k=5)     # 5 most similar codes by cosine similarity
embedding.cluster(k=32)        # k-means clustering in embedding space
```

## Corpus pipeline

`CorpusConfig` streams pages from a zipped parallel corpus archive. `build_corpus_trie` segments each page and accumulates into a single trie.

```python
from langstats.analysis.corpus import CorpusConfig
from langstats.analysis.pipeline import build_corpus_trie
from langstats.analysis.trie_frame import trie_to_frame

config = CorpusConfig(
    archive="data/subs/en-he.txt.zip",
    lang="he",
    page_size=1000,  # lines per page
    cutoff=5,        # stop after 5 pages (omit for full corpus)
)
trie = build_corpus_trie(config)
df = trie_to_frame(trie)
df.head()
```

## REST API

A read-only search API for encoding text against a loaded dataset. The database is populated offline by the loader script; the Flask server serves requests from the pre-built index.

See [arch/api/](arch/api/) for the full architecture sketch, including:

- **[overview.md](arch/api/overview.md)** — endpoint specs, database schema, SQL queries, pseudocode, and test plan
- **[openapi.yaml](arch/api/openapi.yaml)** — OpenAPI 3.1.0 spec

When adding or modifying an endpoint, update both files. The handler modules under `server/langstats/api/` (`encode.py`, `search.py`, `pair.py`) are the source of truth for response shapes — match the spec to what they return.

### GET /datasets

Returns all loaded archive/language pairs. Use this to discover which `dataset` and `lang` values are available for other endpoints.

**Parameters:** None.

**Example:**

```
GET /datasets
```

```json
{
  "datasets": [
    {"archive": "en-he.txt", "lang": "en"},
    {"archive": "en-he.txt", "lang": "he"}
  ]
}
```

Results are ordered by `(archive, lang)`. An empty list is returned when no datasets are loaded.

### GET /encode

Incremental suffix encoding with search-as-you-type continuations. Given a text input, the endpoint replays the LZW-style suffix walk against the dataset's codebook and returns:

- **committed** — codes whose suffix has been fully consumed (the walk broke past them)
- **buffer** — the active suffix still being built (its code may change with the next character)
- **continuations** — all codebook entries extending the buffer, drawn from the full trie subtree

**Parameters:**

| Param     | Type    | Required | Description                              |
|-----------|---------|----------|------------------------------------------|
| dataset   | string  | yes      | Archive stem, e.g. `en-he.txt`           |
| lang      | string  | yes      | Language code, e.g. `he`                 |
| input     | string  | yes      | Current user input                       |
| neighbors | integer | no       | Max neighbors per code (default 5, 0 disables) |
| min_sim   | float   | no       | Minimum cosine similarity for neighbors (default 0.3) |

**Example:**

```
GET /encode?dataset=en-he.txt&lang=en&input=the+qu
```

```json
{
  "committed": [
    {"code": 12, "suffix": "th", "offset": 0, "length": 2, "neighbors": [
      {"code": 5, "suffix": "wh", "similarity": 0.82}
    ]},
    {"code": 7,  "suffix": "e ",  "offset": 2, "length": 2, "neighbors": []}
  ],
  "buffer": {
    "text": "qu",
    "code": 44,
    "offset": 4,
    "neighbors": [
      {"code": 91, "suffix": "que", "similarity": 0.71}
    ]
  },
  "continuations": [
    {"code": 91,  "suffix": "que"},
    {"code": 134, "suffix": "ques"},
    {"code": 202, "suffix": "quest"},
    {"code": 55,  "suffix": "qui"},
    {"code": 178, "suffix": "quic"},
    {"code": 210, "suffix": "quick"}
  ]
}
```

Each keystroke is an O(1) dict lookup against the in-memory codebook. Continuations are served from an LRU-cached range scan over the persisted trie — common prefixes stay resident, rare prefixes fall back to a cheap B-tree range scan.

**Errors:**

| Status | Condition                        |
|--------|----------------------------------|
| 400    | Missing `dataset`, `lang`, or `input` parameter |
| 404    | Dataset/language pair not loaded  |

### GET /search

Similarity-scored search over the inverted index. Each segment is scored by the sum of best similarities for each query code. By default (`min_sim=1.0`), only segments containing all query codes are returned (strict AND). Lowering `min_sim` enables fuzzy matching via embedding neighbors — segments containing similar codes surface with lower scores.

**Parameters:**

| Param   | Type    | Required | Description                                           |
|---------|---------|----------|-------------------------------------------------------|
| dataset | string  | yes      | Archive stem, e.g. `en-he.txt`                        |
| lang    | string  | yes      | Language code, e.g. `he`                              |
| codes   | string  | yes      | Comma-separated codepoints, e.g. `12,7`               |
| min_sim | float   | no       | Minimum similarity for neighbor expansion (default 1.0 = strict AND) |
| limit   | integer | no       | Max results (default 50)                              |
| offset  | integer | no       | Pagination offset (default 0)                         |

**Example (strict AND):**

```
GET /search?dataset=en-he.txt&lang=en&codes=12,7
```

```json
{
  "total": 142,
  "segments": [
    {"segment_id": 8012, "line": 12, "content": "the quick brown fox", "score": 2.0},
    {"segment_id": 9301, "line": 301, "content": "the question remained", "score": 2.0}
  ]
}
```

**Example (fuzzy):**

```
GET /search?dataset=en-he.txt&lang=en&codes=12,7&min_sim=0.5
```

With `min_sim=0.5`, segments containing embedding neighbors of the query codes also appear. A segment matching code 12 exactly and a neighbor of code 7 with similarity 0.82 would score `1.0 + 0.82 = 1.82`. Results are ordered by descending score, then ascending segment ID.

Each segment includes a global `line` number that identifies the translation pair. Pass it to `/pair` to fetch both languages.

**Errors:**

| Status | Condition                        |
|--------|----------------------------------|
| 400    | Missing `dataset`, `lang`, or `codes` parameter |
| 404    | Dataset/language pair not loaded  |

### GET /pair

Fetch a translation pair. Given an archive and a global line number, returns the segmented and encoded line for every language loaded from that archive.

Each segment's content is encoded on the fly via `encode_segment` against the language's codebook — O(n) in segment length. Caching is unnecessary given the high cardinality of the line set.

**Parameters:**

| Param   | Type    | Required | Description                      |
|---------|---------|----------|----------------------------------|
| dataset | string  | yes      | Archive stem, e.g. `en-he.txt`   |
| line    | integer | yes      | Global line number (0-indexed)   |

**Example:**

```
GET /pair?dataset=en-he.txt&line=42
```

```json
{
  "en": {
    "segments": [
      {
        "content": "the quick brown fox",
        "open_punc": "",
        "close_punc": ".\n",
        "codes": [
          {"code": 12, "length": 2, "cluster": 4},
          {"code": 7, "length": 2, "cluster": 1},
          {"code": 3, "length": 3, "cluster": 4},
          {"code": 44, "length": 2, "cluster": null}
        ]
      }
    ]
  },
  "he": {
    "segments": [
      {
        "content": "השועל החום המהיר",
        "open_punc": "",
        "close_punc": ".\n",
        "codes": [
          {"code": 5, "length": 3, "cluster": 0},
          {"code": 22, "length": 4, "cluster": 2},
          {"code": 8, "length": 5, "cluster": 0},
          {"code": 31, "length": 3, "cluster": null}
        ]
      }
    ]
  }
}
```

Each code object includes `code` (integer), `length` (suffix length in characters), and `cluster` (k-means cluster ID from embeddings, or `null` when embeddings are not loaded).

Each key is a language code. A language appears only if loaded for this archive. If no segments exist for the given line, that language's `segments` list is empty.

**Errors:**

| Status | Condition                        |
|--------|----------------------------------|
| 400    | Missing `dataset` or `line` parameter |
| 404    | No languages loaded for this archive  |

## Examples

### Discovering syntactic clusters

Build a codebook from a corpus, train code embeddings, and cluster codes by distributional similarity.

```python
from langstats.analysis.corpus import CorpusConfig
from langstats.analysis.pipeline import build_corpus_trie, encode_corpus
from langstats.trie.pruning import prune
from langstats.trie.encoding import build_codebook
from langstats.trie.embedding import train_embeddings

# 1. Build and prune the trie
config = CorpusConfig(
    archive="data/subs/en-he.txt.zip",
    lang="en",
    page_size=1000,
    cutoff=50,
)
trie = build_corpus_trie(config)
codebook = build_codebook(prune(trie, threshold=0.001))

# 2. Train skip-gram embeddings on code sequences
sentences = [codes for *_, codes in encode_corpus(config, codebook)]
embedding = train_embeddings(sentences, vocab_size=1 << codebook.width)

# 3. Inspect: which codes behave like "th"?
code_th = codebook.suffix_to_code["th"]
for code, similarity in embedding.nearest(code_th, k=5):
    print(f"  {codebook.code_to_suffix.get(code, '?'):>6s}  {similarity:.3f}")

# 4. Cluster codes by syntactic role
labels = embedding.cluster(k=32)
```

### Inspecting clusters

Once codes are clustered, group the codebook to see what each cluster captured.

```python
from collections import defaultdict

clusters = defaultdict(list)
for code, cluster_id in labels.items():
    suffix = codebook.code_to_suffix.get(code, f"<{code}>")
    clusters[cluster_id].append(suffix)

# Show the 5 largest clusters
for cid, members in sorted(clusters.items(), key=lambda x: -len(x[1]))[:5]:
    print(f"Cluster {cid} ({len(members)} codes): {members[:10]}")
```

### Scaling to large codebooks

For codebooks with more than ~10,000 active codes, the full agglomerative path (`build_cluster_tree`) is impractical. Two alternatives:

- **Skip-gram + k-means** (above): O(n·d) clustering in embedding space. Best when you have access to the raw code sequences.
- **Landmark clustering** (`cluster_two_phase`): O(m² + n·k·d) where m is the landmark sample size. Works directly from the transition matrix without reprocessing the corpus.

```python
from langstats.trie.landmark_clustering import cluster_two_phase
from langstats.analysis.pipeline import build_transition_matrix

matrix = build_transition_matrix(config, codebook)

# Landmark path (no reprocessing needed)
labels_lm, merges = cluster_two_phase(matrix, m=2000, threshold=0.2, seed=42)

# Skip-gram path (needs code sequences)
labels_sg = embedding.cluster(k=32)
```
