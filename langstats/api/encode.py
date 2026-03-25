from __future__ import annotations

from dataclasses import dataclass

from langstats.api.store import (
    Continuation,
    build_codebook_from_rows,
    lru_continuations,
)
from langstats.api.walk import BufferState, CommittedCode, suffix_walk


@dataclass
class EncodeResult:
    committed: list[CommittedCode]
    buffer: BufferState | None
    continuations: list[Continuation]


def setup_dataset(con, dataset_id, cache_maxsize=4096):
    rows = con.execute(
        "SELECT code, suffix FROM codebook"
        " WHERE dataset_id=? ORDER BY code",
        (dataset_id,),
    ).fetchall()
    codebook = build_codebook_from_rows(rows)

    def raw_query(ds_id, buffer):
        if buffer == "":
            result = con.execute(
                "SELECT suffix FROM trie_nodes"
                " WHERE dataset_id=? ORDER BY suffix",
                (ds_id,),
            ).fetchall()
        else:
            result = con.execute(
                "SELECT suffix FROM trie_nodes"
                " WHERE dataset_id=? AND suffix > ? AND suffix < ? || X'FF'"
                " ORDER BY suffix",
                (ds_id, buffer, buffer),
            ).fetchall()
        return [r[0] for r in result]

    get_continuations = lru_continuations(maxsize=cache_maxsize)(raw_query)
    return codebook, get_continuations


def handle_encode(text, codebook, get_continuations, *, dataset_id):
    committed, buffer = suffix_walk(text, codebook.suffix_to_code)

    buffer_text = buffer.text if buffer is not None else ""
    continuations = get_continuations(
        dataset_id, buffer_text, codebook.suffix_to_code,
    )

    return EncodeResult(
        committed=committed,
        buffer=buffer,
        continuations=continuations,
    )
