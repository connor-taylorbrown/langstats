# Feature System — Design Sketch

## File Structure

```
langstats/api/
    loader.py              — orchestrator: CLI, dataset lifecycle, codebook persistence
    feature.py             — Feature ABC (the standard interface)
    features/
        __init__.py        — static feature registry (FEATURES list)
        index.py           — inverted index feature (segments + postings)
    store.py               — unchanged
    walk.py                — unchanged
    encode.py              — unchanged
    search.py              — unchanged
    pair.py                — unchanged
```

## Feature Protocol

```python
from abc import ABC, abstractmethod
import argparse
import sqlite3


class Feature(ABC):
    """Standard interface for loader features.

    Each feature owns its own tables and argparse parameters.
    The orchestrator calls hooks in a defined order during dataset loading.
    """

    name: str

    @abstractmethod
    def setup(self, parser: argparse.ArgumentParser) -> None:
        """Register feature-specific CLI arguments."""

    @abstractmethod
    def schema(self) -> str:
        """Return SQL DDL (CREATE TABLE / CREATE INDEX) for this feature's tables."""

    @abstractmethod
    def reload(self, con: sqlite3.Connection, dataset_id: int) -> None:
        """Delete this feature's data for a dataset (called on --force)."""

    @abstractmethod
    def load(
        self,
        con: sqlite3.Connection,
        dataset_id: int,
        codebook,
        corpus,
        args: argparse.Namespace,
    ) -> None:
        """Populate this feature's tables for a dataset."""
```

### Hook call order

For each `(archive, lang)` pair the orchestrator processes:

1. `schema()` — called once at DB init, before any datasets are loaded.
2. `setup(parser)` — called once during argument parsing, before any datasets
   are loaded.
3. `reload(con, dataset_id)` — called per-dataset only when `--force` is set,
   after the orchestrator clears its own core tables (`trie_nodes`,
   `codebook`).
4. `load(con, dataset_id, codebook, corpus, args)` — called per-dataset after
   the orchestrator has persisted the trie and codebook. The connection is
   uncommitted; the orchestrator issues the final `con.commit()`.

Features fire in registration order (list index in `FEATURES`).

## Static Registry

```python
# langstats/api/features/__init__.py
from langstats.api.features.index import IndexFeature

FEATURES = [
    IndexFeature(),
]
```

New features append to `FEATURES`. No dynamic discovery, decorators, or
entry-point scanning.

## Index Feature

The first extracted feature. Owns the `segments` and `postings` tables —
the inverted index that powers `/search`.

```python
class IndexFeature(Feature):
    name = "index"

    def setup(self, parser):
        pass  # no extra CLI args

    def schema(self):
        return """\
CREATE TABLE IF NOT EXISTS postings (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    segment_id  INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, code, segment_id)
);

CREATE TABLE IF NOT EXISTS segments (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    segment_id  INTEGER NOT NULL,
    line        INTEGER NOT NULL,
    content     TEXT NOT NULL,
    open_punc   TEXT NOT NULL DEFAULT '',
    close_punc  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (dataset_id, segment_id)
);

CREATE INDEX IF NOT EXISTS ix_segments_line
    ON segments(dataset_id, line);
"""

    def reload(self, con, dataset_id):
        con.execute("DELETE FROM postings WHERE dataset_id=?", (dataset_id,))
        con.execute("DELETE FROM segments WHERE dataset_id=?", (dataset_id,))

    def load(self, con, dataset_id, codebook, corpus, args):
        # Moved from current loader.py: encode_corpus loop,
        # INSERT segments + postings.
        ...
```

## Orchestrator — Revised `loader.py`

### Owns

- **Core schema**: `datasets`, `trie_nodes`, `codebook` tables.
- **Dataset lifecycle**: existence check, skip/force, row creation, timestamp
  update.
- **Trie pipeline**: `build_corpus_trie` -> `prune` -> `build_codebook` ->
  persist trie nodes + codebook rows.
- **CLI skeleton**: `--archive-dir`, `--db`, `--lang`, `--force`,
  `--prune-threshold`, `--page-size`, `--cutoff`.

### Delegates

- Feature table DDL (via `feature.schema()`).
- Feature CLI args (via `feature.setup(parser)`).
- Per-dataset table cleanup on force (via `feature.reload()`).
- Per-dataset table population (via `feature.load()`).

### Pseudocode

```python
from langstats.api.features import FEATURES

CORE_SCHEMA = """\
CREATE TABLE IF NOT EXISTS datasets (...);
CREATE TABLE IF NOT EXISTS trie_nodes (...);
CREATE TABLE IF NOT EXISTS codebook (...);
"""

def init_db(db_path):
    con = sqlite3.connect(db_path)
    con.executescript(CORE_SCHEMA)
    for feature in FEATURES:
        con.executescript(feature.schema())
    return con

def load_dataset(archive_path, lang, db_path, *, force=False, args, ...):
    con = init_db(db_path)
    ...
    if existing and force:
        con.execute("DELETE FROM trie_nodes WHERE dataset_id=?", ...)
        con.execute("DELETE FROM codebook WHERE dataset_id=?", ...)
        for feature in FEATURES:
            feature.reload(con, dataset_id)

    _persist_trie(con, dataset_id, trie)
    _persist_codebook(con, dataset_id, codebook)

    for feature in FEATURES:
        feature.load(con, dataset_id, codebook, corpus, args)

    con.commit()
    con.close()

def main():
    parser = argparse.ArgumentParser(...)
    # register core args
    for feature in FEATURES:
        feature.setup(parser)
    args = parser.parse_args()
    ...
```

## Design Rationale

1. **Features own their tables end-to-end.** The orchestrator never touches
   feature tables directly. This keeps feature concerns isolated and makes it
   safe to add or remove features without modifying the orchestrator.

2. **`args` flows through.** Each feature's `setup` adds its params to the
   shared parser, and `load` receives the parsed namespace. No global state or
   config objects.

3. **Shared artifacts, not shared computation.** Features receive `codebook`
   and `corpus` as built by the orchestrator. They consume these without
   rebuilding them.

4. **Registration is static.** A flat list in `features/__init__.py`. Adding
   the embedding feature means appending `EmbeddingFeature()` to `FEATURES`.

5. **Hook ordering is deterministic.** Features fire in list order. This
   matters once a future feature depends on another's tables being populated
   first.
