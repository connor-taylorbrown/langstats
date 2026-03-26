from langstats.trie.nodes import SuffixTrie
from langstats.trie.pruning import prune
from langstats.analysis.trie_frame import trie_to_frame


class TestEmpty:
    def test_empty_trie(self):
        trie = SuffixTrie()
        result = prune(trie, 0.5)
        assert result.root.children == {}


class TestThresholdZero:
    def test_keeps_all(self):
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        result = prune(trie, 0)
        orig = dict(zip(*_suffix_counts(trie)))
        pruned = dict(zip(*_suffix_counts(result)))
        assert pruned == orig


class TestThresholdOne:
    def test_keeps_only_certain(self):
        # "aaa": root->a(3), a->a(1). Root vc = 3.
        # P(a|root) = 3/3 = 1.0 -> survives
        # P(a->a|a) = 1/3 -> pruned at threshold=1.0
        trie = SuffixTrie()
        trie.insert_segment("aaa")
        result = prune(trie, 1.0)
        assert "a" in result.root.children
        assert result.root.children["a"].children == {}


class TestPrunedSubtreeDropped:
    def test_low_probability_branch_pruned(self):
        # "ababab": root->a(3), root->b(2), a->b(2), b->a(1). Root vc = 5.
        # Marginal: a=3/5=0.6, b=2/5=0.4, ab=2/5=0.4, ba=1/5=0.2.
        # At threshold=0.5: only a survives.
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        result = prune(trie, 0.5)
        assert "a" in result.root.children
        assert "b" not in result.root.children
        assert result.root.children["a"].children == {}


class TestDeepNodePrunedParentSurvives:
    def test_deep_node_pruned_parent_survives(self):
        # "ababab": root->a(3), root->b(2), a->b(2), b->a(1). Root vc = 5.
        # Marginal: a=3/5=0.6, b=2/5=0.4, ab=2/5=0.4, ba=1/5=0.2.
        # At threshold=0.35: a(0.6), b(0.4), ab(0.4) survive; ba(0.2) pruned.
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        result = prune(trie, 0.35)
        assert "a" in result.root.children
        assert "b" in result.root.children
        assert "b" in result.root.children["a"].children
        assert result.root.children["b"].children == {}


class TestRootVisitCount:
    def test_root_visit_count_set(self):
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        result = prune(trie, 0)
        expected = sum(c.visit_count for c in result.root.children.values())
        assert result.root.visit_count == expected


class TestOriginalUnmodified:
    def test_original_trie_unmodified(self):
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        before = dict(zip(*_suffix_counts(trie)))
        prune(trie, 0.5)
        after = dict(zip(*_suffix_counts(trie)))
        assert before == after


class TestPruneWithTrieToFrame:
    def test_frame_contains_only_survivors(self):
        # "ababab": prune at 0.5, marginal keeps only a(3)
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        result = prune(trie, 0.5)
        df = trie_to_frame(result)
        suffixes = dict(zip(df["suffix"], df["visit_count"]))
        assert suffixes == {"a": 3}


def _suffix_counts(trie):
    df = trie_to_frame(trie)
    return list(df["suffix"]), list(df["visit_count"])
