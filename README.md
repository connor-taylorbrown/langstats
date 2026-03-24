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
  analysis/
    loader.py      — segment_file(path) -> DataFrame
    trie_frame.py  — trie_to_frame(trie) -> DataFrame
    corpus.py      — CorpusConfig (archive iterator with paging/cutoff)
    pipeline.py    — build_corpus_trie(config) -> SuffixTrie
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
