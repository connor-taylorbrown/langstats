import math
from dataclasses import dataclass
from functools import lru_cache, wraps

from langstats.trie.encoding import CodeBook


def build_codebook_from_rows(rows):
    code_to_suffix = {}
    suffix_to_code = {}
    for i, (suffix,) in enumerate(rows):
        code = i + 1  # 0 reserved for unknown
        code_to_suffix[code] = suffix
        suffix_to_code[suffix] = code

    if not code_to_suffix:
        return CodeBook(width=0, code_to_suffix={}, suffix_to_code={}, max_len=0)

    num_codes = len(code_to_suffix) + 1  # +1 for unknown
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


def lru_continuations(maxsize=4096):
    def decorator(fn):
        @lru_cache(maxsize=maxsize)
        def cached_lookup(dataset_id, buffer):
            return tuple(fn(dataset_id, buffer))

        @wraps(fn)
        def wrapper(dataset_id, buffer, suffix_to_code):
            suffixes = cached_lookup(dataset_id, buffer)
            return [
                Continuation(code=suffix_to_code[s], suffix=s)
                for s in suffixes
            ]

        wrapper.cache_info = cached_lookup.cache_info
        wrapper.cache_clear = cached_lookup.cache_clear
        return wrapper
    return decorator
