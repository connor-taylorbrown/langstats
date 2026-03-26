from langstats.trie.nodes import SuffixTrie
from langstats.trie.pruning import prune
from langstats.trie.encoding import build_codebook, encode_segment, UNKNOWN_CODE


class TestCodebookEmpty:
    def test_empty_trie(self):
        trie = SuffixTrie()
        cb = build_codebook(trie)
        assert cb.width == 0
        assert cb.code_to_suffix == {}


class TestCodebookSingleNode:
    def test_single_node(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        cb = build_codebook(trie)
        # 1 node + unknown = 2 codes, width = 1
        assert cb.width == 1
        assert len(cb.code_to_suffix) == 1


class TestCodebookWidthPowerOfTwo:
    def test_three_nodes(self):
        # "abc": root->a(1), root->b(1), root->c(1). 3 nodes + unknown = 4.
        trie = SuffixTrie()
        trie.insert_segment("abc")
        cb = build_codebook(trie)
        assert cb.width == 2
        assert len(cb.code_to_suffix) == 3


class TestCodebookWidthNonPower:
    def test_four_nodes(self):
        # "abcd": 4 nodes + unknown = 5. ceil(log2(5)) = 3.
        trie = SuffixTrie()
        trie.insert_segment("abcd")
        cb = build_codebook(trie)
        assert cb.width == 3
        assert len(cb.code_to_suffix) == 4


class TestCodebookDeterministic:
    def test_stable_across_builds(self):
        trie1 = SuffixTrie()
        trie1.insert_segment("ababab")
        trie2 = SuffixTrie()
        trie2.insert_segment("ababab")
        cb1 = build_codebook(trie1)
        cb2 = build_codebook(trie2)
        assert cb1.code_to_suffix == cb2.code_to_suffix
        assert cb1.width == cb2.width


class TestEncodeSingleChar:
    def test_single_char(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        cb = build_codebook(trie)
        codes = encode_segment("a", cb)
        assert len(codes) == 1
        assert cb.code_to_suffix[codes[0]] == "a"


class TestEncodeKnownSequence:
    def test_ababab_full_trie(self):
        # Full (unpruned) trie from "ababab": a(3), b(2), ab(2), ba(1).
        # Encoding "ababab" with fixed trie:
        #   'a': root->a, descend.
        #   'b': a->b (ab), descend.
        #   'a': ab has no children -> emit code(ab), reset, re-consume 'a'.
        #        root->a, descend.
        #   'b': a->b (ab), descend.
        #   'a': ab no children -> emit code(ab), reset, re-consume 'a'.
        #        root->a, descend.
        #   'b': a->b (ab), descend.
        #   End: emit code(ab).
        # Result: [ab, ab, ab]
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        cb = build_codebook(trie)
        codes = encode_segment("ababab", cb)
        suffixes = [cb.code_to_suffix[c] for c in codes]
        assert suffixes == ["ab", "ab", "ab"]


class TestEncodeMissFallsBack:
    def test_pruned_trie_fallback(self):
        # Build from "ababab", prune at 0.5 -> only root->a(3) survives.
        # Encoding "ababab":
        #   'a': root->a, descend.
        #   'b': a has no child 'b' -> emit code(a), reset, re-consume 'b'.
        #        root has no 'b' -> emit unknown, advance.
        #   ... repeats: [a, unknown, a, unknown, a, unknown]
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        pruned = prune(trie, 0.5)
        cb = build_codebook(pruned)
        codes = encode_segment("ababab", cb)
        suffixes = [cb.code_to_suffix.get(c, "<UNK>") for c in codes]
        assert suffixes == ["a", "<UNK>", "a", "<UNK>", "a", "<UNK>"]


class TestEncodeUnknownChar:
    def test_unknown_char(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        cb = build_codebook(trie)
        codes = encode_segment("x", cb)
        assert codes == [UNKNOWN_CODE]

    def test_mixed_known_unknown(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        cb = build_codebook(trie)
        codes = encode_segment("ax", cb)
        assert len(codes) == 2
        assert cb.code_to_suffix[codes[0]] == "a"
        assert codes[1] == UNKNOWN_CODE


class TestBfsDepthNonDecreasing:
    def test_depth_non_decreasing(self):
        # Build a trie with multiple depth levels and verify depth is
        # non-decreasing in code order.
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        trie.insert_segment("abcabc")
        cb = build_codebook(trie)
        suffixes_in_order = [cb.code_to_suffix[c] for c in sorted(cb.code_to_suffix)]
        depths = [len(s) for s in suffixes_in_order]
        for i in range(len(depths) - 1):
            assert depths[i] <= depths[i + 1], (
                f"depth decreased: code {i+1} suffix={suffixes_in_order[i]!r} "
                f"depth={depths[i]}, code {i+2} suffix={suffixes_in_order[i+1]!r} "
                f"depth={depths[i+1]}"
            )


class TestBfsShorterSuffixPrecedesExtension:
    def test_parent_code_less_than_child(self):
        # For every parent-child pair in the trie, the parent's code must be
        # lower than the child's code (BFS guarantee).
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        cb = build_codebook(trie)
        for code, suffix in cb.code_to_suffix.items():
            # Check if there is a parent suffix (all but the last char)
            if len(suffix) > 1:
                parent_suffix = suffix[:-1]
                assert parent_suffix in cb.suffix_to_code, (
                    f"parent {parent_suffix!r} not in codebook"
                )
                parent_code = cb.suffix_to_code[parent_suffix]
                assert parent_code < code, (
                    f"parent {parent_suffix!r} (code {parent_code}) "
                    f"should precede child {suffix!r} (code {code})"
                )


class TestBfsAllNodesAssigned:
    def test_all_nodes_get_unique_code(self):
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        cb = build_codebook(trie)
        # Count trie nodes
        node_count = 0

        def count_nodes(node):
            nonlocal node_count
            for child in node.children.values():
                node_count += 1
                count_nodes(child)

        count_nodes(trie.root)
        assert len(cb.code_to_suffix) == node_count
        # All codes unique (dict keys are unique by definition, but check values)
        assert len(set(cb.code_to_suffix.values())) == node_count


class TestBfsVisitCountWithinLevel:
    def test_visit_count_within_level(self):
        # "ababab" produces: a(3), b(2) at depth 1; ab(2), ba(1) at depth 2.
        # BFS by descending visit count: a before b, ab before ba.
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        cb = build_codebook(trie)
        suffixes_in_order = [cb.code_to_suffix[c] for c in sorted(cb.code_to_suffix)]
        # Depth-1 nodes should come first, ordered by descending visit count
        # a(3) before b(2); ab(2) before ba(1)
        assert suffixes_in_order == ["a", "b", "ab", "ba"]


class TestEncodeEmpty:
    def test_empty_content(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        cb = build_codebook(trie)
        codes = encode_segment("", cb)
        assert codes == []
