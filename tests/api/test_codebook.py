import sqlite3
import zipfile

from langstats.api.loader import load_dataset
from langstats.api.store import build_codebook_from_rows
from langstats.trie.encoding import build_codebook
from langstats.trie.nodes import SuffixTrie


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


def _load_and_query(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT code, suffix FROM codebook WHERE dataset_id=1 ORDER BY code"
    ).fetchall()
    con.close()
    return rows, archive


class TestCodebookFromRows:
    def test_code_suffix_pairs_match_build_codebook(self, tmp_path):
        rows, archive = _load_and_query(tmp_path)
        cb = build_codebook_from_rows(rows)

        from langstats.analysis.corpus import CorpusConfig
        from langstats.segmentation.segment import segment

        config = CorpusConfig(archive=archive, lang="xx", page_size=1000)
        trie = SuffixTrie()
        for page_text in config:
            segs = segment(page_text)
            for offset, open_len, close_off, length in segs:
                content = page_text[offset + open_len:offset + close_off]
                trie.insert_segment(content)
        ref = build_codebook(trie)

        assert cb.code_to_suffix == ref.code_to_suffix
        assert cb.suffix_to_code == ref.suffix_to_code

    def test_width_matches(self, tmp_path):
        rows, archive = _load_and_query(tmp_path)
        cb = build_codebook_from_rows(rows)

        from langstats.analysis.corpus import CorpusConfig
        from langstats.segmentation.segment import segment

        config = CorpusConfig(archive=archive, lang="xx", page_size=1000)
        trie = SuffixTrie()
        for page_text in config:
            segs = segment(page_text)
            for offset, open_len, close_off, length in segs:
                content = page_text[offset + open_len:offset + close_off]
                trie.insert_segment(content)
        ref = build_codebook(trie)
        assert cb.width == ref.width

    def test_max_len_matches(self, tmp_path):
        rows, archive = _load_and_query(tmp_path)
        cb = build_codebook_from_rows(rows)

        from langstats.analysis.corpus import CorpusConfig
        from langstats.segmentation.segment import segment

        config = CorpusConfig(archive=archive, lang="xx", page_size=1000)
        trie = SuffixTrie()
        for page_text in config:
            segs = segment(page_text)
            for offset, open_len, close_off, length in segs:
                content = page_text[offset + open_len:offset + close_off]
                trie.insert_segment(content)
        ref = build_codebook(trie)
        assert cb.max_len == ref.max_len

    def test_empty_trie(self, tmp_path):
        cb = build_codebook_from_rows([])
        assert cb.width == 0
        assert cb.code_to_suffix == {}
        assert cb.suffix_to_code == {}


class TestCodebookOrderInvariant:
    def test_order_matches_build_codebook(self, tmp_path):
        rows, archive = _load_and_query(tmp_path)
        cb = build_codebook_from_rows(rows)

        from langstats.analysis.corpus import CorpusConfig
        from langstats.segmentation.segment import segment

        config = CorpusConfig(archive=archive, lang="xx", page_size=1000)
        trie = SuffixTrie()
        for page_text in config:
            segs = segment(page_text)
            for offset, open_len, close_off, length in segs:
                content = page_text[offset + open_len:offset + close_off]
                trie.insert_segment(content)
        ref = build_codebook(trie)

        # Code-to-suffix in code order should match
        cb_order = [cb.code_to_suffix[c] for c in sorted(cb.code_to_suffix)]
        ref_order = [ref.code_to_suffix[c] for c in sorted(ref.code_to_suffix)]
        assert cb_order == ref_order

    def test_deterministic_across_loads(self, tmp_path):
        db_path = str(tmp_path / "test.db")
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

        cb1 = build_codebook_from_rows(rows1)
        cb2 = build_codebook_from_rows(rows2)
        assert cb1.code_to_suffix == cb2.code_to_suffix
        assert cb1.suffix_to_code == cb2.suffix_to_code
