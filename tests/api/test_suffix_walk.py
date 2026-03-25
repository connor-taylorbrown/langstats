from langstats.api.walk import suffix_walk, CommittedCode, BufferState
from langstats.trie.encoding import build_codebook, encode_segment, UNKNOWN_CODE
from langstats.trie.nodes import SuffixTrie


class TestSuffixWalkBasic:
    def test_single_known_char(self):
        s2c = {"a": 1}
        committed, buf = suffix_walk("a", s2c)
        assert committed == []
        assert buf == BufferState(text="a", code=1, offset=0)

    def test_two_chars_extend(self):
        s2c = {"a": 1, "ab": 2}
        committed, buf = suffix_walk("ab", s2c)
        assert committed == []
        assert buf == BufferState(text="ab", code=2, offset=0)

    def test_two_chars_break(self):
        s2c = {"a": 1, "b": 2}
        committed, buf = suffix_walk("ab", s2c)
        assert committed == [CommittedCode(code=1, suffix="a", offset=0, length=1)]
        assert buf == BufferState(text="b", code=2, offset=1)


class TestSuffixWalkCommit:
    def test_full_consumption(self):
        # Codebook with only single chars — every char breaks the previous
        s2c = {"a": 1, "b": 2, "c": 3}
        committed, buf = suffix_walk("abc", s2c)
        assert committed == [
            CommittedCode(code=1, suffix="a", offset=0, length=1),
            CommittedCode(code=2, suffix="b", offset=1, length=1),
        ]
        assert buf == BufferState(text="c", code=3, offset=2)

    def test_known_sequence(self):
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        cb = build_codebook(trie)

        committed, buf = suffix_walk("ababab", cb.suffix_to_code)
        # encode_segment produces [ab, ab, ab] — all fully consumed
        ref_codes = encode_segment("ababab", cb)
        ref_suffixes = [cb.code_to_suffix[c] for c in ref_codes]

        walk_suffixes = [c.suffix for c in committed]
        if buf is not None:
            walk_suffixes.append(buf.text)
        assert walk_suffixes == ref_suffixes


class TestSuffixWalkUnknown:
    def test_unknown_char(self):
        s2c = {"a": 1}
        committed, buf = suffix_walk("x", s2c)
        assert committed == [
            CommittedCode(code=UNKNOWN_CODE, suffix="x", offset=0, length=1),
        ]
        assert buf is None

    def test_unknown_after_known(self):
        s2c = {"a": 1}
        committed, buf = suffix_walk("ax", s2c)
        assert committed == [
            CommittedCode(code=1, suffix="a", offset=0, length=1),
            CommittedCode(code=UNKNOWN_CODE, suffix="x", offset=1, length=1),
        ]
        assert buf is None

    def test_unknown_before_known(self):
        s2c = {"a": 1}
        committed, buf = suffix_walk("xa", s2c)
        assert committed == [
            CommittedCode(code=UNKNOWN_CODE, suffix="x", offset=0, length=1),
        ]
        assert buf == BufferState(text="a", code=1, offset=1)


class TestSuffixWalkEmpty:
    def test_empty_input(self):
        committed, buf = suffix_walk("", {"a": 1})
        assert committed == []
        assert buf is None


class TestSuffixWalkConsistency:
    def test_committed_offsets_contiguous(self):
        s2c = {"a": 1, "b": 2, "ab": 3, "ba": 4}
        text = "ababba"
        committed, buf = suffix_walk(text, s2c)

        total = 0
        for c in committed:
            assert c.offset == total
            total += c.length
        if buf is not None:
            assert buf.offset == total
            total += len(buf.text)
        assert total == len(text)
