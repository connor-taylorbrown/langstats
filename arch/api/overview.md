# Search API — Architecture Sketch

## Overview

A read-only REST API backed by SQLite, providing three endpoints:

1. **`/encode`** — incremental suffix encoding against a dataset codebook
2. **`/search`** — term intersection over an inverted index of segments
3. **`/pair`** — fetch a translation pair of segmented, encoded lines

All write operations happen offline via loader scripts that process archives
into the database.

## Terminology

| API term        | Search-engine term       | Description |
|-----------------|--------------------------|-------------|
| codebook        | dictionary / lexicon     | Map of codepoints (integer codes) to suffixes for a dataset+language |
| encode          | **search-as-you-type** (incremental) | LZW-style suffix walk: buffer extends character by character; on each keystroke, one O(1) dict lookup determines whether the current code extends or commits |
| inverted index  | inverted index (postings list) | Map from each codepoint to the set of segment IDs containing it |
| query terms     | codepoints               | Integer codes from the codebook |
| translation pair | bitext alignment        | Two lines at the same global line number across languages in a parallel corpus |

## Database schema

The trie is the source of truth. The codebook (code ↔ suffix mapping) is
derived at startup via `build_codebook(trie)` — no separate codebook
table. See [trie_persistence.md](trie_persistence.md) for the full
relational-vs-document analysis.

```sql
-- One row per dataset+language that has been loaded
CREATE TABLE datasets (
    id          INTEGER PRIMARY KEY,
    archive     TEXT NOT NULL,      -- e.g. "en-he.txt"
    lang        TEXT NOT NULL,      -- e.g. "he"
    loaded_at   TEXT NOT NULL,      -- ISO-8601 timestamp
    UNIQUE(archive, lang)
);

-- Persisted pruned trie (materialized-path representation)
CREATE TABLE trie_nodes (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    suffix      TEXT NOT NULL,      -- full path from root, e.g. "qu"
    depth       INTEGER NOT NULL,   -- len(suffix), for range queries
    visit_count INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, suffix)
);

-- Inverted index: maps codepoints to segments
CREATE TABLE postings (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    segment_id  INTEGER NOT NULL,   -- ordinal position in corpus
    PRIMARY KEY (dataset_id, code, segment_id)
);

-- Segment content and line mapping
-- Also serves as a one-to-many mapping from (dataset, line) to segments.
-- A translation pair shares a global line number across datasets for the
-- same archive — no page alignment required.
CREATE TABLE segments (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    segment_id  INTEGER NOT NULL,
    line        INTEGER NOT NULL,   -- global corpus line (0-indexed)
    content     TEXT NOT NULL,
    open_punc   TEXT NOT NULL DEFAULT '',
    close_punc  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (dataset_id, segment_id)
);

CREATE INDEX ix_segments_line ON segments(dataset_id, line);
```

## Endpoint specifications

### GET /encode

Incremental suffix encoding — commonly called **search-as-you-type**.

The encoding follows an LZW-style suffix walk: a buffer accumulates
characters one at a time. On each new character, the server checks whether
`buffer + char` exists in the codebook. This is a single O(1) dict lookup
against the cached suffix-to-code map.

- **Hit** (`buffer + char` in codebook): the buffer extends. The current
  codepoint *changes* to the longer suffix's code. No code is emitted yet.
- **Miss** (`buffer + char` not in codebook): emit the code for `buffer`
  (the longest matched suffix). Restart the buffer with the breaking
  character `char`.

The request carries the full input string. The server replays the walk to
produce committed codes, then returns the active (uncommitted) buffer and
its candidate continuations.

**Parameters:**

| Param    | Type   | Required | Description |
|----------|--------|----------|-------------|
| dataset  | string | yes      | Archive stem, e.g. `en-he.txt` |
| lang     | string | yes      | Language code, e.g. `he` |
| input    | string | yes      | Current user input (partial or complete) |

**Response:**

