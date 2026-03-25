from __future__ import annotations

from functools import lru_cache


class Dataset:
    """Read-only view of a single (archive, lang) dataset.

    Constructed with fetch callables that provide the raw data.
    Handlers call the public methods; they never see a connection
    or a dataset_id.
    """

    def __init__(self, dataset_id, *, codebook_fn, continuations_fn,
                 clusters_fn, neighbors_fn, segments_fn):
        self._dataset_id = dataset_id
        self._codebook_fn = codebook_fn
        self._continuations_fn = continuations_fn
        self._clusters_fn = clusters_fn
        self._neighbors_fn = neighbors_fn
        self._segments_fn = segments_fn

    @property
    def dataset_id(self):
        return self._dataset_id

    def codebook(self):
        return self._codebook_fn(self._dataset_id)

    def continuations(self, buffer):
        codebook = self.codebook()
        return self._continuations_fn(
            self._dataset_id, buffer, codebook.suffix_to_code,
        )

    def clusters(self):
        return self._clusters_fn(self._dataset_id)

    def neighbors(self, codes, *, k, min_sim):
        return self._neighbors_fn(
            self._dataset_id, codes, k=k, min_sim=min_sim,
        )

    def segments(self, line):
        return self._segments_fn(self._dataset_id, line)


class CachedDataset:
    """Caching decorator for Dataset.

    Shares the same public interface. Handlers don't know
    whether they hold a Dataset or a CachedDataset.
    """

    def __init__(self, inner, *, continuations_maxsize=4096):
        self._inner = inner
        self._codebook_cache = None
        self._clusters_cache = None
        self._continuations_lru = lru_cache(maxsize=continuations_maxsize)(
            self._inner.continuations
        )

    @property
    def dataset_id(self):
        return self._inner.dataset_id

    def codebook(self):
        if self._codebook_cache is None:
            self._codebook_cache = self._inner.codebook()
        return self._codebook_cache

    def continuations(self, buffer):
        return self._continuations_lru(buffer)

    def clusters(self):
        if self._clusters_cache is None:
            self._clusters_cache = self._inner.clusters()
        return self._clusters_cache

    def neighbors(self, codes, *, k, min_sim):
        return self._inner.neighbors(codes, k=k, min_sim=min_sim)

    def segments(self, line):
        return self._inner.segments(line)

    def cache_info(self):
        return self._continuations_lru.cache_info()
