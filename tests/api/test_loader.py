import logging
import sqlite3
import zipfile

from langstats.api.loader import load_dataset
from langstats.trie.encoding import build_codebook, UNKNOWN_CODE
from langstats.trie.nodes import SuffixTrie
from langstats.segmentation.segment import segment
from langstats.analysis.corpus import CorpusConfig


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


def _connect(tmp_path):
    db_path = str(tmp_path / "test.db")
    return db_path


CORPUS = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]


# -- Schema creation --------------------------------------------------------

class TestSchemaCreation:
    def test_creates_tables(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path)
        con = sqlite3.connect(db_path)
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        assert "datasets" in tables
        assert "trie_nodes" in tables
        assert "postings" in tables
        assert "segments" in tables

    def test_datasets_row(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, page_size=500)
        con = sqlite3.connect(db_path)
        row = con.execute(
            "SELECT archive, lang, page_size, loaded_at FROM datasets"
        ).fetchone()
        assert row is not None
        assert row[0] == "en-xx.txt"
        assert row[1] == "xx"
        assert row[2] == 500
        assert row[3] is not None  # timestamp


# -- Trie node persistence --------------------------------------------------

class TestTrieNodePersistence:
    def test_nodes_match_trie(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)

        # Build reference trie from same corpus
        config = CorpusConfig(archive=archive, lang="xx", page_size=1000)
        trie = SuffixTrie()
        for page_text in config:
            segs = segment(page_text)
            for offset, open_len, close_off, length in segs:
                content = page_text[offset + open_len:offset + close_off]
                trie.insert_segment(content)
        cb = build_codebook(trie)

        con = sqlite3.connect(db_path)
        db_suffixes = {r[0] for r in con.execute(
            "SELECT suffix FROM trie_nodes WHERE dataset_id=1"
        )}
        assert db_suffixes == set(cb.suffix_to_code.keys())

    def test_visit_counts_positive(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT visit_count FROM trie_nodes WHERE dataset_id=1"
        ).fetchall()
        assert len(rows) > 0
        assert all(r[0] > 0 for r in rows)

    def test_depth_matches_suffix_length(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT suffix, depth FROM trie_nodes WHERE dataset_id=1"
        ).fetchall()
        assert all(len(suffix) == depth for suffix, depth in rows)

    def test_sorted_order_is_lexicographic(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)

        con = sqlite3.connect(db_path)
        db_order = [r[0] for r in con.execute(
            "SELECT suffix FROM trie_nodes WHERE dataset_id=1 ORDER BY suffix"
        )]
        assert db_order == sorted(db_order)


# -- Postings and segments ---------------------------------------------------

class TestPostingsAndSegments:
    def test_segments_populated(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        count = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1"
        ).fetchone()[0]
        assert count > 0

    def test_postings_reference_valid_codes(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)

        # Build the set of valid codes from trie_nodes
        suffixes = [r[0] for r in con.execute(
            "SELECT suffix FROM trie_nodes WHERE dataset_id=1 ORDER BY suffix"
        )]
        valid_codes = {i + 1 for i in range(len(suffixes))}
        valid_codes.add(UNKNOWN_CODE)

        posting_codes = {r[0] for r in con.execute(
            "SELECT DISTINCT code FROM postings WHERE dataset_id=1"
        )}
        assert posting_codes <= valid_codes

    def test_segments_have_page_and_line(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT page, line FROM segments WHERE dataset_id=1"
        ).fetchall()
        assert len(rows) > 0
        for page, line in rows:
            assert page >= 0
            assert line >= 0

    def test_segments_have_punctuation(self, tmp_path):
        db_path = _connect(tmp_path)
        # "Hello, world." has closing punctuation on segments
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT open_punc, close_punc FROM segments WHERE dataset_id=1"
        ).fetchall()
        assert len(rows) > 0
        # At least some segments should have non-empty closing punctuation
        close_puncs = [r[1] for r in rows]
        assert any(cp != "" for cp in close_puncs)

    def test_segment_content_nonempty(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        empties = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1 AND content=''"
        ).fetchone()[0]
        assert empties == 0


# -- Skip logic --------------------------------------------------------------

class TestSkipLogic:
    def test_skips_existing_dataset(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path)
        load_dataset(archive, "xx", db_path)
        con = sqlite3.connect(db_path)
        count = con.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        assert count == 1

    def test_force_reloads(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path)
        con = sqlite3.connect(db_path)
        ts1 = con.execute("SELECT loaded_at FROM datasets").fetchone()[0]
        con.close()

        load_dataset(archive, "xx", db_path, force=True)
        con = sqlite3.connect(db_path)
        ts2 = con.execute("SELECT loaded_at FROM datasets").fetchone()[0]
        count = con.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        con.close()
        assert count == 1
        assert ts2 >= ts1


# -- Multiple languages ------------------------------------------------------

class TestMultipleLanguages:
    def test_loads_both_languages(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "en", db_path)
        load_dataset(archive, "xx", db_path)
        con = sqlite3.connect(db_path)
        count = con.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        assert count == 2

    def test_lang_filter(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path)
        con = sqlite3.connect(db_path)
        langs = [r[0] for r in con.execute("SELECT lang FROM datasets")]
        assert langs == ["xx"]


# -- Page-size reconciliation ------------------------------------------------

class TestPageSizeReconciliation:
    def test_second_lang_inherits_page_size(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "en", db_path, page_size=500)
        load_dataset(archive, "xx", db_path, page_size=999)
        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT lang, page_size FROM datasets ORDER BY id"
        ).fetchall()
        assert rows[0] == ("en", 500)
        assert rows[1] == ("xx", 500)  # reconciled to first

    def test_same_page_size_no_warning(self, tmp_path, caplog):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "en", db_path, page_size=500)
        with caplog.at_level(logging.WARNING):
            load_dataset(archive, "xx", db_path, page_size=500)
        assert "page_size" not in caplog.text

    def test_different_page_size_warns(self, tmp_path, caplog):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "en", db_path, page_size=500)
        with caplog.at_level(logging.WARNING):
            load_dataset(archive, "xx", db_path, page_size=999)
        assert "page_size" in caplog.text

    def test_force_reload_does_not_match_own_row(self, tmp_path):
        """Regression: reconciliation must ignore the row for this language,
        otherwise force-reloading the sole language with a new page_size is
        silently blocked by its own stale row."""
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        # Only one language loaded — no sibling to constrain page_size
        load_dataset(archive, "xx", db_path, page_size=500)
        load_dataset(archive, "xx", db_path, page_size=999, force=True)
        con = sqlite3.connect(db_path)
        row = con.execute(
            "SELECT page_size FROM datasets WHERE archive='en-xx.txt' AND lang='xx'"
        ).fetchone()
        assert row[0] == 999  # should adopt the new value, not the stale 500
