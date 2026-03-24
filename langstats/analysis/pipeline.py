import numpy as np
from langstats.segmentation.segment import segment
from langstats.trie.nodes import SuffixTrie
from langstats.trie.encoding import encode_segment


def build_corpus_trie(config):
    trie = SuffixTrie()
    for page_text in config:
        segs = segment(page_text)
        for offset, open_len, close_off, length in segs:
            content = page_text[offset + open_len:offset + close_off]
            trie.insert_segment(content)
    return trie


def encode_corpus(config, codebook):
    for page_text in config:
        segs = segment(page_text)
        for offset, open_len, close_off, length in segs:
            content = page_text[offset + open_len:offset + close_off]
            codes = encode_segment(content, codebook)
            yield content, codes


def build_transition_matrix(config, codebook):
    n = 1 << codebook.width if codebook.width > 0 else 1
    matrix = np.zeros((n, n), dtype=np.int64)
    for _, codes in encode_corpus(config, codebook):
        for i in range(len(codes) - 1):
            matrix[codes[i], codes[i + 1]] += 1
    return matrix
