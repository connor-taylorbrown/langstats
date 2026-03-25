# Loader Scripts

Offline scripts that populate the SQLite database from archive files. The API
itself is read-only — all writes go through these scripts.

## Scripts

### `load_dataset`

Processes one or more archives from a directory into the database.

```
python3 -m langstats.api.loader \
    --archive-dir data/subs \
    --db search.db \
    [--lang he] \
    [--force] \
    [--prune-threshold 0.001] \
    [--page-size 1000] \
    [--cutoff 50]
```

| Flag               | Default       | Description |
|--------------------|---------------|-------------|
| `--archive-dir`    | *(required)*  | Directory containing `.txt.zip` archives |
| `--db`             | *(required)*  | Path to SQLite database (created if absent) |
| `--lang`           | *(all langs)* | Process only this language from each archive. If omitted, both languages in each pair are processed. |
| `--force`          | off           | Re-load datasets that already exist in the DB |
| `--prune-threshold`| `0.001`       | Marginal probability threshold for trie pruning |
| `--page-size`      | `1000`        | Lines per page when streaming the corpus |
| `--cutoff`         | `None`        | Stop after N pages (for testing; omit for full load) |

### Behaviour

1. **Discovery**: scans `--archive-dir` for `*.txt.zip` files. Each archive
   contains two language members (e.g. `OpenSubtitles.en-he.en` and
   `OpenSubtitles.en-he.he`). The archive stem (`en-he.txt`) becomes the
   dataset identifier.

2. **Skip logic**: for each (archive, lang) pair, checks the `datasets` table.
   If a row exists and `--force` is not set, the pair is skipped with a log
   message. This makes the script safe to re-run — it only loads what's
   missing.

3. **Pipeline per (archive, lang)**:
   ```
   CorpusConfig → build_corpus_trie → prune
                                        ↓
                                INSERT trie_nodes rows
                                        ↓
                              build_codebook (in memory)
                                        ↓
                    encode_corpus → INSERT postings + segments
   ```
   - Build trie from the corpus
   - Prune at the configured threshold
   - Persist the pruned trie into the `trie_nodes` table (one row per
     node, keyed by the full suffix path)
   - Derive codebook in memory via `build_codebook(pruned_trie)` — this
     is not persisted; the API reconstructs it at startup from the trie
   - Re-stream the corpus: segment → encode → insert segment content +
     posting entries

4. **Transactions**: each (archive, lang) pair is loaded within a single
   transaction. On failure the transaction rolls back, leaving the DB in a
   consistent state for retry.

### Stub

```python
def load_dataset(
    archive_path: str,
    lang: str,
    db_path: str,
    *,
    prune_threshold: float = 0.001,
    page_size: int = 1000,
    cutoff: int | None = None,
    force: bool = False,
) -> None:
    """Load a single (archive, lang) pair into the database.

    Steps:
    1. Check datasets table; skip if exists and not force.
    2. Build corpus trie via CorpusConfig + build_corpus_trie.
    3. Prune trie.
    4. Persist pruned trie into trie_nodes table.
    5. Derive codebook in memory via build_codebook(pruned_trie).
    6. Re-stream corpus: encode each segment, insert into
       segments + postings tables.
    """
    ...


def load_archive_dir(
    archive_dir: str,
    db_path: str,
    *,
    lang: str | None = None,
    prune_threshold: float = 0.001,
    page_size: int = 1000,
    cutoff: int | None = None,
    force: bool = False,
) -> None:
    """Discover and load all archives in a directory.

    For each .txt.zip file, extract both language codes from the
    archive members.  If --lang is specified, load only that language
    from each archive.  Skips already-loaded pairs unless --force.
    """
    ...
```

## Examples

```bash
# Load everything (skips already-loaded pairs)
python3 -m langstats.api.loader --archive-dir data/subs --db search.db

# Load only Hebrew sides, re-process even if present
python3 -m langstats.api.loader --archive-dir data/subs --db search.db \
    --lang he --force

# Quick test: 5 pages only
python3 -m langstats.api.loader --archive-dir data/subs --db search.db \
    --cutoff 5
```
