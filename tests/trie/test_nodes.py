from langstats.trie.nodes import TrieNode, SuffixTrie


class TestTrieNode:
    def test_new_node_has_no_children(self):
        node = TrieNode()
        assert node.children == {}

    def test_new_node_has_zero_visits(self):
        node = TrieNode()
        assert node.visit_count == 0


class TestSuffixTrieEmpty:
    def test_empty_trie_has_root(self):
        trie = SuffixTrie()
        assert trie.root is not None
        assert trie.root.children == {}

    def test_empty_segment(self):
        trie = SuffixTrie()
        trie.insert_segment("")
        assert trie.root.children == {}

    def test_lookup_empty_returns_root(self):
        trie = SuffixTrie()
        assert trie.lookup("") is trie.root

    def test_lookup_missing_returns_none(self):
        trie = SuffixTrie()
        assert trie.lookup("x") is None


class TestSuffixTrieSingleChar:
    def test_single_char_creates_child(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        assert "a" in trie.root.children
        assert trie.root.children["a"].visit_count == 1

    def test_single_char_no_deeper_nodes(self):
        trie = SuffixTrie()
        trie.insert_segment("a")
        assert trie.root.children["a"].children == {}


class TestSuffixTrieRepeatedChar:
    def test_aaa_builds_chain(self):
        """'aaa': LZW walk:
          i=0 'a': root miss -> create root->a(1), reset, advance.
          i=1 'a': root hit  -> a.visit=2, descend to a, advance.
          i=2 'a': a miss    -> create a->a(1), reset, re-consume.
          i=2 'a': root hit  -> a.visit=3, descend to a, advance.
        """
        trie = SuffixTrie()
        trie.insert_segment("aaa")
        a = trie.root.children["a"]
        assert a.visit_count == 3
        aa = a.children["a"]
        assert aa.visit_count == 1

    def test_aaaa_counts(self):
        """'aaaa':
          i=0: root miss 'a' -> root->a(1), reset, advance.
          i=1: root hit 'a'  -> a.vc=2, node=a, advance.
          i=2: a miss 'a'    -> a->a(1), reset, re-consume.
          i=2: root hit 'a'  -> a.vc=3, node=a, advance.
          i=3: a hit 'a'     -> aa.vc=2, node=aa, advance.
        """
        trie = SuffixTrie()
        trie.insert_segment("aaaa")
        a = trie.root.children["a"]
        assert a.visit_count == 3
        aa = a.children["a"]
        assert aa.visit_count == 2


class TestSuffixTrieTwoSegments:
    def test_cumulative_visits(self):
        trie = SuffixTrie()
        trie.insert_segment("ab")
        trie.insert_segment("ab")
        # Pass 1 "ab":
        #   'a': root miss -> root->a(1), reset, advance.
        #   'b': root miss -> root->b(1), reset, advance.
        # Pass 2 "ab":
        #   'a': root hit  -> a.vc=2, node=a, advance.
        #   'b': a miss    -> a->b(1), reset, re-consume.
        #   'b': root hit  -> b.vc=2, node=b, advance.
        a = trie.root.children["a"]
        assert a.visit_count == 2
        assert trie.root.children["b"].visit_count == 2
        assert a.children["b"].visit_count == 1


class TestSuffixTrieLZWClassic:
    def test_ababab(self):
        """'ababab':
          i=0: root miss 'a' -> root->a(1), reset, advance.
          i=1: root miss 'b' -> root->b(1), reset, advance.
          i=2: root hit 'a'  -> a.vc=2, node=a, advance.
          i=3: a miss 'b'    -> a->b(1), reset, re-consume.
          i=3: root hit 'b'  -> b.vc=2, node=b, advance.
          i=4: b miss 'a'    -> b->a(1), reset, re-consume.
          i=4: root hit 'a'  -> a.vc=3, node=a, advance.
          i=5: a hit 'b'     -> ab.vc=2, node=ab, advance.
        """
        trie = SuffixTrie()
        trie.insert_segment("ababab")
        a = trie.root.children["a"]
        b = trie.root.children["b"]
        assert a.visit_count == 3
        assert b.visit_count == 2
        ab = a.children["b"]
        assert ab.visit_count == 2
        ba = b.children["a"]
        assert ba.visit_count == 1


class TestSuffixTrieLookup:
    def test_lookup_existing(self):
        trie = SuffixTrie()
        trie.insert_segment("ab")
        trie.insert_segment("ab")
        node = trie.lookup("a")
        assert node is not None
        assert node.visit_count == 2

    def test_lookup_deep(self):
        trie = SuffixTrie()
        trie.insert_segment("ab")
        trie.insert_segment("ab")
        node = trie.lookup("ab")
        assert node is not None
        assert node.visit_count == 1


class TestSuffixTrieUnicode:
    def test_cjk_chars(self):
        """'你好你好':
          i=0: root miss '你' -> root->你(1), reset, advance.
          i=1: root miss '好' -> root->好(1), reset, advance.
          i=2: root hit '你'  -> 你.vc=2, node=你, advance.
          i=3: 你 miss '好'   -> 你->好(1), reset, re-consume.
          i=3: root hit '好'  -> 好.vc=2, node=好, advance.
        """
        trie = SuffixTrie()
        trie.insert_segment("你好你好")
        assert "你" in trie.root.children
        assert "好" in trie.root.children
        ni = trie.root.children["你"]
        assert ni.visit_count == 2
        assert "好" in ni.children
