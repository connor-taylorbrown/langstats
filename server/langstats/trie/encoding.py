import math
from collections import deque
from dataclasses import dataclass

UNKNOWN_CODE = 0


@dataclass
class CodeBook:
    """Codebook mapping between trie suffixes and integer codes.

    Code order is meaningful: codes are assigned via BFS traversal of the trie,
    with children at each depth level sorted by descending visit count. This
    means lower codes correspond to shallower (shorter) suffixes, and within a
    depth level, more frequent suffixes get lower codes.
    """

    width: int
    code_to_suffix: dict
    suffix_to_code: dict
    max_len: int


def build_codebook(trie):
    """Assign integer codes to trie nodes via BFS, ordered by descending visit count.

    Traverses the trie breadth-first. At each level, children are sorted by
    descending visit count, so more frequent suffixes receive lower codes.
    Code 0 is reserved for unknown characters.

    Properties of the resulting code assignment:
    - Depth is non-decreasing in code order.
    - Within a depth level, visit count is non-increasing in code order.
    - Parent codes are always lower than child codes.
    """
    code_to_suffix = {}
    code = 1  # 0 reserved for unknown

    queue = deque()
    children = sorted(
        trie.root.children.items(),
        key=lambda item: -item[1].visit_count,
    )
    for char, child in children:
        queue.append((child, char))

    while queue:
        node, suffix = queue.popleft()
        code_to_suffix[code] = suffix
        code += 1
        children = sorted(
            node.children.items(),
            key=lambda item: -item[1].visit_count,
        )
        for char, child in children:
            queue.append((child, suffix + char))

    num_codes = code  # includes unknown (0)
    if num_codes <= 1:
        width = 0
    else:
        width = math.ceil(math.log2(num_codes))

    suffix_to_code = {v: k for k, v in code_to_suffix.items()}
    max_len = max((len(s) for s in suffix_to_code), default=0)

    return CodeBook(
        width=width,
        code_to_suffix=code_to_suffix,
        suffix_to_code=suffix_to_code,
        max_len=max_len,
    )


def encode_segment(content, codebook):
    if not content:
        return []

    suffix_to_code = codebook.suffix_to_code
    max_len = codebook.max_len
    n = len(content)
    codes = []
    i = 0
    while i < n:
        bound = min(max_len, n - i)
        for length in range(bound, 0, -1):
            candidate = content[i:i + length]
            if candidate in suffix_to_code:
                codes.append(suffix_to_code[candidate])
                i += length
                break
        else:
            codes.append(UNKNOWN_CODE)
            i += 1
    return codes
