# langstats

Multilingual plain-text segmentation and analysis toolkit.

## Structure

```
langstats/
  segmentation/
    rules.py       — punctuation rule maps (open/close, per script)
    segment.py     — segment(text) -> nonclustered index
  trie/
    nodes.py       — TrieNode, SuffixTrie (LZW-style dictionary)
    counting.py    — build_trie(text, segments) -> SuffixTrie
    pruning.py     — prune(trie, threshold) -> SuffixTrie
    encoding.py    — build_codebook(trie), encode_segment(content, codebook)
    clustering.py  — js_divergence, build_cluster_tree (AHC over transition rows)
  analysis/
    loader.py      — segment_file(path), encode_file(path, codebook) -> DataFrame
    trie_frame.py  — trie_to_frame(trie) -> DataFrame
    corpus.py      — CorpusConfig (archive iterator with paging/cutoff)
    pipeline.py    — build_corpus_trie, encode_corpus, build_transition_matrix
data/              — test corpus (English, Hebrew, mixed)
data/subs/         — OpenSubtitles parallel corpus archives
tests/             — parallel test tree
```

## Segmentation

`segment(text)` returns a list of `(offset, open_len, close_offset, phrase_len)` tuples — a nonclustered index into the source text. Phrases are delimited by prosodic punctuation (periods, commas, question marks, etc.) with script-aware disambiguation:

- **Latin**: full stop closes only before whitespace/EOF/quotes (not mid-abbreviation)
- **CJK**: ideographic full stop and brackets close unconditionally
- **Hebrew**: geresh/gershayim disambiguated by context (acronym vs. quotation)

## Usage

```python
from langstats.analysis.loader import segment_file

df = segment_file("data/english.txt")
df.head()
```

Columns: `offset`, `open`, `phrase`, `close`. Concatenating `open + phrase + close` reconstructs the original text.

## Trie

`build_trie(text, segments)` constructs an LZW-style suffix trie from segment content spans (excluding open/close punctuation). Each node tracks `visit_count` — how many times the LZW walk passed through it across all segments. The walk resets to root on each dictionary miss, re-consuming the breaking character.

```python
from langstats.segmentation.segment import segment
from langstats.trie.counting import build_trie
from langstats.analysis.trie_frame import trie_to_frame

text = open("data/english.txt").read()
trie = build_trie(text, segment(text))
df = trie_to_frame(trie)
df.head()
```

Columns: `suffix`, `visit_count`. Sorted by visit count descending.

## Pruning

`prune(trie, threshold)` returns a new trie containing only nodes whose marginal probability meets the threshold. For each node, `P(suffix) = node.visit_count / total`, where `total` is the root's visit count (sum of all root children). Nodes below the threshold are removed along with their entire subtree. Since a child's visit count is always <= its parent's, ancestor survival is guaranteed. The original trie is not modified.

```python
from langstats.trie.pruning import prune

pruned = prune(trie, threshold=0.1)
df = trie_to_frame(pruned)
df.head()
```

## Encoding

`build_codebook(trie)` assigns a fixed-width integer code to each node via sorted DFS (code 0 is reserved for unknown characters). The code width is `ceil(log2(num_codes))`, derived from the pruned trie's size. `encode_segment(content, codebook)` walks the trie greedily — on a miss, it emits the code for the longest match and re-consumes the breaking character.

```python
from langstats.trie.encoding import build_codebook, encode_segment

codebook = build_codebook(pruned)
codes = encode_segment("Hello", codebook)
codebook.width        # bits per code
codebook.code_to_suffix  # int -> str mapping
```

`encode_file` and `encode_corpus` provide file-level and corpus-level convenience wrappers:

```python
from langstats.analysis.loader import encode_file
from langstats.analysis.pipeline import encode_corpus

# Single file -> DataFrame with codes column
df = encode_file("data/english.txt", codebook)

# Corpus -> generator of (content, codes) tuples
for content, codes in encode_corpus(config, codebook):
    ...
```

## Transition matrix

`build_transition_matrix(config, codebook)` streams encoded segments and counts code-to-code transitions into a `2^width × 2^width` numpy matrix. Transitions do not cross segment boundaries.

```python
from langstats.analysis.pipeline import build_transition_matrix

matrix = build_transition_matrix(config, codebook)
matrix.shape  # (2**codebook.width, 2**codebook.width)
```

## Clustering

`build_cluster_tree(matrix)` performs agglomerative hierarchical clustering over the transition matrix rows using Jensen-Shannon divergence with complete linkage. Each row is normalised to a probability distribution (the next-code distribution for that code). Codes with no transitions are excluded. Returns a list of `(left, right, distance)` merge triples with non-decreasing distances.

```python
from langstats.trie.clustering import build_cluster_tree

merges = build_cluster_tree(matrix)
for left, right, dist in merges:
    print(f"merge {left} + {right}  (JSD = {dist:.4f})")
```

## Corpus pipeline

`CorpusConfig` streams pages from a zipped parallel corpus archive. `build_corpus_trie` segments each page and accumulates into a single trie.

```python
from langstats.analysis.corpus import CorpusConfig
from langstats.analysis.pipeline import build_corpus_trie
from langstats.analysis.trie_frame import trie_to_frame

config = CorpusConfig(
    archive="data/subs/en-he.txt.zip",
    lang="he",
    page_size=1000,  # lines per page
    cutoff=5,        # stop after 5 pages (omit for full corpus)
)
trie = build_corpus_trie(config)
df = trie_to_frame(trie)
df.head()
```

## Tests

```
python3 -m pytest tests/ -v
```
