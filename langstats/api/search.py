from __future__ import annotations


def handle_search(con, dataset_id, *, codes, limit=50, offset=0):
    """Intersection search over the inverted index.

    Returns segments whose postings contain ALL provided codes (AND semantics).
    """
    if not codes:
        return {"total": 0, "segments": []}

    placeholders = ",".join("?" for _ in codes)
    n = len(codes)

    # Total count of matching segments
    count_sql = (
        "SELECT COUNT(*) FROM ("
        "  SELECT p.segment_id"
        "    FROM postings p"
        "   WHERE p.dataset_id = ?"
        f"    AND p.code IN ({placeholders})"
        "   GROUP BY p.segment_id"
        f"  HAVING COUNT(DISTINCT p.code) = ?"
        ")"
    )
    total = con.execute(
        count_sql, (dataset_id, *codes, n),
    ).fetchone()[0]

    if total == 0:
        return {"total": 0, "segments": []}

    # Fetch matching segment IDs with pagination
    match_sql = (
        "SELECT p.segment_id"
        "  FROM postings p"
        " WHERE p.dataset_id = ?"
        f"   AND p.code IN ({placeholders})"
        " GROUP BY p.segment_id"
        f" HAVING COUNT(DISTINCT p.code) = ?"
        " ORDER BY p.segment_id"
        " LIMIT ? OFFSET ?"
    )
    matched = con.execute(
        match_sql, (dataset_id, *codes, n, limit, offset),
    ).fetchall()
    matched_ids = [r[0] for r in matched]

    if not matched_ids:
        return {"total": total, "segments": []}

    # Fetch segment content
    id_placeholders = ",".join("?" for _ in matched_ids)
    seg_sql = (
        "SELECT segment_id, line, content"
        "  FROM segments"
        " WHERE dataset_id = ?"
        f"   AND segment_id IN ({id_placeholders})"
        " ORDER BY segment_id"
    )
    rows = con.execute(seg_sql, (dataset_id, *matched_ids)).fetchall()

    segments = [
        {"segment_id": r[0], "line": r[1], "content": r[2]}
        for r in rows
    ]

    return {"total": total, "segments": segments}
