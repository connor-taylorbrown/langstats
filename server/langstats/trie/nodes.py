class TrieNode:
    __slots__ = ('children', 'visit_count')

    def __init__(self):
        self.children = {}
        self.visit_count = 0


class SuffixTrie:
    def __init__(self):
        self.root = TrieNode()

    def insert_segment(self, content):
        node = self.root
        i = 0
        while i < len(content):
            char = content[i]
            if char in node.children:
                node = node.children[char]
                node.visit_count += 1
                i += 1
            else:
                child = TrieNode()
                child.visit_count = 1
                node.children[char] = child
                if node is self.root:
                    node = self.root
                    i += 1
                else:
                    node = self.root
                    # re-consume char from root

    def lookup(self, prefix):
        node = self.root
        for char in prefix:
            if char not in node.children:
                return None
            node = node.children[char]
        return node
