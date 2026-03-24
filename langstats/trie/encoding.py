import math
from dataclasses import dataclass

UNKNOWN_CODE = 0


@dataclass
class CodeBook:
    width: int
    node_to_code: dict
    code_to_suffix: dict
    suffix_to_code: dict
    max_len: int


def build_codebook(trie):
    node_to_code = {}
    code_to_suffix = {}
    code = 1  # 0 reserved for unknown

    stack = [(trie.root, "")]
    while stack:
        node, prefix = stack.pop()
        for char in sorted(node.children.keys()):
            child = node.children[char]
            suffix = prefix + char
            node_to_code[id(child)] = code
            code_to_suffix[code] = suffix
            code += 1
            stack.append((child, suffix))

    num_codes = code  # includes unknown (0)
    if num_codes <= 1:
        width = 0
    else:
        width = math.ceil(math.log2(num_codes))

    suffix_to_code = {v: k for k, v in code_to_suffix.items()}
    max_len = max((len(s) for s in suffix_to_code), default=0)

    return CodeBook(
        width=width,
        node_to_code=node_to_code,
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
