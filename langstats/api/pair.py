from __future__ import annotations

from langstats.api.store import build_codebook_from_rows
from langstats.trie.encoding import encode_segment


def handle_pair(con, *, dataset, line, codebooks=None):
    """Return segmented+encoded lines for every language in an archive.

    Parameters
    ----------
    con : sqlite3.Connection
    dataset : str | None – archive stem
    line : int | None – global line number (0-indexed)
    codebooks : dict | None – {dataset_id: CodeBook} cache; built on the fly
        if not provided.

    Returns a dict with keys: data, error, status.
    """
    if dataset is None or line is None:
        return {"data": None, "error": "missing required parameter", "status": 400}

    # Resolve all datasets for this archive
    rows = con.execute(
        "SELECT id, lang FROM datasets WHERE archive = :dataset",
        {"dataset": dataset},
    ).fetchall()

    if not rows:
        return {"data": None, "error": "dataset not found", "status": 404}

    if codebooks is None:
        codebooks = {}

    result = {}
    for dataset_id, lang in rows:
        codebook = codebooks.get(dataset_id)
        if codebook is None:
            trie_rows = con.execute(
                "SELECT suffix FROM trie_nodes"
                " WHERE dataset_id=? ORDER BY suffix",
                (dataset_id,),
            ).fetchall()
            codebook = build_codebook_from_rows(trie_rows)
            codebooks[dataset_id] = codebook

        seg_rows = con.execute(
            "SELECT content, open_punc, close_punc"
            " FROM segments"
            " WHERE dataset_id = :did AND line = :line"
            " ORDER BY segment_id",
            {"did": dataset_id, "line": line},
        ).fetchall()

        segments = []
        for content, open_punc, close_punc in seg_rows:
            codes = encode_segment(content, codebook)
            segments.append({
                "content": content,
                "open_punc": open_punc,
                "close_punc": close_punc,
                "codes": codes,
            })

        result[lang] = {"segments": segments}

    return {"data": result, "error": None, "status": 200}
