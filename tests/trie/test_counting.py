from langstats.trie.counting import build_trie
from langstats.segmentation.segment import segment


class TestBuildTrie:
    def test_empty_text(self):
        trie = build_trie("", [])
        assert trie.root.children == {}

    def test_excludes_open_close(self):
        """Open/close punctuation must not enter the trie."""
        text = '"Hello," world.'
        segments = segment(text)
        trie = build_trie(text, segments)
        # Quotes and comma+space are open/close — should not appear
        assert '"' not in trie.root.children

    def test_simple_english(self):
        text = "Hello. World."
        segments = segment(text)
        trie = build_trie(text, segments)
        assert "H" in trie.root.children
        assert "W" in trie.root.children

    def test_content_only(self):
        """Verify that only content (between open and close) is inserted."""
        text = "Hi. Hi."
        segments = segment(text)
        trie = build_trie(text, segments)
        # Both segments have content "Hi", so the trie should reflect two insertions
        h = trie.root.children["H"]
        assert h.visit_count == 2
