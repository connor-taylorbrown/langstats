import pandas as pd


def trie_to_frame(trie):
    rows = []
    stack = [(trie.root, "")]
    while stack:
        node, prefix = stack.pop()
        for char, child in node.children.items():
            suffix = prefix + char
            rows.append({"suffix": suffix, "visit_count": child.visit_count})
            stack.append((child, suffix))
    df = pd.DataFrame(rows, columns=["suffix", "visit_count"])
    return df.sort_values("visit_count", ascending=False).reset_index(drop=True)
