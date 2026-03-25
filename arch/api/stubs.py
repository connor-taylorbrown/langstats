"""
Interface stubs for the search API.

These define the contracts — no implementation yet.
"""

from __future__ import annotations

from dataclasses import dataclass

from functools import lru_cache, wraps
from typing import Callable

from langstats.trie.encoding import CodeBook


# ---------------------------------------------------------------------------
# Data transfer objects
# ---------------------------------------------------------------------------

@dataclass
class CommittedCode:
    """A code emitted by the suffix walk — the buffer broke after this
    suffix, so the code is final."""
    code: int
    suffix: str
    offset: int
    length: int


@dataclass
class BufferState:
    """The active (uncommitted) buffer at the tail of the input.

    The walk has not yet broken past this suffix, so the code may still
    change as more characters arrive.  If the buffer text has no codebook
    entry, *code* is 0 (unknown).
    """
    text: str
    code: int
    suffix: str
    offset: int


@dataclass
class Continuation:
    """A codebook entry reachable from the buffer — any suffix in the
    trie that extends the current buffer text."""
    code: int
    suffix: str


@dataclass
class EncodeResult:
    """Full response from /encode."""
    committed: list[CommittedCode]
    buffer: BufferState | None
    continuations: list[Continuation]


@dataclass
class SearchHit:
    """One matching segment from /search."""
    segment_id: int
    content: str


@dataclass
class SearchResult:
    """Full response from /search."""
    total: int
    segments: list[SearchHit]


# ---------------------------------------------------------------------------
# Database access layer
# ---------------------------------------------------------------------------

class DatasetStore:
    """Read-only access to dataset metadata, codebook, and continuations."""

    def resolve_dataset(self, dataset: str, lang: str) -> int:
        """Return dataset_id or raise ValueError."""
        ...

    def load_codebook(self, dataset_id: int) -> CodeBook:
        """Build codebook from sorted trie_nodes rows in O(n).

        SELECT suffix FROM trie_nodes
         WHERE dataset_id = ? ORDER BY suffix

        Codes assigned by enumerate — ORDER BY suffix is lexicographic
        DFS order, matching build_codebook's sorted-children walk.
        Called once at startup per dataset.
        """
        ...

    def continuations_raw(
        self, dataset_id: int, buffer: str,
    ) -> list[str]:
        """Return all suffixes extending *buffer* via range scan.

        SELECT suffix FROM trie_nodes
         WHERE dataset_id = ? AND suffix > ? AND suffix < ? || X'FF'
         ORDER BY suffix

        This is the uncached, undecorated query.  Callers should use
        the lru_continuations-wrapped version instead.
        """
        ...


# ---------------------------------------------------------------------------
# Continuation cache decorator
# ---------------------------------------------------------------------------

def lru_continuations(maxsize: int = 4096) -> Callable:
    """Decorator that LRU-caches continuation lookups.

    Wraps a function with signature (dataset_id, buffer) -> list[str]
    and returns list[Continuation], resolving codes via the codebook.

    *maxsize* is program-scoped: the caller chooses a budget at wiring
    time, and the cache lives for the lifetime of the decorated function.
    The decorated function is transparent to callers — same signature,
    same return type, but backed by the cache.
    """
    def decorator(fn: Callable[[int, str], list[str]]) -> Callable:
        @lru_cache(maxsize=maxsize)
        def cached_lookup(dataset_id: int, buffer: str) -> tuple[str, ...]:
            return tuple(fn(dataset_id, buffer))

        @wraps(fn)
        def wrapper(
            dataset_id: int, buffer: str, suffix_to_code: dict[str, int],
        ) -> list[Continuation]:
            suffixes = cached_lookup(dataset_id, buffer)
            return [
                Continuation(code=suffix_to_code[s], suffix=s)
                for s in suffixes
            ]

        wrapper.cache_info = cached_lookup.cache_info
        wrapper.cache_clear = cached_lookup.cache_clear
        return wrapper
    return decorator


class PostingsStore:
    """Read-only access to the inverted index."""

    def intersect(
        self,
        dataset_id: int,
        codes: list[int],
        limit: int = 50,
        offset: int = 0,
    ) -> SearchResult:
        """Return segments containing ALL given codes (AND semantics)."""
        ...


# ---------------------------------------------------------------------------
# Suffix walk (LZW-style, character-at-a-time)
# ---------------------------------------------------------------------------

def suffix_walk(
    text: str, suffix_to_code: dict[str, int],
) -> tuple[list[CommittedCode], BufferState | None]:
    """Walk *text* one character at a time against the codebook.

    On each character:
      - If buffer + char is in suffix_to_code: extend buffer (O(1) lookup).
      - Otherwise: emit code for buffer, restart buffer with char.

    Returns (committed_codes, active_buffer).  The active buffer is the
    trailing suffix that has not yet broken — its code may change with
    the next character.
    """
    ...




# ---------------------------------------------------------------------------
# Route handlers (framework-agnostic signatures)
# ---------------------------------------------------------------------------

def handle_encode(
    dataset: str,
    lang: str,
    input_text: str,
    *,
    dataset_store: DatasetStore,
    codebooks: dict[int, CodeBook],
) -> EncodeResult:
    """GET /encode handler.

    1. Resolve dataset.
    2. Get cached codebook (loaded at startup).
    3. Suffix-walk the input to produce committed codes + active buffer.
    4. Fetch continuations from store (LRU-cached range scan).
    """
    ...


def handle_search(
    dataset: str,
    lang: str,
    codes: list[int],
    *,
    postings_store: PostingsStore,
    dataset_store: DatasetStore,
    limit: int = 50,
    offset: int = 0,
) -> SearchResult:
    """GET /search handler.

    1. Resolve dataset.
    2. Intersect codes against the inverted index.
    3. Return matched segments with content.
    """
    ...
