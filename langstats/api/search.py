from __future__ import annotations


def _expand_codes(con, dataset_id, codes, *, min_sim):
    """Return {query_code: {segment_code: similarity}} for each query code."""
    expanded = {}
    for q in codes:
        expanded[q] = {q: 1.0}

    if min_sim < 1.0:
        placeholders = ",".join("?" for _ in codes)
        rows = con.execute(
            "SELECT code, neighbor, similarity FROM neighbors"
            f" WHERE dataset_id=? AND code IN ({placeholders})"
            " AND similarity >= ?",
            (dataset_id, *codes, min_sim),
        ).fetchall()
        for code, neighbor, sim in rows:
            expanded[code][neighbor] = sim

    return expanded


def _score_segments(con, dataset_id, expanded, *, limit, offset):
    """Score segments by summing best similarity per query code."""
    all_codes = set()
    for code_map in expanded.values():
        all_codes.update(code_map.keys())

    if not all_codes:
        return 0, []

    placeholders = ",".join("?" for _ in all_codes)

    rows = con.execute(
        "SELECT segment_id, code FROM postings"
        " WHERE dataset_id=? AND code IN ({})".format(placeholders),
        (dataset_id, *all_codes),
    ).fetchall()

    seg_codes: dict[int, set[int]] = {}
    for seg_id, code in rows:
        seg_codes.setdefault(seg_id, set()).add(code)

    n = len(expanded)
    # When every expansion is exact-only (min_sim=1.0), enforce AND:
    # only keep segments matching all query codes.
    exact_only = all(
        len(code_map) == 1 for code_map in expanded.values()
    )

    scored = []
    for seg_id, posted in seg_codes.items():
        score = 0.0
        for q, code_map in expanded.items():
            best = max(
                (code_map[c] for c in posted if c in code_map),
                default=0.0,
            )
            score += best
        if exact_only and score < n:
            continue
        if score > 0:
            scored.append((seg_id, score))

    scored.sort(key=lambda x: (-x[1], x[0]))
    total = len(scored)
    page = scored[offset : offset + limit]
    return total, page


def handle_search(con, dataset_id, *, codes, min_sim=1.0, limit=50, offset=0):
    """Similarity-scored search over the inverted index.

    Query codes are optionally expanded via the neighbors table. Each segment
    is scored by the sum of best similarities for each query code. When
    min_sim=1.0 (default), this degrades to strict AND intersection.
    """
    if not codes:
        return {"total": 0, "segments": []}

    expanded = _expand_codes(con, dataset_id, codes, min_sim=min_sim)
    total, page = _score_segments(
        con, dataset_id, expanded, limit=limit, offset=offset
    )

    if not page:
        return {"total": total, "segments": []}

    seg_ids = [seg_id for seg_id, _ in page]
    score_map = {seg_id: score for seg_id, score in page}

    id_placeholders = ",".join("?" for _ in seg_ids)
    rows = con.execute(
        "SELECT segment_id, line, content"
        "  FROM segments"
        " WHERE dataset_id = ?"
        "   AND segment_id IN ({})".format(id_placeholders),
        (dataset_id, *seg_ids),
    ).fetchall()

    content_map = {r[0]: (r[1], r[2]) for r in rows}

    segments = [
        {
            "segment_id": seg_id,
            "line": content_map[seg_id][0],
            "content": content_map[seg_id][1],
            "score": round(score_map[seg_id], 4),
        }
        for seg_id in seg_ids
        if seg_id in content_map
    ]

    return {"total": total, "segments": segments}
