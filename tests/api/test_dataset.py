from langstats.api.dataset import Dataset, CachedDataset


# -- Dataset delegation ------------------------------------------------------

class TestDataset:
    def _make_dataset(self, **overrides):
        defaults = dict(
            codebook_fn=lambda did: "codebook_result",
            continuations_fn=lambda did, buf, s2c: ["cont_result"],
            clusters_fn=lambda did: {1: 0, 2: 1},
            neighbors_fn=lambda did, codes, k, min_sim: {1: [(2, 0.9)]},
            segments_fn=lambda did, line: [{"content": "hello"}],
        )
        defaults.update(overrides)
        return Dataset(dataset_id=42, **defaults)

    def test_codebook_delegates_to_fn(self):
        calls = []
        ds = self._make_dataset(codebook_fn=lambda did: (calls.append(did), "cb")[1])
        result = ds.codebook()
        assert result == "cb"
        assert calls == [42]

    def test_continuations_delegates_to_fn(self):
        calls = []

        def cont_fn(did, buf, s2c):
            calls.append((did, buf))
            return ["c"]

        ds = self._make_dataset(
            continuations_fn=cont_fn,
            codebook_fn=lambda did: type("CB", (), {"suffix_to_code": {"a": 1}})(),
        )
        result = ds.continuations("th")
        assert result == ["c"]
        assert calls == [(42, "th")]

    def test_clusters_delegates_to_fn(self):
        calls = []
        ds = self._make_dataset(clusters_fn=lambda did: (calls.append(did), {1: 0})[1])
        result = ds.clusters()
        assert result == {1: 0}
        assert calls == [42]

    def test_neighbors_delegates_to_fn(self):
        calls = []

        def neigh_fn(did, codes, k, min_sim):
            calls.append((did, codes, k, min_sim))
            return {1: [(2, 0.8)]}

        ds = self._make_dataset(neighbors_fn=neigh_fn)
        result = ds.neighbors([1], k=3, min_sim=0.5)
        assert result == {1: [(2, 0.8)]}
        assert calls == [(42, [1], 3, 0.5)]

    def test_segments_delegates_to_fn(self):
        calls = []

        def seg_fn(did, line):
            calls.append((did, line))
            return [{"content": "hi"}]

        ds = self._make_dataset(segments_fn=seg_fn)
        result = ds.segments(7)
        assert result == [{"content": "hi"}]
        assert calls == [(42, 7)]

    def test_dataset_id_exposed(self):
        ds = self._make_dataset()
        assert ds.dataset_id == 42


# -- CachedDataset -----------------------------------------------------------

class TestCachedDataset:
    def _make_inner(self, **overrides):
        defaults = dict(
            codebook_fn=lambda did: "codebook",
            continuations_fn=lambda did, buf, s2c: [buf],
            clusters_fn=lambda did: {1: 0},
            neighbors_fn=lambda did, codes, k, min_sim: {},
            segments_fn=lambda did, line: [],
        )
        defaults.update(overrides)
        return Dataset(dataset_id=1, **defaults)

    def test_codebook_cached(self):
        call_count = 0

        def cb_fn(did):
            nonlocal call_count
            call_count += 1
            return f"cb_{call_count}"

        inner = self._make_inner(codebook_fn=cb_fn)
        cached = CachedDataset(inner)
        r1 = cached.codebook()
        r2 = cached.codebook()
        assert r1 is r2
        assert call_count == 1

    def test_clusters_cached(self):
        call_count = 0

        def cl_fn(did):
            nonlocal call_count
            call_count += 1
            return {1: call_count}

        inner = self._make_inner(clusters_fn=cl_fn)
        cached = CachedDataset(inner)
        r1 = cached.clusters()
        r2 = cached.clusters()
        assert r1 is r2
        assert call_count == 1

    def test_continuations_lru_hit(self):
        call_count = 0

        def cont_fn(did, buf, s2c):
            nonlocal call_count
            call_count += 1
            return [f"cont_{buf}"]

        inner = self._make_inner(
            continuations_fn=cont_fn,
            codebook_fn=lambda did: type("CB", (), {"suffix_to_code": {}})(),
        )
        cached = CachedDataset(inner)
        r1 = cached.continuations("th")
        r2 = cached.continuations("th")
        assert r1 == r2
        assert call_count == 1

    def test_continuations_lru_miss(self):
        call_count = 0

        def cont_fn(did, buf, s2c):
            nonlocal call_count
            call_count += 1
            return [f"cont_{buf}"]

        inner = self._make_inner(
            continuations_fn=cont_fn,
            codebook_fn=lambda did: type("CB", (), {"suffix_to_code": {}})(),
        )
        cached = CachedDataset(inner)
        cached.continuations("th")
        cached.continuations("ca")
        assert call_count == 2

    def test_continuations_lru_eviction(self):
        call_count = 0

        def cont_fn(did, buf, s2c):
            nonlocal call_count
            call_count += 1
            return [f"cont_{buf}"]

        inner = self._make_inner(
            continuations_fn=cont_fn,
            codebook_fn=lambda did: type("CB", (), {"suffix_to_code": {}})(),
        )
        cached = CachedDataset(inner, continuations_maxsize=2)
        cached.continuations("a")
        cached.continuations("b")
        cached.continuations("c")  # evicts "a"
        cached.continuations("a")  # miss
        assert call_count == 4

    def test_neighbors_not_cached(self):
        call_count = 0

        def neigh_fn(did, codes, k, min_sim):
            nonlocal call_count
            call_count += 1
            return {}

        inner = self._make_inner(neighbors_fn=neigh_fn)
        cached = CachedDataset(inner)
        cached.neighbors([1], k=5, min_sim=0.3)
        cached.neighbors([1], k=5, min_sim=0.3)
        assert call_count == 2

    def test_cache_info_exposed(self):
        inner = self._make_inner(
            codebook_fn=lambda did: type("CB", (), {"suffix_to_code": {}})(),
        )
        cached = CachedDataset(inner)
        info = cached.cache_info()
        assert hasattr(info, "hits")
        assert hasattr(info, "misses")

    def test_dataset_id_exposed(self):
        inner = self._make_inner()
        cached = CachedDataset(inner)
        assert cached.dataset_id == 1
