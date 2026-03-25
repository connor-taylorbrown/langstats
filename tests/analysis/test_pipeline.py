import zipfile
import numpy as np
from langstats.analysis.corpus import CorpusConfig
from langstats.analysis.pipeline import (
    build_corpus_trie,
    build_transition_matrix,
    encode_corpus,
)
from langstats.analysis.trie_frame import trie_to_frame
from langstats.segmentation.segment import segment
from langstats.trie.counting import build_trie
from langstats.trie.encoding import build_codebook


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


class TestEncodeCorpusYieldsTuples:
    def test_yields_segment_tuples(self, tmp_path):
        xx = ["Hello.", "World."]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        results = list(encode_corpus(config, cb))
        assert len(results) > 0
        for page, line, content, open_punc, close_punc, codes in results:
            assert isinstance(page, int)
            assert isinstance(line, int)
            assert isinstance(content, str)
            assert isinstance(open_punc, str)
            assert isinstance(close_punc, str)
            assert isinstance(codes, list)


class TestEncodeCorpusLineNumbers:
    def test_lines_increment_per_newline(self, tmp_path):
        xx = ["alpha", "beta", "gamma"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        results = list(encode_corpus(config, cb))
        lines = [(page, line) for page, line, *_ in results]
        # All on page 0; one segment per line
        assert lines == [(0, 0), (0, 1), (0, 2)]

    def test_multi_page_resets_line(self, tmp_path):
        xx = ["first", "second"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=1)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        results = list(encode_corpus(config, cb))
        lines = [(page, line) for page, line, *_ in results]
        assert lines == [(0, 0), (1, 0)]

    def test_page_number_from_enumerate(self, tmp_path):
        xx = [f"line{i}" for i in range(6)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=2)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        results = list(encode_corpus(config, cb))
        pages = [page for page, *_ in results]
        assert pages == [0, 0, 1, 1, 2, 2]


class TestEncodeCorpusPunctuation:
    def test_captures_closing_punctuation(self, tmp_path):
        xx = ["Hello, world."]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        results = list(encode_corpus(config, cb))
        close_puncs = [close_punc for _, _, _, _, close_punc, _ in results]
        # At least the last segment should have punctuation (period + newline)
        assert any(cp != "" for cp in close_puncs)

    def test_opening_punctuation(self, tmp_path):
        # Left double quotation mark is an opening rule
        xx = ['\u201cHello\u201d']
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        results = list(encode_corpus(config, cb))
        open_puncs = [open_punc for _, _, _, open_punc, _, _ in results]
        assert any(op != "" for op in open_puncs)


class TestEncodeCorpusCodesValid:
    def test_all_codes_in_range(self, tmp_path):
        xx = ["Hello, world.", "How are you?", "Fine, thanks."]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        max_code = (1 << cb.width) - 1
        for *_, codes in encode_corpus(config, cb):
            for code in codes:
                assert 0 <= code <= max_code


class TestEncodeCorpusRespectsCutoff:
    def test_cutoff_limits_output(self, tmp_path):
        xx = [f"line{i}." for i in range(20)]
        archive = _make_archive(tmp_path, xx, xx)
        full_config = CorpusConfig(archive=archive, lang="xx", page_size=5)
        trie = build_corpus_trie(full_config)
        cb = build_codebook(trie)
        full_results = list(encode_corpus(full_config, cb))
        cut_config = CorpusConfig(archive=archive, lang="xx", page_size=5, cutoff=1)
        cut_results = list(encode_corpus(cut_config, cb))
        assert len(cut_results) < len(full_results)
        assert len(cut_results) > 0


class TestTransitionMatrixShape:
    def test_shape(self, tmp_path):
        xx = ["Hello, world.", "How are you?"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        matrix = build_transition_matrix(config, cb)
        n = 1 << cb.width
        assert matrix.shape == (n, n)


class TestTransitionMatrixEmptyCorpus:
    def test_zero_matrix(self, tmp_path):
        archive = tmp_path / "en-xx.txt.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("OpenSubtitles.en-xx.en", "")
            zf.writestr("OpenSubtitles.en-xx.xx", "")
        config = CorpusConfig(archive=str(archive), lang="xx", page_size=10)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        matrix = build_transition_matrix(config, cb)
        assert matrix.shape == (1, 1)
        assert matrix.sum() == 0


class TestTransitionMatrixSingleCode:
    def test_no_transitions(self, tmp_path):
        # Single char per segment -> one code per segment -> no transitions
        xx = ["a", "b", "c"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        matrix = build_transition_matrix(config, cb)
        assert matrix.sum() == 0


class TestTransitionMatrixTwoCode:
    def test_single_transition(self, tmp_path):
        # "ab" with trie that has root->a and root->b -> codes [a, b]
        # Only matrix[code_a, code_b] should be 1
        xx = ["ab"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        # Encode to find the actual codes
        codes = list(encode_corpus(config, cb))[0][5]
        assert len(codes) == 2
        matrix = build_transition_matrix(config, cb)
        assert matrix[codes[0], codes[1]] == 1
        assert matrix.sum() == 1


class TestTransitionMatrixRepeated:
    def test_accumulates(self, tmp_path):
        # Four identical segments, each encoding to [a, b] with single-char codebook
        xx = ["ab", "ab", "ab", "ab"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        # Build codebook with only single chars so "ab" -> [code_a, code_b]
        from langstats.trie.nodes import SuffixTrie
        from langstats.trie.encoding import encode_segment
        trie = SuffixTrie()
        trie.insert_segment("a")
        trie.insert_segment("b")
        cb = build_codebook(trie)
        codes = encode_segment("ab", cb)
        assert len(codes) == 2
        matrix = build_transition_matrix(config, cb)
        assert matrix[codes[0], codes[1]] == 4


class TestTransitionMatrixNoCrossSegment:
    def test_no_cross_segment(self, tmp_path):
        # Two segments on separate lines; last code of seg 1 should NOT
        # transition to first code of seg 2
        xx = ["ab", "cd"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        all_codes = [codes for *_, codes in encode_corpus(config, cb)]
        seg1_last = all_codes[0][-1]
        seg2_first = all_codes[1][0]
        matrix = build_transition_matrix(config, cb)
        # Each segment has one a->b transition, total 2
        assert matrix.sum() == 2
        # No cross-segment transition
        assert matrix[seg1_last, seg2_first] == 0


class TestTransitionMatrixSelfTransition:
    def test_self_transition(self, tmp_path):
        # Content that encodes to [a, a, a] -> matrix[a, a] == 2
        # Use "aaa" with a trie that only has root->a
        # Encoding: a miss at root -> create a. Then "aaa" encodes as [a, a, a]
        xx = ["aaa"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        # Prune to keep only root->a so encoding produces [a, a, a]
        from langstats.trie.pruning import prune
        pruned = prune(trie, 0.99)
        cb = build_codebook(pruned)
        codes = list(encode_corpus(config, cb))[0][5]
        # Verify encoding is [a, a, a] (3 single-char codes)
        assert len(codes) == 3
        assert codes[0] == codes[1] == codes[2]
        matrix = build_transition_matrix(config, cb)
        assert matrix[codes[0], codes[0]] == 2


class TestTransitionMatrixDtype:
    def test_integer_dtype(self, tmp_path):
        xx = ["Hello."]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        trie = build_corpus_trie(config)
        cb = build_codebook(trie)
        matrix = build_transition_matrix(config, cb)
        assert np.issubdtype(matrix.dtype, np.integer)
