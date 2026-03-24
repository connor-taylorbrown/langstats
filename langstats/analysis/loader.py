import pandas as pd
from langstats.segmentation.segment import segment
from langstats.trie.encoding import encode_segment


def segment_file(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()

    index = segment(text)

    rows = []
    for offset, open_len, close_off, length in index:
        content_start = offset + open_len
        content_end = offset + close_off
        rows.append({
            "offset": offset,
            "open": text[offset:content_start],
            "phrase": text[content_start:content_end],
            "close": text[offset + close_off:offset + length],
        })

    return pd.DataFrame(rows, columns=["offset", "open", "phrase", "close"])


def encode_file(path, codebook):
    with open(path, encoding="utf-8") as f:
        text = f.read()

    index = segment(text)

    rows = []
    for offset, open_len, close_off, length in index:
        content_start = offset + open_len
        content_end = offset + close_off
        phrase = text[content_start:content_end]
        rows.append({
            "offset": offset,
            "open": text[offset:content_start],
            "phrase": phrase,
            "close": text[offset + close_off:offset + length],
            "codes": encode_segment(phrase, codebook),
        })

    return pd.DataFrame(rows, columns=["offset", "open", "phrase", "close", "codes"])
