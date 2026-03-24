import zipfile
from langstats.analysis.corpus import CorpusConfig
from langstats.analysis.pipeline import build_corpus_trie
from langstats.analysis.trie_frame import trie_to_frame
from langstats.segmentation.segment import segment
from langstats.trie.counting import build_trie


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


class TestEmptyFile:
    def test_empty_file(self, tmp_path):
        archive = tmp_path / "en-xx.txt.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("OpenSubtitles.en-xx.en", "")
            zf.writestr("OpenSubtitles.en-xx.xx", "")
        config = CorpusConfig(archive=str(archive), lang="xx", page_size=10)
        trie = build_corpus_trie(config)
        assert trie.root.children == {}


class TestSinglePageMatchesDirect:
    def test_single_page_trie_matches_direct(self, tmp_path):
        xx = ["Hello, world.", "How are you?", "Fine, thanks.", "Goodbye.", "See you."]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        pipeline_trie = build_corpus_trie(config)

        full_text = "\n".join(xx) + "\n"
        direct_trie = build_trie(full_text, segment(full_text))

        df_pipeline = trie_to_frame(pipeline_trie)
        df_direct = trie_to_frame(direct_trie)

        p = dict(zip(df_pipeline["suffix"], df_pipeline["visit_count"]))
        d = dict(zip(df_direct["suffix"], df_direct["visit_count"]))
        assert p == d


class TestMultiPageMatchesDirect:
    def test_multi_page_trie_matches_direct(self, tmp_path):
        xx = ["Hello, world.", "How are you?", "Fine, thanks.", "Goodbye.", "See you."]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=2)
        pipeline_trie = build_corpus_trie(config)

        full_text = "\n".join(xx) + "\n"
        direct_trie = build_trie(full_text, segment(full_text))

        df_pipeline = trie_to_frame(pipeline_trie)
        df_direct = trie_to_frame(direct_trie)

        p = dict(zip(df_pipeline["suffix"], df_pipeline["visit_count"]))
        d = dict(zip(df_direct["suffix"], df_direct["visit_count"]))
        assert p == d


class TestPageBoundary:
    def test_no_cross_contamination(self, tmp_path):
        # "alpha" on page 1, "beta" on page 2 — no "a\nb" suffix should exist
        xx = ["alpha", "beta"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=1)
        trie = build_corpus_trie(config)
        df = trie_to_frame(trie)
        suffixes = set(df["suffix"])
        # newline is a segment boundary, so no suffix should span both words
        for s in suffixes:
            assert "a\nb" not in s


class TestAccumulatesAcrossPages:
    def test_trie_accumulates_across_pages(self, tmp_path):
        xx = ["ab", "ab", "ab", "ab"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=1)
        trie = build_corpus_trie(config)
        # "ab" inserted 4 times across 4 pages
        # Each "ab" on its own: first time a miss, b miss. Second time a hit, ab created.
        # Across 4 segments: a should accumulate visits
        a = trie.root.children.get("a")
        assert a is not None
        assert a.visit_count > 1
