import math
import numpy as np
import pytest
from langstats.trie.clustering import js_divergence, build_cluster_tree, _pairwise_jsd


class TestJSDivergenceIdentical:
    def test_identical(self):
        p = np.array([0.25, 0.25, 0.25, 0.25])
        assert js_divergence(p, p) == 0.0


class TestJSDivergenceSymmetric:
    def test_symmetric(self):
        p = np.array([0.7, 0.2, 0.1])
        q = np.array([0.1, 0.3, 0.6])
        assert js_divergence(p, q) == pytest.approx(js_divergence(q, p))


class TestJSDivergenceDisjoint:
    def test_disjoint_max(self):
        p = np.array([1.0, 0.0])
        q = np.array([0.0, 1.0])
        assert js_divergence(p, q) == pytest.approx(math.log(2))


class TestJSDivergenceKnownValue:
    def test_known(self):
        # JSD([0.5, 0.5], [1, 0])
        # m = [0.75, 0.25]
        # KL(p||m) = 0.5*ln(0.5/0.75) + 0.5*ln(0.5/0.25)
        #          = 0.5*ln(2/3) + 0.5*ln(2) = 0.5*(-0.4055 + 0.6931) = 0.1438
        # KL(q||m) = 1*ln(1/0.75) + 0*... = ln(4/3) = 0.2877
        # JSD = 0.5*(0.1438 + 0.2877) = 0.2158
        p = np.array([0.5, 0.5])
        q = np.array([1.0, 0.0])
        expected = 0.5 * (
            0.5 * math.log(0.5 / 0.75) + 0.5 * math.log(0.5 / 0.25)
            + 1.0 * math.log(1.0 / 0.75)
        )
        assert js_divergence(p, q) == pytest.approx(expected)


class TestEmptyMatrix:
    def test_empty(self):
        matrix = np.zeros((4, 4), dtype=np.int64)
        merges = build_cluster_tree(matrix)
        assert merges == []


class TestSingleActiveCode:
    def test_single(self):
        matrix = np.zeros((4, 4), dtype=np.int64)
        matrix[1, 2] = 5
        merges = build_cluster_tree(matrix)
        assert merges == []


class TestTwoCodesSingleMerge:
    def test_two_codes(self):
        matrix = np.zeros((4, 4), dtype=np.int64)
        matrix[0, 1] = 10
        matrix[1, 0] = 10
        merges = build_cluster_tree(matrix)
        assert len(merges) == 1
        left, right, dist = merges[0]
        assert {left, right} == {0, 1}
        assert dist > 0


class TestMergeOrderNearestFirst:
    def test_nearest_first(self):
        # A and B have similar distributions, C is different
        matrix = np.zeros((4, 4), dtype=np.int64)
        # Code 0 (A): transitions mostly to 3
        matrix[0, 3] = 90
        matrix[0, 2] = 10
        # Code 1 (B): transitions mostly to 3 (similar to A)
        matrix[1, 3] = 85
        matrix[1, 2] = 15
        # Code 2 (C): transitions mostly to 0 (very different)
        matrix[2, 0] = 95
        matrix[2, 1] = 5
        merges = build_cluster_tree(matrix)
        assert len(merges) == 2
        # First merge should be A(0) + B(1)
        assert {merges[0][0], merges[0][1]} == {0, 1}


class TestCompleteLinkageEffect:
    def test_complete_vs_single(self):
        # Four codes: 0, 1, 2, 3
        # 0 and 1 are each close to 2, but 0 and 1 are far from each other.
        # Complete linkage should merge 0+2 or 1+2 before merging 0+1,
        # because max(dist(0,1)) within {0,1} is large.
        # Under single linkage, 0+1 could merge early via chaining through 2.
        matrix = np.zeros((8, 8), dtype=np.int64)
        # Code 0: [80, 0, 20, 0, 0, 0, 0, 0]
        matrix[0, 0] = 80
        matrix[0, 2] = 20
        # Code 1: [0, 0, 20, 80, 0, 0, 0, 0]
        matrix[1, 2] = 20
        matrix[1, 3] = 80
        # Code 2: [40, 0, 10, 40, 10, 0, 0, 0]
        matrix[2, 0] = 40
        matrix[2, 2] = 10
        matrix[2, 3] = 40
        matrix[2, 4] = 10
        # Code 3: [0, 0, 0, 0, 50, 50, 0, 0] (different from all)
        matrix[3, 4] = 50
        matrix[3, 5] = 50
        merges = build_cluster_tree(matrix)
        # First merge should NOT be {0, 1} since they're far apart
        first_pair = {merges[0][0], merges[0][1]}
        assert first_pair != {0, 1}


class TestMergeDistancesMonotonic:
    def test_monotonic(self):
        matrix = np.zeros((4, 4), dtype=np.int64)
        matrix[0, 1] = 90
        matrix[0, 2] = 10
        matrix[1, 0] = 85
        matrix[1, 2] = 15
        matrix[2, 0] = 5
        matrix[2, 3] = 95
        merges = build_cluster_tree(matrix)
        distances = [d for _, _, d in merges]
        for i in range(len(distances) - 1):
            assert distances[i] <= distances[i + 1]


class TestInactiveCodesExcluded:
    def test_inactive_excluded(self):
        matrix = np.zeros((8, 8), dtype=np.int64)
        # Only codes 2 and 5 are active
        matrix[2, 3] = 10
        matrix[5, 6] = 10
        merges = build_cluster_tree(matrix)
        assert len(merges) == 1
        all_codes = {merges[0][0], merges[0][1]}
        assert all_codes == {2, 5}


class TestJSDBounded:
    def test_all_distances_in_range(self):
        rng = np.random.default_rng(99)
        matrix = rng.integers(0, 100, size=(16, 16))
        merges = build_cluster_tree(matrix)
        for _, _, d in merges:
            assert 0 <= d <= math.log(2) + 1e-9


class TestJSDNonNegative:
    def test_non_negative(self):
        p = np.array([0.99, 0.01])
        q = np.array([0.01, 0.99])
        assert js_divergence(p, q) >= 0


class TestSparseRowNoNaN:
    def test_sparse_rows(self):
        matrix = np.zeros((8, 8), dtype=np.int64)
        matrix[0, 0] = 1
        matrix[3, 7] = 1
        merges = build_cluster_tree(matrix)
        assert len(merges) == 1
        _, _, d = merges[0]
        assert np.isfinite(d)


class TestPairwiseJSDMatchesScalar:
    def test_vectorised_matches_scalar(self):
        rng = np.random.default_rng(7)
        raw = rng.random((5, 10)) + 1e-12
        P = raw / raw.sum(axis=1, keepdims=True)
        dist = _pairwise_jsd(P)
        for i in range(P.shape[0]):
            for j in range(P.shape[0]):
                expected = js_divergence(P[i], P[j])
                assert dist[i, j] == pytest.approx(expected, abs=1e-12)


class TestDeterministic:
    def test_deterministic(self):
        rng = np.random.default_rng(42)
        matrix = rng.integers(0, 100, size=(8, 8))
        merges1 = build_cluster_tree(matrix)
        merges2 = build_cluster_tree(matrix)
        assert merges1 == merges2