```json
{
  "committed": [
    {"code": 12, "suffix": "th", "offset": 0, "length": 2},
    {"code": 7,  "suffix": "e ",  "offset": 2, "length": 2}
  ],
  "buffer": {
    "text": "qu",
    "code": 44,
    "suffix": "qu",
    "offset": 4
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

- `committed`: codes whose suffix has been fully consumed — the walk hit
  a miss *after* these, so they are final
- `buffer`: the active (uncommitted) suffix being built. `code`/`suffix`
  reflect the current longest match for the buffer text. If the buffer
  text has no codebook entry at all, `code` is `0` (unknown)
- `continuations`: all suffixes reachable from the buffer — the full
  subtree rooted at the buffer's position in the trie. Served from an
  LRU cache backed by a `LIKE` range scan on `trie_nodes`.

**Pseudocode (suffix walk):**

```
function suffix_walk(input, suffix_to_code):
    committed = []
    buffer = ""
    offset = 0

    for each char in input:
        candidate = buffer + char
        if candidate in suffix_to_code:
            buffer = candidate
        else:
            if buffer != "":
                committed.append(CommittedCode(
                    code   = suffix_to_code[buffer],
                    suffix = buffer,
                    offset = offset,
                    length = len(buffer),
                ))
                offset += len(buffer)

            if char in suffix_to_code:
                buffer = char
            else:
                committed.append(CommittedCode(
                    code   = UNKNOWN,
                    suffix = char,
                    offset = offset,
                    length = 1,
                ))
                offset += 1
                buffer = ""

    if buffer != "":
        return committed, BufferState(buffer, suffix_to_code.get(buffer, 0), offset)
    else:
        return committed, None
```

**Continuations (decorator-cached range scan):**

Continuations are served by a decorated function that separates the
caching concern from the query logic. The raw query returns suffixes;
the decorator handles LRU caching and code resolution:

```
-- Raw query function: (dataset_id, buffer) -> list[str]
function continuations_raw(dataset_id, buffer, db):
    return db.query(
        "SELECT suffix FROM trie_nodes
          WHERE dataset_id = ?
            AND suffix > ?
            AND suffix < ? || X'FF'
          ORDER BY suffix",
        dataset_id, buffer, buffer
    )

-- Decorator: wraps raw query with LRU cache + code resolution
function lru_continuations(maxsize):
    return decorator(fn):
        cached = lru_cache(maxsize)(fn)       -- cache over (dataset_id, buffer)

        function wrapper(dataset_id, buffer, suffix_to_code):
            suffixes = cached(dataset_id, buffer)
            return [Continuation(code=suffix_to_code[s], suffix=s)
                    for s in suffixes]

        return wrapper

-- Wiring (program scope — maxsize chosen once at startup)
get_continuations = lru_continuations(maxsize=4096)(
    lambda dataset_id, buffer: store.continuations_raw(dataset_id, buffer)
)

-- Call site: transparent to the caller
continuations = get_continuations(dataset_id, buffer, suffix_to_code)
```

The `suffix > buffer AND suffix < buffer || X'FF'` predicate is a B-tree
range scan on the `(dataset_id, suffix)` primary key — the index *is*
the trie, and the DB engine walks exactly the relevant subtree.

The decorator caches the suffix list (strings only — hashable and
independent of the codebook). Code resolution happens outside the cache,
so the cached data stays valid even if codebook references change.

**LRU cache behaviour:**

The *maxsize* is a program-scoped value chosen at wiring time, governing
the cache's lifetime and memory budget. Common prefixes (short buffers
like `"t"`, `"th"`) have large subtrees that are hit on nearly every
request — these populate the cache immediately and stay resident. Rare,
deep prefixes (`"questio"`) have small subtrees and are evicted under
memory pressure, falling back to the (cheap) range scan. The cache is
nearly complete by construction: the Zipf distribution of prefix
frequencies means a modest *maxsize* covers the vast majority of lookups.

**No in-memory trie needed.** The suffix walk uses only the
`suffix_to_code` dict (codebook). Continuations use the DB + decorator
cache. The `SuffixTrie` / `TrieNode` types are used only by the loader
(to build the trie before persisting it).

**Startup: codebook from sorted rows — O(n)**

`build_codebook` assigns codes via a sorted DFS over the trie's children.
Lexicographic string sort (`ORDER BY suffix`) produces exactly that order
— by definition, sorting strings lexicographically is a DFS over the
implicit character trie with children visited in sorted order. So we can
build the codebook directly from the query results in O(n) with a single
`enumerate`, no tree reconstruction needed:

```
function build_codebook_from_rows(rows):
    -- rows: [(suffix,), ...] ORDER BY suffix
    code_to_suffix = {}
    suffix_to_code = {}
    for i, (suffix,) in enumerate(rows):
        code = i + 1                  -- 0 reserved for unknown
        code_to_suffix[code] = suffix
        suffix_to_code[suffix] = code

    max_len = max(len(s) for s in suffix_to_code) if suffix_to_code else 0
    width = ceil(log2(len(code_to_suffix) + 1)) if code_to_suffix else 0

    return CodeBook(width, code_to_suffix, suffix_to_code, max_len)
