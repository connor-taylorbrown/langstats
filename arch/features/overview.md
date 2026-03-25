# Loader Feature System

The API loader (`langstats/api/loader.py`) is being restructured from a
monolithic script into an orchestrator with pluggable features. Each feature
owns its own database tables, CLI arguments, and load/reload logic. The
orchestrator retains ownership of the core pipeline — dataset lifecycle, trie
construction, codebook persistence — and delegates downstream work to
registered features.

The motivating extension is code embeddings (`langstats.trie.embedding`),
which clusters codepoints by syntactic behaviour. Embedding and clustering
operate over the entire dataset, making the loader the natural place to drive
them. Rather than continue growing `loader.py`, we extract a feature interface
so that each concern (inverted index, embeddings, future features) is
self-contained and statically registered.

## Documents

- **[sketch.md](sketch.md)** — file structure, feature protocol, orchestrator
  flow, and design rationale
- **[test_plan.md](test_plan.md)** — test file layout, class/method inventory,
  migration from existing tests, and known gaps
- **[embedding.md](embedding.md)** — embedding feature spec: schema, CLI args,
  load/reload pseudocode, test plan, design decisions
- **[encode_neighbors.md](encode_neighbors.md)** — `/encode` enhancement:
  nearest-neighbor codes on committed/buffer entries
- **[pair_enrichment.md](pair_enrichment.md)** — `/pair` enhancement: replace
  flat codes list with `{code, length, cluster}` objects
- **[dataset_class.md](dataset_class.md)** — `Dataset` / `CachedDataset`
  refactor: unified data access and caching for request handlers
