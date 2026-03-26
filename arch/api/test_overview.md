# Test Suite Overview

## Structure

Tests mirror the source tree under `server/`:

- `server/tests/api/` — API endpoint and data layer tests
- `server/tests/analysis/` — Pipeline and corpus analysis tests
- `server/tests/trie/` — Core trie data structure tests
- `server/tests/segmentation/` — Text segmentation tests
- `server/tests/server/` — Flask integration tests

---

## API Tests (`tests/api/`)

### `test_codebook.py`

Codebook building from database rows.

- **Helpers:** `_make_archive()`, `_load_and_query()`
- **TestCodebookFromRows** — Verifies codebook from rows matches
  `build_codebook()` output (suffix set, width, max_len)
- **TestCodebookOrderInvariant** — Deterministic ordering, BFS order matches
  build_codebook

**Test corpus:** `"the cat sat on the mat."`, `"the dog sat on the log."`,
`"the cat and the dog."`

### `test_dataset.py`

Dataset and CachedDataset unit tests.

- **TestDataset** — Delegation tests with injected stubs for all fetch
  callables (codebook, continuations, clusters, neighbors, segments)
- **TestCachedDataset** — Codebook/clusters cached, continuations LRU
  hit/miss/eviction, neighbors not cached, cache_info exposed

### `test_encode.py`

The `/encode` endpoint logic.

- **`_setup()`** — Loads dataset and returns a `Dataset` (backed by
  `SqliteStore`)
- **TestEncodeEndToEnd** — Full encoding pipeline (committed + buffer covers
  input, codes valid, continuations extend buffer)
- **TestEncodeIncremental** — Character-by-character behaviour (monotonic
  growth, continuations narrow)
- **TestEncodeEdgeCases** — Empty input, all unknown, single known char
- **TestEncodeMultipleDatasets** — Two separate datasets, correct codebook and
  continuations per dataset
- **TestEncodeNeighbors** — Neighbor resolution with stub Dataset (injected
  data, unknown codes, k=0 disables, suffix/similarity fields)
- **TestEncodeNeighborsGraceful** — Graceful degradation with empty neighbors
- **TestEncodeNeighborsIntegration** — Real DB with embeddings skipped

### `test_search.py`

The `/search` endpoint.

- **`_setup()`** — Database setup with simple corpus
- **TestSearchResponseIncludesLine** — Line field present
- **TestSearchLineValuesCorrect** — Unique code returns correct line
- **TestSearchAndSemantics** — AND intersection over multiple codes
- **TestSearchPagination** — limit/offset parameters
- **TestSearchNoMatches** — Empty result handling
- **TestSimilaritySearch** — Similarity-scored search: default AND, fuzzy
  expansion, descending scores, exact score == n, score field, neighbor
  contribution, no-embeddings degradation
- **TestSimilarityPagination** — Pagination with scored results: total
  reflects all matches, offset skips top results

### `test_pair.py`

The `/pair` endpoint (parallel line retrieval).

- **TestMissingParams** — Validation (missing line)
- **TestBothLanguages** — Both language keys present with segments
- **TestSingleLanguage** — Only loaded languages appear
- **TestNonExistentLine** — Empty segments for invalid line
- **TestSegmentOrder** — Concatenation reconstructs line, IDs ascending
- **TestEncodingValid** — Codes in codebook or unknown (enriched objects)
- **TestEncodingCorrect** — Codes match `encode_segment()` output
- **TestPunctuationRoundTrip** — open/close punctuation preserved
- **TestAsymmetricSegmentation** — Different segment counts per language
- **TestPairCodesStructure** — Codes are `{code, length, cluster}` objects
  (stub Dataset, with and without clusters)
- **TestPairCodesIntegration** — Enriched codes with real DB

**Test data:** English corpus + French (`"le chat assis sur le tapis."`, etc.)

### `test_suffix_walk.py`

Greedy longest-suffix matching (`suffix_walk()`).

- **TestSuffixWalkBasic** — Single/two character sequences
- **TestSuffixWalkCommit** — Full consumption, known sequences
- **TestSuffixWalkUnknown** — UNKNOWN_CODE for unknown characters
- **TestSuffixWalkEmpty** — Empty input
- **TestSuffixWalkConsistency** — Contiguous committed offsets

### `test_continuations.py`

