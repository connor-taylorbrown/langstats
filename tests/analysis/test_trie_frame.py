from langstats.trie.nodes import SuffixTrie
from langstats.analysis.trie_frame import trie_to_frame


class TestTrieToFrame:
    def test_empty_trie(self):
        trie = SuffixTrie()
        df = trie_to_frame(trie)
        assert list(df.columns) == ["suffix", "visit_count"]
        assert len(df) == 0

    def test_single_char(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        df = trie_to_frame(trie)
        assert len(df) == 1
        assert df.iloc[0]["suffix"] == "a"
        assert df.iloc[0]["visit_count"] == 1

    def test_ababab_suffixes(self):
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        df = trie_to_frame(trie)
        # a(3), b(2), ab(2), ba(1)
        suffixes = dict(zip(df["suffix"], df["visit_count"]))
        assert suffixes["a"] == 3
        assert suffixes["b"] == 2
        assert suffixes["ab"] == 2
        assert suffixes["ba"] == 1
        assert len(suffixes) == 4

    def test_sorted_by_visit_count_desc(self):
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        df = trie_to_frame(trie)
        counts = list(df["visit_count"])
        assert counts == sorted(counts, reverse=True)

    def test_two_segments(self):
        trie = SuffixTrie()
        trie.insert_segment("ab")
        trie.insert_segment("ab")
        df = trie_to_frame(trie)
        suffixes = dict(zip(df["suffix"], df["visit_count"]))
        assert suffixes["a"] == 2
        assert suffixes["b"] == 2
        assert suffixes["ab"] == 1
