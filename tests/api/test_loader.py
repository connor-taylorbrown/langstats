import sqlite3
import zipfile

from langstats.api.loader import init_db, load_dataset
from langstats.api.features import FEATURES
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
        # core tables
        assert "datasets" in tables
        assert "trie_nodes" in tables
        assert "codebook" in tables
        # feature tables
        assert "postings" in tables
        assert "segments" in tables

    def test_datasets_row(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path)
        con = sqlite3.connect(db_path)
        row = con.execute(
            "SELECT archive, lang, loaded_at FROM datasets"
        ).fetchone()
        assert row is not None
        assert row[0] == "en-xx.txt"
        assert row[1] == "xx"
        assert row[2] is not None  # timestamp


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

    def test_force_calls_feature_reload(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)

        con = sqlite3.connect(db_path)
        segs_before = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1"
        ).fetchone()[0]
        con.close()
        assert segs_before > 0

        load_dataset(archive, "xx", db_path, prune_threshold=0.0, force=True)

        con = sqlite3.connect(db_path)
        segs_after = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1"
        ).fetchone()[0]
        con.close()
        # repopulated, not doubled
        assert segs_after == segs_before


# -- Codebook persistence ----------------------------------------------------

class TestCodebookPersistence:
    def test_codebook_table_created(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        assert "codebook" in tables

    def test_codebook_row_count_matches_trie_nodes(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        trie_count = con.execute(
            "SELECT COUNT(*) FROM trie_nodes WHERE dataset_id=1"
        ).fetchone()[0]
        cb_count = con.execute(
            "SELECT COUNT(*) FROM codebook WHERE dataset_id=1"
        ).fetchone()[0]
        assert cb_count == trie_count

    def test_codebook_codes_start_at_one(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        min_code = con.execute(
            "SELECT MIN(code) FROM codebook WHERE dataset_id=1"
        ).fetchone()[0]
        assert min_code == 1

    def test_codebook_codes_contiguous(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        codes = sorted(r[0] for r in con.execute(
            "SELECT code FROM codebook WHERE dataset_id=1"
        ))
        assert codes == list(range(1, len(codes) + 1))

    def test_codebook_suffixes_match_trie_nodes(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        trie_suffixes = {r[0] for r in con.execute(
            "SELECT suffix FROM trie_nodes WHERE dataset_id=1"
        )}
        cb_suffixes = {r[0] for r in con.execute(
            "SELECT suffix FROM codebook WHERE dataset_id=1"
        )}
        assert cb_suffixes == trie_suffixes

    def test_codebook_matches_build_codebook(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)

        # Build reference from same corpus
        config = CorpusConfig(archive=archive, lang="xx", page_size=1000)
        trie = SuffixTrie()
        for page_text in config:
            segs = segment(page_text)
            for offset, open_len, close_off, length in segs:
                content = page_text[offset + open_len:offset + close_off]
                trie.insert_segment(content)
        ref = build_codebook(trie)

        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT code, suffix FROM codebook WHERE dataset_id=1"
        ).fetchall()
        db_mapping = {code: suffix for code, suffix in rows}
        assert db_mapping == ref.code_to_suffix

    def test_postings_codes_subset_of_codebook(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        posting_codes = {r[0] for r in con.execute(
            "SELECT DISTINCT code FROM postings WHERE dataset_id=1"
        )}
        cb_codes = {r[0] for r in con.execute(
            "SELECT code FROM codebook WHERE dataset_id=1"
        )}
        cb_codes.add(UNKNOWN_CODE)
        assert posting_codes <= cb_codes

    def test_force_reload_replaces_codebook(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        rows1 = con.execute(
            "SELECT code, suffix FROM codebook WHERE dataset_id=1 ORDER BY code"
        ).fetchall()
        con.close()

        load_dataset(archive, "xx", db_path, prune_threshold=0.0, force=True)
        con = sqlite3.connect(db_path)
        rows2 = con.execute(
            "SELECT code, suffix FROM codebook WHERE dataset_id=1 ORDER BY code"
        ).fetchall()
        con.close()
        assert rows1 == rows2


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


# -- Feature integration -----------------------------------------------------

class TestFeatureIntegration:
    def test_all_feature_tables_created(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        con = init_db(db_path)
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        for feature in FEATURES:
            # parse CREATE TABLE names from the feature schema
            feature_con = sqlite3.connect(":memory:")
            feature_con.executescript(feature.schema())
            feature_tables = {r[0] for r in feature_con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            feature_con.close()
            assert feature_tables <= tables, (
                f"feature {feature.name!r} tables {feature_tables} "
                f"not in db tables {tables}"
            )
        con.close()

    def test_load_populates_feature_tables(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        # at minimum, the index feature should have rows
        seg_count = con.execute("SELECT COUNT(*) FROM segments").fetchone()[0]
        post_count = con.execute("SELECT COUNT(*) FROM postings").fetchone()[0]
        assert seg_count > 0
        assert post_count > 0
        con.close()

    def test_force_clears_feature_tables(self, tmp_path):
        db_path = _connect(tmp_path)
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)

        con = sqlite3.connect(db_path)
        segs_before = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1"
        ).fetchone()[0]
        con.close()

        load_dataset(archive, "xx", db_path, prune_threshold=0.0, force=True)

        con = sqlite3.connect(db_path)
        segs_after = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1"
        ).fetchone()[0]
        con.close()
        # same count means it was cleared and repopulated, not doubled
        assert segs_after == segs_before