```

**SQL queries:**

```sql
-- 1. Resolve dataset
SELECT id FROM datasets WHERE archive = :dataset AND lang = :lang;

-- 2. Build codebook (once at startup)
SELECT suffix
  FROM trie_nodes
 WHERE dataset_id = :dataset_id
 ORDER BY suffix;

-- 3. Continuations (per-request, LRU-cached)
SELECT suffix
  FROM trie_nodes
 WHERE dataset_id = :dataset_id
   AND suffix > :buffer
   AND suffix < :buffer || X'FF'
 ORDER BY suffix;
```

---

### GET /search

Intersection search over the inverted index.

**Parameters:**

| Param    | Type    | Required | Description |
|----------|---------|----------|-------------|
| dataset  | string  | yes      | Archive stem |
| lang     | string  | yes      | Language code |
| codes    | string  | yes      | Comma-separated codepoints, e.g. `12,7,3` |
| limit    | integer | no       | Max results (default 50) |
| offset   | integer | no       | Pagination offset (default 0) |

**Response:**

```json
{
  "total": 142,
  "segments": [
    {"segment_id": 8012, "line": 12, "content": "the quick brown fox"},
    {"segment_id": 9301, "line": 301, "content": "the question remained"}
  ]
}
```

- `line` is a global corpus line number identifying the translation pair
  this segment belongs to. The client passes it to `/pair` to fetch both
  languages.

All provided codes must appear in a segment for it to be included (AND
semantics).

**Query structure:**

```sql
-- Intersection: segments containing ALL query codes
-- Built dynamically for N codes
SELECT p.segment_id
  FROM postings p
 WHERE p.dataset_id = :dataset_id
   AND p.code IN (:code1, :code2, ..., :codeN)
 GROUP BY p.segment_id
HAVING COUNT(DISTINCT p.code) = :N
 ORDER BY p.segment_id
 LIMIT :limit OFFSET :offset;

-- Fetch content for matched segments
SELECT segment_id, line, content
  FROM segments
 WHERE dataset_id = :dataset_id
   AND segment_id IN (:matched_ids);

-- Total count (for pagination)
SELECT COUNT(*) FROM (
    SELECT p.segment_id
      FROM postings p
     WHERE p.dataset_id = :dataset_id
       AND p.code IN (:code1, :code2, ..., :codeN)
     GROUP BY p.segment_id
    HAVING COUNT(DISTINCT p.code) = :N
);
```

---

### GET /pair

Fetch a translation pair: for a given (archive, line), return the
segmented and encoded line for every language loaded from that archive.

Each archive is a parallel corpus. Line numbers are global (0-indexed,
corpus-wide), so a single integer uniquely identifies a translation pair
regardless of page size. The segments table already contains the segmented
content; encoding is performed on the fly via `encode_segment` against each
language's codebook. This is O(n) in segment length per codebook lookup —
cheap enough to skip caching given the high cardinality of the line set.

**Parameters:**

| Param    | Type    | Required | Description |
|----------|---------|----------|-------------|
| dataset  | string  | yes      | Archive stem, e.g. `en-he.txt` |
| line     | integer | yes      | Global line number (0-indexed) |

**Response:**

```json
{
  "en": {
    "segments": [
      {
        "content": "the quick brown fox",
        "open_punc": "",
        "close_punc": ".\n",
        "codes": [12, 7, 3, 44]
      }
    ]
  },
  "he": {
    "segments": [
      {
        "content": "השועל החום המהיר",
        "open_punc": "",
        "close_punc": ".\n",
        "codes": [5, 22, 8, 31]
      }
    ]
  }
}
```

Each key is a language code. Each segment includes:

- `content`: the inner text (punctuation stripped), as stored
- `open_punc`, `close_punc`: the opening and closing punctuation cribbed
  from the segmenter
- `codes`: the result of `encode_segment(content, codebook)` — an O(n)
  greedy suffix walk against the language's codebook

A language appears in the response only if it has been loaded for this
archive. If no segments exist for the given line in a loaded language,
that language's `segments` list is empty.

**SQL queries:**

```sql
-- 1. Find all datasets for this archive
SELECT id, lang FROM datasets WHERE archive = :dataset;

