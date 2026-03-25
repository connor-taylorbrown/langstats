import numpy as np
from langstats.segmentation.segment import segment
from langstats.trie.nodes import SuffixTrie
from langstats.trie.encoding import encode_segment


def build_corpus_trie(corpus):
    trie = SuffixTrie()
    for page_text in corpus:
        segs = segment(page_text)
        for offset, open_len, close_off, length in segs:
            content = page_text[offset + open_len:offset + close_off]
            trie.insert_segment(content)
    return trie


def encode_corpus(corpus, codebook):
    for page, page_text in enumerate(corpus):
        segs = segment(page_text)
        line = 0
        for offset, open_len, close_off, length in segs:
            open_punc = page_text[offset:offset + open_len]
            content = page_text[offset + open_len:offset + close_off]
            close_punc = page_text[offset + close_off:offset + length]
            codes = encode_segment(content, codebook)
            yield page, line, content, open_punc, close_punc, codes
            if close_punc.endswith("\n"):
                line += 1


def build_transition_matrix(corpus, codebook):
    n = 1 << codebook.width if codebook.width > 0 else 1
    matrix = np.zeros((n, n), dtype=np.int64)
    for *_, codes in encode_corpus(corpus, codebook):
        for i in range(len(codes) - 1):
            matrix[codes[i], codes[i + 1]] += 1
    return matrix
