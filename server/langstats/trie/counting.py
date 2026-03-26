from langstats.trie.nodes import SuffixTrie


def build_trie(text, segments):
    trie = SuffixTrie()
    for offset, open_len, close_off, length in segments:
        content = text[offset + open_len:offset + close_off]
        trie.insert_segment(content)
    return trie
