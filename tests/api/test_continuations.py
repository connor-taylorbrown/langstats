import sqlite3
import zipfile

from langstats.api.loader import load_dataset
from langstats.api.store import build_codebook_from_rows, lru_continuations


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


def _setup(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT code, suffix FROM codebook WHERE dataset_id=1 ORDER BY code"
    ).fetchall()
    cb = build_codebook_from_rows(rows)
    return con, cb, 1  # con, codebook, dataset_id


def _raw_query(con, dataset_id, buffer):
    if buffer == "":
        rows = con.execute(
            "SELECT suffix FROM trie_nodes"
            " WHERE dataset_id=? ORDER BY suffix",
            (dataset_id,),
        ).fetchall()
    else:
        rows = con.execute(
            "SELECT suffix FROM trie_nodes"
            " WHERE dataset_id=? AND suffix > ? AND suffix < ? || X'FF'"
            " ORDER BY suffix",
            (dataset_id, buffer, buffer),
        ).fetchall()
    return [r[0] for r in rows]


class TestContinuationsBasic:
    def test_returns_subtree(self, tmp_path):
        con, cb, did = _setup(tmp_path)
        results = _raw_query(con, did, "t")
        # Should contain 'th', 'the', etc. — everything starting with 't'
        assert len(results) > 0
        assert all(s.startswith("t") and s != "t" for s in results)

    def test_deep_subtree(self, tmp_path):
        con, cb, did = _setup(tmp_path)
        results = _raw_query(con, did, "th")
        assert all(s.startswith("th") and s != "th" for s in results)

    def test_no_continuations(self, tmp_path):
        con, cb, did = _setup(tmp_path)
        # Find a leaf node (suffix with no extensions)
        all_suffixes = set(cb.suffix_to_code.keys())
        leaf = None
        for s in sorted(all_suffixes, key=len, reverse=True):
            extensions = [x for x in all_suffixes if x.startswith(s) and x != s]
            if not extensions:
                leaf = s
                break
        assert leaf is not None
        results = _raw_query(con, did, leaf)
        assert results == []

    def test_buffer_not_in_trie(self, tmp_path):
        con, cb, did = _setup(tmp_path)
        results = _raw_query(con, did, "zzz")
        assert results == []

    def test_empty_buffer(self, tmp_path):
        con, cb, did = _setup(tmp_path)
        results = _raw_query(con, did, "")
        assert set(results) == set(cb.suffix_to_code.keys())


class TestContinuationCodes:
    def test_codes_match_codebook(self, tmp_path):
        con, cb, did = _setup(tmp_path)
        suffixes = _raw_query(con, did, "t")
        for s in suffixes:
            assert s in cb.suffix_to_code


# -- LRU decorator -----------------------------------------------------------

class TestContinuationDecorator:
    def test_decorator_transparent(self, tmp_path):
        con, cb, did = _setup(tmp_path)

        def raw(dataset_id, buffer):
            return _raw_query(con, dataset_id, buffer)

        get_cont = lru_continuations(maxsize=128)(raw)
        result = get_cont(did, "t", cb.suffix_to_code)

        # Compare with manual resolution
        expected_suffixes = _raw_query(con, did, "t")
        assert [c.suffix for c in result] == expected_suffixes
        assert all(c.code == cb.suffix_to_code[c.suffix] for c in result)

    def test_cache_hit(self, tmp_path):
        con, cb, did = _setup(tmp_path)

        def raw(dataset_id, buffer):
            return _raw_query(con, dataset_id, buffer)

        get_cont = lru_continuations(maxsize=128)(raw)
        get_cont(did, "t", cb.suffix_to_code)
        get_cont(did, "t", cb.suffix_to_code)
        info = get_cont.cache_info()
        assert info.hits == 1
        assert info.misses == 1

    def test_cache_miss_on_different_buffer(self, tmp_path):
        con, cb, did = _setup(tmp_path)

        def raw(dataset_id, buffer):
            return _raw_query(con, dataset_id, buffer)

        get_cont = lru_continuations(maxsize=128)(raw)
        get_cont(did, "t", cb.suffix_to_code)
        get_cont(did, "s", cb.suffix_to_code)
        info = get_cont.cache_info()
        assert info.misses == 2

    def test_maxsize_eviction(self, tmp_path):
        con, cb, did = _setup(tmp_path)
        def raw(dataset_id, buffer):
            return _raw_query(con, dataset_id, buffer)

        get_cont = lru_continuations(maxsize=2)(raw)
        get_cont(did, "a", cb.suffix_to_code)
        get_cont(did, "b", cb.suffix_to_code)
        get_cont(did, "c", cb.suffix_to_code)
        info = get_cont.cache_info()
        assert info.misses == 3
        assert info.currsize == 2