Suffix continuation queries.

- **`_raw_query()`** — SQL range query helper
- **TestContinuationsBasic** — Subtree results, deep subtree, leaf/missing
  buffer, empty buffer
- **TestContinuationCodes** — Code lookup verification

### `test_store.py`

Codebook building and `SqliteStore` fetch callables.

- **TestBuildCodebookFromRows** — Code/suffix pairs, code assignment, width,
  empty rows
- **TestSqliteStoreCodebook** — Returns codebook, matches `build_codebook`
- **TestSqliteStoreContinuations** — Subtree, empty buffer, leaf buffer,
  ordered by code
- **TestSqliteStoreClusters** — Returns dict, nonempty with embeddings, empty
  for nonexistent dataset
- **TestSqliteStoreNeighbors** — Grouped dict, respects min_sim/k, empty codes,
  empty for nonexistent dataset
- **TestSqliteStoreSegments** — Returns segment rows, empty for nonexistent
  line

### `test_feature.py`

Feature protocol contract tests, parameterised over all registered features.

- **TestFeatureInterface** — name, setup, schema validity, reload on empty DB,
  table uniqueness, Feature subclass check

### `test_loader.py`

Orchestrator: schema, trie/codebook persistence, skip/force, feature
integration.

- **TestSchemaCreation** — Core tables + feature tables exist
- **TestTrieNodePersistence** — Nodes match in-memory trie, visit counts,
  depth, lexicographic ordering
- **TestSkipLogic** — Skip existing, force reload, force calls feature reload
- **TestCodebookPersistence** — Row count, codes, suffixes, cross-table
  integrity with postings
- **TestMultipleLanguages** — Multi-language loading, language filter
- **TestFeatureIntegration** — Feature tables created, populated by load,
  cleared and repopulated by force

### `features/test_index.py`

Index feature unit tests (segments + postings).

- **TestIndexLoad** — Segments populated, codes valid, line numbers,
  punctuation, content nonempty (migrated from TestPostingsAndSegments)
- **TestIndexReload** — Clears segments, clears postings, preserves other
  dataset, reload-then-load repopulates

### `features/test_embedding.py`

Embedding feature unit tests (vectors, clusters, neighbors).

- **TestEmbeddingLoad** — Tables populated, vector length, active codes only,
  cluster bounds, neighbor ordering/bounds/threshold, zero-neighbors skip
- **TestEmbeddingReload** — Clears all three tables, preserves other dataset
- **TestEmbeddingSkip** — `--no-embed` skips all tables
- **TestEmbeddingSetup** — Parser flags registered, defaults correct
- **TestEmbeddingDeterministic** — Same seed produces identical output

---

## Analysis Tests (`tests/analysis/`)

### `test_loader.py`

File-level segmentation and encoding utilities.

- **TestSegmentFile** — Round-trip, column structure, empty file, UTF-8,
  offset correctness
- **TestEncodeFile** — Adds `codes` column, round-trip reconstruction

### `test_corpus.py`

`CorpusConfig` iterator for pagination.

- **Helpers:** `_make_archive()`
- **TestSelectsLangFile** — Language file selection
- **TestPageSize** — Exact division, remainder, larger than file, newlines
- **TestCutoff** — `None` yields all, `0` yields nothing, iterable twice
- **TestEdgeCases** — Missing language raises `KeyError`

### `test_pipeline.py`

Full pipeline: trie building, encoding, transitions.

- **TestEmptyFile** / **TestSinglePageMatchesDirect** /
  **TestMultiPageMatchesDirect** — Trie construction
- **TestPageBoundary** / **TestAccumulatesAcrossPages** — Cross-page behaviour
- **TestEncodeCorpus\*** — Output structure, line numbers, punctuation, code
  validity, cutoff
- **TestTransitionMatrix\*** — Shape, empty/single/two/repeated codes,
  no cross-segment transitions, self-loops, dtype

---

## Trie Tests (`tests/trie/`)

### `test_encoding.py`

Codebook and segment encoding.

