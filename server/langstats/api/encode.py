from __future__ import annotations

from dataclasses import dataclass

from langstats.api.store import Continuation
from langstats.api.walk import BufferState, CommittedCode, suffix_walk
from langstats.trie.encoding import UNKNOWN_CODE


@dataclass
class NeighborEntry:
    code: int
    suffix: str
    similarity: float


@dataclass
class EncodeResult:
    committed: list[CommittedCode]
    buffer: BufferState | None
    continuations: list[Continuation]
    neighbor_map: dict[int, list[NeighborEntry]]


def handle_encode(text, dataset, *, neighbors_k=5, min_sim=0.3):
    codebook = dataset.codebook()
    committed, buffer = suffix_walk(text, codebook.suffix_to_code)

    buffer_text = buffer.text if buffer is not None else ""
    continuations = dataset.continuations(buffer_text)

    # Collect non-zero codes for neighbor lookup
    code_set = {c.code for c in committed if c.code != UNKNOWN_CODE}
    if buffer is not None and buffer.code != UNKNOWN_CODE:
        code_set.add(buffer.code)

    if code_set and neighbors_k > 0:
        raw_neighbors = dataset.neighbors(
            list(code_set), k=neighbors_k, min_sim=min_sim,
        )
    else:
        raw_neighbors = {}

    # Resolve suffixes for neighbor codes
    neighbor_map = {}
    for code, pairs in raw_neighbors.items():
        neighbor_map[code] = [
            NeighborEntry(
                code=neighbor,
                suffix=codebook.code_to_suffix.get(neighbor, ""),
                similarity=sim,
            )
            for neighbor, sim in pairs
        ]

    return EncodeResult(
        committed=committed,
        buffer=buffer,
        continuations=continuations,
        neighbor_map=neighbor_map,
    )
