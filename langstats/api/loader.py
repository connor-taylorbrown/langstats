import logging
import os
import sqlite3
from datetime import datetime, timezone

from langstats.analysis.corpus import CorpusConfig
from langstats.analysis.pipeline import build_corpus_trie, encode_corpus
from langstats.trie.encoding import build_codebook
from langstats.trie.pruning import prune

log = logging.getLogger(__name__)

SCHEMA = """\
CREATE TABLE IF NOT EXISTS datasets (
    id          INTEGER PRIMARY KEY,
    archive     TEXT NOT NULL,
    lang        TEXT NOT NULL,
    page_size   INTEGER NOT NULL,
    loaded_at   TEXT NOT NULL,
    UNIQUE(archive, lang)
);

CREATE TABLE IF NOT EXISTS trie_nodes (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    suffix      TEXT NOT NULL,
    depth       INTEGER NOT NULL,
    visit_count INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, suffix)
);

CREATE TABLE IF NOT EXISTS postings (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    segment_id  INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, code, segment_id)
);

CREATE TABLE IF NOT EXISTS segments (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    segment_id  INTEGER NOT NULL,
    page        INTEGER NOT NULL,
    line        INTEGER NOT NULL,
    content     TEXT NOT NULL,
    open_punc   TEXT NOT NULL DEFAULT '',
    close_punc  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (dataset_id, segment_id)
);

CREATE INDEX IF NOT EXISTS ix_segments_line
    ON segments(dataset_id, page, line);
"""


def init_db(db_path):
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    return con


def _archive_stem(archive_path):
    return os.path.basename(archive_path).removesuffix(".zip")


def _persist_trie(con, dataset_id, trie, prefix="", node=None):
    if node is None:
        node = trie.root
    for char in sorted(node.children.keys()):
        child = node.children[char]
        suffix = prefix + char
        con.execute(
            "INSERT INTO trie_nodes (dataset_id, suffix, depth, visit_count)"
            " VALUES (?, ?, ?, ?)",
            (dataset_id, suffix, len(suffix), child.visit_count),
        )
        _persist_trie(con, dataset_id, trie, suffix, child)


def load_dataset(
    archive_path,
    lang,
    db_path,
    *,
    prune_threshold=0.001,
    page_size=1000,
    cutoff=None,
    force=False,
):
    log.info("load_dataset: archive=%s lang=%s db=%s force=%s", archive_path, lang, db_path, force)
    con = init_db(db_path)
    archive = _archive_stem(archive_path)

    existing = con.execute(
        "SELECT id FROM datasets WHERE archive=? AND lang=?",
        (archive, lang),
    ).fetchone()

    if existing and not force:
        log.info("skipping: %s/%s already loaded (id=%d), force=False", archive, lang, existing[0])
        con.close()
        return

    # Reconcile page_size with existing datasets for this archive
    existing_ps = con.execute(
        "SELECT page_size FROM datasets WHERE archive=? AND lang!=? LIMIT 1",
        (archive, lang),
    ).fetchone()
    if existing_ps is not None:
        stored_page_size = existing_ps[0]
        if stored_page_size != page_size:
            log.warning(
                "page_size=%d requested but archive %s already loaded with "
                "page_size=%d; using %d for consistent line numbering",
                page_size, archive, stored_page_size, stored_page_size,
            )
            page_size = stored_page_size

    log.info("building corpus trie: archive=%s lang=%s page_size=%d cutoff=%s",
             archive_path, lang, page_size, cutoff)
    corpus = CorpusConfig(
        archive=archive_path,
        lang=lang,
        page_size=page_size,
        cutoff=cutoff,
    )

    trie = build_corpus_trie(corpus)
    if prune_threshold > 0:
        log.info("pruning trie at threshold=%s", prune_threshold)
        trie = prune(trie, prune_threshold)
    else:
        log.info("skipping prune: threshold=%s", prune_threshold)
    codebook = build_codebook(trie)
    log.info("codebook: %d codes, width=%d", len(codebook.code_to_suffix), codebook.width)

    now = datetime.now(timezone.utc).isoformat()

    if existing and force:
        dataset_id = existing[0]
        log.info("force reload: clearing existing data for dataset_id=%d", dataset_id)
        con.execute("DELETE FROM trie_nodes WHERE dataset_id=?", (dataset_id,))
        con.execute("DELETE FROM postings WHERE dataset_id=?", (dataset_id,))
        con.execute("DELETE FROM segments WHERE dataset_id=?", (dataset_id,))
        con.execute(
            "UPDATE datasets SET page_size=?, loaded_at=? WHERE id=?",
            (page_size, now, dataset_id),
        )
    else:
        log.info("inserting new dataset row: %s/%s", archive, lang)
        cur = con.execute(
            "INSERT INTO datasets (archive, lang, page_size, loaded_at)"
            " VALUES (?, ?, ?, ?)",
            (archive, lang, page_size, now),
        )
        dataset_id = cur.lastrowid
        log.info("assigned dataset_id=%d", dataset_id)

    _persist_trie(con, dataset_id, trie)
    node_count = con.execute(
        "SELECT COUNT(*) FROM trie_nodes WHERE dataset_id=?", (dataset_id,)
    ).fetchone()[0]
    log.info("persisted %d trie nodes", node_count)

    segment_id = 0
    for page, line, content, open_punc, close_punc, codes in encode_corpus(
        corpus, codebook
    ):
        if not content:
            continue
        con.execute(
            "INSERT INTO segments"
            " (dataset_id, segment_id, page, line, content, open_punc, close_punc)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (dataset_id, segment_id, page, line, content, open_punc, close_punc),
        )
        for code in set(codes):
            con.execute(
                "INSERT OR IGNORE INTO postings (dataset_id, code, segment_id)"
                " VALUES (?, ?, ?)",
                (dataset_id, code, segment_id),
            )
        segment_id += 1

    con.commit()
    log.info("committed: %d segments, dataset_id=%d", segment_id, dataset_id)
    con.close()


def _discover_languages(archive_path):
    import zipfile
    with zipfile.ZipFile(archive_path, "r") as zf:
        langs = []
        for name in zf.namelist():
            parts = name.rsplit(".", 1)
            if len(parts) == 2 and parts[0].startswith("OpenSubtitles."):
                langs.append(parts[1])
        return langs


def main():
    import argparse
    import glob

    parser = argparse.ArgumentParser(description="Load archives into the search database")
    parser.add_argument("--archive-dir", required=True, help="Directory containing .txt.zip archives")
    parser.add_argument("--db", required=True, help="Path to SQLite database")
    parser.add_argument("--lang", default=None, help="Load only this language from each archive")
    parser.add_argument("--force", action="store_true", help="Re-load existing datasets")
    parser.add_argument("--prune-threshold", type=float, default=0.001)
    parser.add_argument("--page-size", type=int, default=1000)
    parser.add_argument("--cutoff", type=int, default=None)
    args = parser.parse_args()

    archives = sorted(glob.glob(os.path.join(args.archive_dir, "*.txt.zip")))
    log.info("discovered %d archives in %s", len(archives), args.archive_dir)

    for archive_path in archives:
        if args.lang:
            langs = [args.lang]
        else:
            langs = _discover_languages(archive_path)
            log.info("archive %s: languages %s", archive_path, langs)

        for lang in langs:
            load_dataset(
                archive_path,
                lang,
                args.db,
                prune_threshold=args.prune_threshold,
                page_size=args.page_size,
                cutoff=args.cutoff,
                force=args.force,
            )


if __name__ == "__main__":
    main()
