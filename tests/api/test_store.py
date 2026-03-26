import math
import sqlite3
import zipfile

from langstats.api.store import build_codebook_from_rows, SqliteStore, Continuation
from langstats.api.loader import load_dataset
from langstats.trie.encoding import build_codebook
from langstats.trie.nodes import SuffixTrie
from langstats.segmentation.segment import segment
from langstats.analysis.corpus import CorpusConfig


class TestBuildCodebookFromRows:
    def test_reads_code_suffix_pairs(self):
        rows = [(1, "a"), (2, "b"), (3, "ab")]
        cb = build_codebook_from_rows(rows)
        assert cb.code_to_suffix == {1: "a", 2: "b", 3: "ab"}
        assert cb.suffix_to_code == {"a": 1, "b": 2, "ab": 3}

    def test_preserves_code_assignment(self):
        # Codes are not sequential — should preserve the input codes
        rows = [(5, "x"), (10, "y"), (15, "xy")]
        cb = build_codebook_from_rows(rows)
        assert cb.code_to_suffix[5] == "x"
        assert cb.code_to_suffix[10] == "y"
        assert cb.code_to_suffix[15] == "xy"
        assert cb.suffix_to_code["x"] == 5

    def test_width_calculation(self):
        # 3 codes + 1 unknown = 4 -> ceil(log2(4)) = 2
        rows = [(1, "a"), (2, "b"), (3, "c")]
        cb = build_codebook_from_rows(rows)
        assert cb.width == math.ceil(math.log2(4))

        # 4 codes + 1 unknown = 5 -> ceil(log2(5)) = 3
        rows = [(1, "a"), (2, "b"), (3, "c"), (4, "d")]
        cb = build_codebook_from_rows(rows)
        assert cb.width == math.ceil(math.log2(5))

    def test_empty_rows(self):
        cb = build_codebook_from_rows([])
        assert cb.width == 0
        assert cb.code_to_suffix == {}
        assert cb.suffix_to_code == {}
        assert cb.max_len == 0


# -- Helpers for SqliteStore tests -------------------------------------------

CORPUS = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


def _load_db(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    return con


# -- SqliteStore codebook ---------------------------------------------------

class TestSqliteStoreCodebook:
    def test_returns_codebook(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        cb = store.codebook(1)
        assert len(cb.suffix_to_code) > 0
        assert "t" in cb.suffix_to_code  # common suffix

    def test_matches_build_codebook(self, tmp_path):
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        db_path = str(tmp_path / "test.db")
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        store = SqliteStore(con)

        cb_from_store = store.codebook(1)

        # Build reference
        config = CorpusConfig(archive=archive, lang="xx", page_size=1000)
        trie = SuffixTrie()
        for page_text in config:
            segs = segment(page_text)
            for offset, open_len, close_off, length in segs:
                content = page_text[offset + open_len:offset + close_off]
                trie.insert_segment(content)
        ref = build_codebook(trie)
        assert cb_from_store.code_to_suffix == ref.code_to_suffix


# -- SqliteStore continuations -----------------------------------------------

class TestSqliteStoreContinuations:
    def test_returns_subtree(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        cb = store.codebook(1)
        results = store.continuations(1, "th", cb.suffix_to_code)
        assert len(results) > 0
        for cont in results:
            assert isinstance(cont, Continuation)
            assert cont.suffix.startswith("th")

    def test_empty_buffer(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        cb = store.codebook(1)
        results = store.continuations(1, "", cb.suffix_to_code)
        assert len(results) == len(cb.suffix_to_code)

    def test_ordered_by_code(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        cb = store.codebook(1)
        results = store.continuations(1, "", cb.suffix_to_code)
        codes = [cont.code for cont in results]
        assert codes == sorted(codes), "continuations should be ordered by code"

    def test_leaf_buffer(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        cb = store.codebook(1)
        # Use a suffix that's a leaf (no extensions)
        # "the " has a trailing space and is likely a leaf
        # If not, we just check the result is shorter than all suffixes
        results = store.continuations(1, "zzzzz", cb.suffix_to_code)
        assert results == []


# -- SqliteStore clusters ----------------------------------------------------

class TestSqliteStoreClusters:
    def test_returns_dict(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        result = store.clusters(1)
        assert isinstance(result, dict)

    def test_nonempty_with_default_embeddings(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        result = store.clusters(1)
        # Default load uses args=None, embedding feature uses defaults
        assert len(result) > 0

    def test_empty_for_nonexistent_dataset(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        result = store.clusters(999)
        assert result == {}


# -- SqliteStore neighbors ---------------------------------------------------

class TestSqliteStoreNeighbors:
    def test_returns_grouped_dict(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        # Get a code that has neighbors
        code = con.execute(
            "SELECT DISTINCT code FROM neighbors WHERE dataset_id=1 LIMIT 1"
        ).fetchone()[0]
        result = store.neighbors(1, [code], k=5, min_sim=0.0)
        assert isinstance(result, dict)
        assert code in result
        assert len(result[code]) > 0
        neighbor, sim = result[code][0]
        assert isinstance(neighbor, int)
        assert isinstance(sim, float)

    def test_respects_min_sim(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        code = con.execute(
            "SELECT DISTINCT code FROM neighbors WHERE dataset_id=1 LIMIT 1"
        ).fetchone()[0]
        result = store.neighbors(1, [code], k=100, min_sim=0.99)
        for bucket in result.values():
            for _, sim in bucket:
                assert sim >= 0.99

    def test_respects_k(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        code = con.execute(
            "SELECT DISTINCT code FROM neighbors WHERE dataset_id=1 LIMIT 1"
        ).fetchone()[0]
        result = store.neighbors(1, [code], k=1, min_sim=0.0)
        for bucket in result.values():
            assert len(bucket) <= 1

    def test_empty_codes(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        result = store.neighbors(1, [], k=5, min_sim=0.0)
        assert result == {}

    def test_empty_for_nonexistent_dataset(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        result = store.neighbors(999, [1, 2], k=5, min_sim=0.0)
        assert result == {}


# -- SqliteStore segments ----------------------------------------------------

class TestSqliteStoreSegments:
    def test_returns_segment_rows(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        result = store.segments(1, 0)
        assert len(result) > 0
        for seg in result:
            assert "content" in seg
            assert "open_punc" in seg
            assert "close_punc" in seg

    def test_nonexistent_line(self, tmp_path):
        con = _load_db(tmp_path)
        store = SqliteStore(con)
        result = store.segments(1, 99999)
        assert result == []