- **TestCodebookEmpty** / **TestCodebookSingleNode** — Edge cases
- **TestCodebookWidthPowerOfTwo** / **TestCodebookWidthNonPower** — Bit width
- **TestCodebookDeterministic** — Stable across builds
- **TestBfsDepthNonDecreasing** — Codes assigned in non-decreasing depth order
- **TestBfsShorterSuffixPrecedesExtension** — Parent code < child code
- **TestBfsAllNodesAssigned** — Every trie node gets a unique code
- **TestBfsVisitCountWithinLevel** — Within a depth, visit count non-increasing
- **TestEncodeSingleChar** / **TestEncodeKnownSequence** — Basic encoding
- **TestEncodeMissFallsBack** / **TestEncodeUnknownChar** — Fallback behaviour
- **TestEncodeEmpty** — Empty content

### `test_nodes.py`

Trie node structure and insertion.

- **TestTrieNode** — Initial state
- **TestSuffixTrieEmpty** / **TestSuffixTrieSingleChar** /
  **TestSuffixTrieRepeatedChar** — Insertion mechanics (LZW step-by-step)
- **TestSuffixTrieTwoSegments** — Cumulative visits
- **TestSuffixTrieLZWClassic** — `"ababab"` pattern
- **TestSuffixTrieLookup** / **TestSuffixTrieUnicode** — Lookup and CJK

### `test_counting.py`

Trie construction from segmented text.

- **TestBuildTrie** / **TestExcludesOpenClose** / **TestSimpleEnglish** /
  **TestContentOnly**

### `test_pruning.py`

Trie pruning by marginal probability.

- **TestEmpty** / **TestThresholdZero** / **TestThresholdOne** — Boundaries
- **TestPrunedSubtreeDropped** / **TestDeepNodePrunedParentSurvives** —
  Selective pruning
- **TestRootVisitCount** / **TestOriginalUnmodified** /
  **TestPruneWithTrieToFrame** — Invariants

### `test_embedding.py`

Code embedding and clustering.

- **TestTrain\*** — Output shape, determinism, co-occurrence similarity,
  min count, empty/single-code handling
- **TestGetItem** / **TestNearest\*** — Vector access, k-nearest
- **TestCluster\*** — All active codes assigned, inactive excluded,
  k clusters, determinism

---

## Segmentation Tests (`tests/segmentation/`)

### `test_segment.py`

Text segmentation by punctuation rules.

- **TestBasicLatin** — English punctuation, abbreviations, newlines, compound
  markers
- **TestOpenCloseMarkers** — Parentheses, compound opening
- **TestCJK** — CJK full stop, mixed scripts
- **TestHebrew** — Periods, gershayim, geresh, sof pasuq
- **TestMixedLatinHebrew** — Script mixing, round-trip
- **TestEdgeCases** — Empty input, whitespace-only

---

## Server Tests (`tests/server/`)

### `test_app.py`

Flask integration tests for the REST API.

- **Fixtures:** `client()` (single language), `pair_client()` (dual language)
- **TestEncodeHappyPath** / **TestEncodeEdgeCases** — `/encode` responses and
  validation
- **TestSearchMissingParams** / **TestSearchUnknownDataset** /
  **TestSearchHappyPath** — `/search` responses
- **TestSearchSimilarityHTTP** — Similarity search via HTTP: AND default,
  `min_sim` param accepted, `score` in response
- **TestPairHappyPath** / **TestPairEdgeCases** — `/pair` responses
- **TestEncodeNeighborsHTTP** — Neighbors in HTTP response, `?neighbors=0`,
  custom params
- **TestPairCodesHTTP** — Enriched code objects in response, cluster present
- **TestEncodeNeighborsE2E** — Neighbors populated with embeddings, filtering,
  field types
- **TestPairCodesE2E** — Clusters populated with embeddings, types, suffix
  length
- **TestEncodeSearchNeighborsRoundTrip** — Cross-endpoint: neighbor exists in
  search, cluster consistent between `/encode` and `/pair`
- **TestDatasetsEndpoint** — `/datasets` returns 200, JSON with `datasets` list,
  entries have `archive`/`lang` strings, loaded dataset appears, content type

---

## Common Patterns

- **Archive helper:** `_make_archive(tmp_path, en_lines, xx_lines)` creates a
  zip with language-pair text files.
- **Database setup:** Tests create an in-memory or `tmp_path` SQLite DB, call
  `init_db()` + `load_dataset()`, then exercise endpoints.
- **Assertions:** Plain `assert` statements throughout; no unittest-style
  methods.
- **Fixtures:** Local to each test file; no shared `conftest.py`.
