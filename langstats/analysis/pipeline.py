from langstats.segmentation.segment import segment
from langstats.trie.nodes import SuffixTrie


def build_corpus_trie(config):
    trie = SuffixTrie()
    for page_text in config:
        segs = segment(page_text)
        for offset, open_len, close_off, length in segs:
            content = page_text[offset + open_len:offset + close_off]
            trie.insert_segment(content)
    return trie