-- 2. For each dataset, fetch segments for this line
--    (ix_segments_line index: point query)
SELECT content, open_punc, close_punc
  FROM segments
 WHERE dataset_id = :dataset_id
   AND line = :line
 ORDER BY segment_id;
```

Encoding is applied in the application layer after the query, using the
codebook already cached at startup:

```
for each (dataset_id, lang) in datasets:
    codebook = codebooks[dataset_id]
    rows = db.query(segments_query, dataset_id, line)
    segments = []
    for content, open_punc, close_punc in rows:
        codes = encode_segment(content, codebook)
        segments.append({content, open_punc, close_punc, codes})
    response[lang] = {segments}
```

---

## Test plan

### /search

| # | Case | Setup | Assert |
|---|------|-------|--------|
| 1 | **Response includes line** | Load a corpus, search for a code known to match | Each result object has an integer `line` field |
| 2 | **Line values are correct** | Load corpus with known content; search for a code unique to a specific line | Returned `line` matches the expected global position of that content |
| 3 | **AND semantics preserved** | Search with two codes that co-occur in one segment but not another | Only the co-occurring segment is returned |
| 4 | **Pagination** | Search producing >1 result with `limit=1` | First page returns 1 result; `offset=1` returns the next; `total` reflects the full count |
| 5 | **No matches** | Search for a code that exists in the codebook but has no postings | `total` is 0, `segments` is empty |
| 6 | **Missing required params** | Omit `dataset`, `lang`, or `codes` | 400 with descriptive error |
| 7 | **Unknown dataset/lang** | Valid params but non-existent dataset | 404 |

### /pair

| # | Case | Setup | Assert |
|---|------|-------|--------|
| 1 | **Both languages returned** | Load both languages from an archive; request a line with content in both | Response has keys for both language codes; each contains non-empty `segments` |
| 2 | **Segments are correctly ordered** | Line with multiple segments (e.g. comma-separated clauses) | Segments appear in `segment_id` order; concatenating `open_punc + content + close_punc` reconstructs the original line |
| 3 | **Encoding is valid** | Request a pair | Every code in each segment's `codes` is either `UNKNOWN_CODE` or present in that language's codebook |
| 4 | **Encoding is correct** | Load a small corpus where codebook and encoding are manually verifiable | `codes` match `encode_segment(content, codebook)` for each segment |
| 5 | **Punctuation round-trip** | Line with opening and closing punctuation (e.g. `\u201cHello!\u201d`) | `open_punc` and `close_punc` are non-empty and correct |
| 6 | **Single language loaded** | Load only one language from an archive; request a pair | Response contains only that language's key |
| 7 | **Non-existent line** | Request a line beyond the corpus | Response has language keys but each with empty `segments` |
| 8 | **Unknown archive** | Request with a dataset that has no loaded languages | 404 |
| 9 | **Missing required params** | Omit `dataset` or `line` | 400 with descriptive error |
| 10 | **Asymmetric segmentation** | Two languages where the same line produces different segment counts | Both languages returned correctly; segment counts differ |
