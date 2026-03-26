from __future__ import annotations

from langstats.trie.encoding import encode_segment


def handle_pair(*, datasets, line):
    """Return segmented+encoded lines for every language in an archive.

    Parameters
    ----------
    datasets : dict[str, Dataset]
        {lang: Dataset} for every loaded language in this archive.
    line : int
        Global line number (0-indexed).

    Returns a dict with keys: data, error, status.
    """
    if line is None:
        return {"data": None, "error": "missing required parameter", "status": 400}

    result = {}
    for lang, dataset in datasets.items():
        codebook = dataset.codebook()
        cluster_map = dataset.clusters()

        seg_rows = dataset.segments(line)

        segments = []
        for seg in seg_rows:
            content = seg["content"]
            codes = encode_segment(content, codebook)
            segments.append({
                "content": content,
                "open_punc": seg["open_punc"],
                "close_punc": seg["close_punc"],
                "codes": [
                    {
                        "code": c,
                        "length": len(codebook.code_to_suffix.get(c, "")),
                        "cluster": cluster_map.get(c),
                    }
                    for c in codes
                ],
            })

        result[lang] = {"segments": segments}

    return {"data": result, "error": None, "status": 200}
