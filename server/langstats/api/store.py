import math
from dataclasses import dataclass

from langstats.trie.encoding import CodeBook


def build_codebook_from_rows(rows):
    code_to_suffix = {}
    suffix_to_code = {}
    for code, suffix in rows:
        code_to_suffix[code] = suffix
        suffix_to_code[suffix] = code

    if not code_to_suffix:
        return CodeBook(width=0, code_to_suffix={}, suffix_to_code={}, max_len=0)

    num_codes = max(code_to_suffix) + 1  # +1 for unknown (code 0)
    width = math.ceil(math.log2(num_codes))
    max_len = max(len(s) for s in suffix_to_code)

    return CodeBook(
        width=width,
        code_to_suffix=code_to_suffix,
        suffix_to_code=suffix_to_code,
        max_len=max_len,
    )


@dataclass(frozen=True)
class Continuation:
    code: int
    suffix: str



class SqliteStore:
    """Provides fetch callables for Dataset from a SQLite connection."""

    def __init__(self, con):
        self._con = con

    def codebook(self, dataset_id):
        rows = self._con.execute(
            "SELECT code, suffix FROM codebook"
            " WHERE dataset_id=? ORDER BY code",
            (dataset_id,),
        ).fetchall()
        return build_codebook_from_rows(rows)

    def continuations(self, dataset_id, buffer, suffix_to_code):
        if buffer == "":
            rows = self._con.execute(
                "SELECT t.suffix, c.code"
                " FROM trie_nodes t"
                " JOIN codebook c ON c.dataset_id = t.dataset_id"
                " AND c.suffix = t.suffix"
                " WHERE t.dataset_id = ?"
                " ORDER BY c.code",
                (dataset_id,),
            ).fetchall()
        else:
            rows = self._con.execute(
                "SELECT t.suffix, c.code"
                " FROM trie_nodes t"
                " JOIN codebook c ON c.dataset_id = t.dataset_id"
                " AND c.suffix = t.suffix"
                " WHERE t.dataset_id = ? AND t.suffix > ?"
                " AND t.suffix < ? || X'FF'"
                " ORDER BY c.code",
                (dataset_id, buffer, buffer),
            ).fetchall()
        return [
            Continuation(code=suffix_to_code[r[0]], suffix=r[0])
            for r in rows
        ]

    def clusters(self, dataset_id):
        rows = self._con.execute(
            "SELECT code, cluster_id FROM clusters"
            " WHERE dataset_id=?",
            (dataset_id,),
        ).fetchall()
        return {code: cid for code, cid in rows}

    def neighbors(self, dataset_id, codes, *, k, min_sim):
        if not codes:
            return {}
        placeholders = ",".join("?" for _ in codes)
        rows = self._con.execute(
            "SELECT code, neighbor, similarity FROM neighbors"
            f" WHERE dataset_id=? AND code IN ({placeholders})"
            " AND similarity >= ?"
            " ORDER BY code, similarity DESC",
            (dataset_id, *codes, min_sim),
        ).fetchall()
        result = {}
        for code, neighbor, sim in rows:
            bucket = result.setdefault(code, [])
            if len(bucket) < k:
                bucket.append((neighbor, sim))
        return result

    def segments(self, dataset_id, line):
        rows = self._con.execute(
            "SELECT content, open_punc, close_punc"
            " FROM segments"
            " WHERE dataset_id=? AND line=?"
            " ORDER BY segment_id",
            (dataset_id, line),
        ).fetchall()
        return [
            {"content": content, "open_punc": open_punc, "close_punc": close_punc}
            for content, open_punc, close_punc in rows
        ]
