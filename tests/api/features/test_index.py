import sqlite3
import zipfile

from langstats.api.loader import load_dataset
from langstats.api.features.index import IndexFeature
from langstats.trie.encoding import UNKNOWN_CODE


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


CORPUS = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]


# -- Index load (migrated from TestPostingsAndSegments) ----------------------

class TestIndexLoad:
    def test_segments_populated(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        count = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1"
        ).fetchone()[0]
        assert count > 0

    def test_postings_reference_valid_codes(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        valid_codes = {r[0] for r in con.execute(
            "SELECT code FROM codebook WHERE dataset_id=1"
        )}
        valid_codes.add(UNKNOWN_CODE)
        posting_codes = {r[0] for r in con.execute(
            "SELECT DISTINCT code FROM postings WHERE dataset_id=1"
        )}
        assert posting_codes <= valid_codes

    def test_segments_have_line(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT line FROM segments WHERE dataset_id=1"
        ).fetchall()
        assert len(rows) > 0
        for (line,) in rows:
            assert line >= 0

    def test_segments_have_punctuation(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        rows = con.execute(
            "SELECT open_punc, close_punc FROM segments WHERE dataset_id=1"
        ).fetchall()
        assert len(rows) > 0
        close_puncs = [r[1] for r in rows]
        assert any(cp != "" for cp in close_puncs)

    def test_segment_content_nonempty(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        empties = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1 AND content=''"
        ).fetchone()[0]
        assert empties == 0


# -- Index reload ------------------------------------------------------------

class TestIndexReload:
    def _load_one(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        return db_path

    def test_reload_clears_segments(self, tmp_path):
        db_path = self._load_one(tmp_path)
        con = sqlite3.connect(db_path)
        feature = IndexFeature()
        feature.reload(con, dataset_id=1)
        con.commit()
        count = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=1"
        ).fetchone()[0]
        assert count == 0

    def test_reload_clears_postings(self, tmp_path):
        db_path = self._load_one(tmp_path)
        con = sqlite3.connect(db_path)
        feature = IndexFeature()
        feature.reload(con, dataset_id=1)
        con.commit()
        count = con.execute(
            "SELECT COUNT(*) FROM postings WHERE dataset_id=1"
        ).fetchone()[0]
        assert count == 0

    def test_reload_preserves_other_dataset(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "en", db_path, prune_threshold=0.0)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)

        con = sqlite3.connect(db_path)
        feature = IndexFeature()
        feature.reload(con, dataset_id=1)
        con.commit()

        # dataset_id=2 should survive
        count = con.execute(
            "SELECT COUNT(*) FROM segments WHERE dataset_id=2"
        ).fetchone()[0]
        assert count > 0

    def test_reload_then_load_repopulates(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)

        con = sqlite3.connect(db_path)
        rows_before = con.execute(
            "SELECT segment_id, content FROM segments WHERE dataset_id=1 ORDER BY segment_id"
        ).fetchall()
        con.close()

        # force reload repopulates via orchestrator
        load_dataset(archive, "xx", db_path, prune_threshold=0.0, force=True)

        con = sqlite3.connect(db_path)
        rows_after = con.execute(
            "SELECT segment_id, content FROM segments WHERE dataset_id=1 ORDER BY segment_id"
        ).fetchall()
        con.close()

        assert rows_before == rows_after
