import math
from dataclasses import dataclass

UNKNOWN_CODE = 0


@dataclass
class CodeBook:
    width: int
    node_to_code: dict
    code_to_suffix: dict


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

    return CodeBook(
        width=width,
        node_to_code=node_to_code,
        code_to_suffix=code_to_suffix,
    )


def encode_segment(content, codebook):
    if not content:
        return []

    # Rebuild a suffix-to-node lookup from code_to_suffix for trie walking
    # Actually we need the trie structure; codebook stores node ids.
    # Better approach: walk code_to_suffix to find longest prefix matches.
    # But that's slow. Instead, build a simple trie from the codebook.
    root, node_codes = _build_lookup_trie(codebook)

    codes = []
    node = root
    i = 0
    while i < len(content):
        char = content[i]
        if char in node["children"]:
            node = node["children"][char]
            i += 1
        else:
            if node is not root:
                codes.append(node["code"])
                node = root
                # re-consume char
            else:
                codes.append(UNKNOWN_CODE)
                i += 1

    if node is not root:
        codes.append(node["code"])

    return codes


def _build_lookup_trie(codebook):
    root = {"children": {}, "code": UNKNOWN_CODE}
    for code, suffix in codebook.code_to_suffix.items():
        node = root
        for char in suffix:
            if char not in node["children"]:
                node["children"][char] = {"children": {}, "code": UNKNOWN_CODE}
            node = node["children"][char]
        node["code"] = code
    return root, codebook.node_to_code
