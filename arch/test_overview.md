# Test Suite Overview

## Structure

Tests mirror the source tree:

- `tests/api/` — API endpoint and data layer tests
- `tests/analysis/` — Pipeline and corpus analysis tests
- `tests/trie/` — Core trie data structure tests
- `tests/segmentation/` — Text segmentation tests
- `tests/server/` — Flask integration tests

---

## API Tests (`tests/api/`)

### `test_codebook.py`

Codebook building from database rows.

- **Helpers:** `_make_archive()`, `_load_and_query()`
- **TestCodebookFromRows** — Verifies codebook from rows matches
  `build_codebook()` output (suffix set, width, max_len)
- **TestCodebookOrderInvariant** — Deterministic ordering, lexicographic
  property

**Test corpus:** `"the cat sat on the mat."`, `"the dog sat on the log."`,
`"the cat and the dog."`

### `test_encode.py`

The `/encode` endpoint logic.

- **`setup()`** — Loads dataset and initialises encode context
- **TestEncodeEndToEnd** — Full encoding pipeline (committed + buffer covers
  input, codes valid, continuations extend buffer)
- **TestEncodeIncremental** — Character-by-character behaviour (monotonic
  growth, continuations narrow)
- **TestEncodeEdgeCases** — Empty input, all unknown, single known char
- **TestEncodeMultipleDatasets** — Two separate datasets, correct codebook and
  continuations per dataset

### `test_search.py`

The `/search` endpoint.

- **`_setup()`** — Database setup with simple corpus
- **TestSearchResponseIncludesLine** — Line field present
- **TestSearchLineValuesCorrect** — Unique code returns correct line
- **TestSearchAndSemantics** — AND intersection over multiple codes
- **TestSearchPagination** — limit/offset parameters
- **TestSearchNoMatches** — Empty result handling

### `test_pair.py`

The `/pair` endpoint (parallel line retrieval).

- **TestMissingParams** / **TestUnknownArchive** — Validation and 404s
- **TestBothLanguages** — Both language keys present with segments
- **TestSingleLanguage** — Only loaded languages appear
- **TestNonExistentLine** — Empty segments for invalid line
- **TestSegmentOrder** — Concatenation reconstructs line, IDs ascending
- **TestEncodingValid** — Codes in codebook or unknown
- **TestEncodingCorrect** — Codes match `encode_segment()` output
- **TestPunctuationRoundTrip** — open/close punctuation preserved
- **TestAsymmetricSegmentation** — Different segment counts per language

**Test data:** English corpus + French (`"le chat assis sur le tapis."`, etc.)

### `test_suffix_walk.py`

Greedy longest-suffix matching (`suffix_walk()`).

- **TestSuffixWalkBasic** — Single/two character sequences
- **TestSuffixWalkCommit** — Full consumption, known sequences
- **TestSuffixWalkUnknown** — UNKNOWN_CODE for unknown characters
- **TestSuffixWalkEmpty** — Empty input
- **TestSuffixWalkConsistency** — Contiguous committed offsets

### `test_continuations.py`

Suffix continuation queries and LRU caching.

- **`_raw_query()`** — SQL range query helper
- **TestContinuationsBasic** — Subtree results, deep subtree, leaf/missing
  buffer, empty buffer
- **TestContinuationCodes** — Code lookup verification
- **TestContinuationDecorator** — LRU cache: transparency, hits, misses,
  eviction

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
- **TestPairHappyPath** / **TestPairEdgeCases** — `/pair` responses

---

## Common Patterns

- **Archive helper:** `_make_archive(tmp_path, en_lines, xx_lines)` creates a
  zip with language-pair text files.
- **Database setup:** Tests create an in-memory or `tmp_path` SQLite DB, call
  `init_db()` + `load_dataset()`, then exercise endpoints.
- **Assertions:** Plain `assert` statements throughout; no unittest-style
  methods.
- **Fixtures:** Local to each test file; no shared `conftest.py`.
