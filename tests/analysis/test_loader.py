import pytest
from langstats.analysis.loader import segment_file, encode_file
from langstats.trie.nodes import SuffixTrie
from langstats.trie.encoding import build_codebook


@pytest.fixture
def text_file(tmp_path):
    def _write(content, name="test.txt"):
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return str(path)
    return _write


class TestSegmentFile:
    def test_round_trip(self, text_file):
        text = "Hello. World."
        path = text_file(text)
        df = segment_file(path)
        reconstructed = "".join(df["open"] + df["phrase"] + df["close"])
        assert reconstructed == text

    def test_columns(self, text_file):
        path = text_file("Hello.")
        df = segment_file(path)
        assert list(df.columns) == ["offset", "open", "phrase", "close"]

    def test_empty_file(self, text_file):
        path = text_file("")
        df = segment_file(path)
        assert len(df) == 0
        assert list(df.columns) == ["offset", "open", "phrase", "close"]

    def test_utf8_hebrew(self, text_file):
        text = "\u05e9\u05dc\u05d5\u05dd. \u05e2\u05d5\u05dc\u05dd."
        path = text_file(text)
        df = segment_file(path)
        assert len(df) == 2

    def test_offset_column(self, text_file):
        text = "A. B."
        path = text_file(text)
        df = segment_file(path)
        assert df["offset"].iloc[0] == 0
        assert df["offset"].iloc[1] == 3


class TestEncodeFile:
    def test_columns(self, text_file):
        path = text_file("Hello. World.")
        trie = SuffixTrie()
        trie.insert_segment("Hello")
        trie.insert_segment("World")
        cb = build_codebook(trie)
        df = encode_file(path, cb)
        assert list(df.columns) == ["offset", "open", "phrase", "close", "codes"]

    def test_round_trip(self, text_file):
        text = "Hello. World."
        path = text_file(text)
        trie = SuffixTrie()
        trie.insert_segment("Hello")
        trie.insert_segment("World")
        cb = build_codebook(trie)
        df = encode_file(path, cb)
        reconstructed = "".join(df["open"] + df["phrase"] + df["close"])
        assert reconstructed == text
        for codes in df["codes"]:
            assert isinstance(codes, list)
            assert len(codes) > 0
