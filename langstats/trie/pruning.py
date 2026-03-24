from langstats.trie.nodes import TrieNode, SuffixTrie


def prune(trie, threshold):
    new_trie = SuffixTrie()
    root_vc = sum(c.visit_count for c in trie.root.children.values())
    new_trie.root.visit_count = root_vc
    _prune_recursive(trie.root, new_trie.root, root_vc, threshold)
    return new_trie


def _prune_recursive(old_node, new_node, parent_vc, threshold):
    for char, child in old_node.children.items():
        prob = child.visit_count / parent_vc if parent_vc > 0 else 0
        if prob >= threshold:
            new_child = TrieNode()
            new_child.visit_count = child.visit_count
            new_node.children[char] = new_child
            _prune_recursive(child, new_child, parent_vc, threshold)
