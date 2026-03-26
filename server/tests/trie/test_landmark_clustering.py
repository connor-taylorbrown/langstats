import math
import numpy as np
import pytest
from langstats.trie.landmark_clustering import (
    sample_landmarks,
    cluster_landmarks,
    assign_remaining,
    cluster_two_phase,
)


# ---------------------------------------------------------------------------
# sample_landmarks
# ---------------------------------------------------------------------------

class TestSampleLandmarksActive:
    def test_only_active_rows_selected(self):
        matrix = np.zeros((10, 10), dtype=np.int64)
        matrix[2, 3] = 5
        matrix[7, 1] = 10
        landmarks = sample_landmarks(matrix, m=2, rng=0)
        assert set(landmarks).issubset({2, 7})


class TestSampleLandmarksSize:
    def test_returns_exactly_m(self):
        rng = np.random.default_rng(0)
        matrix = rng.integers(1, 50, size=(100, 20))
        landmarks = sample_landmarks(matrix, m=10, rng=0)
        assert len(landmarks) == 10


class TestSampleLandmarksSmallMatrix:
    def test_returns_all_when_active_leq_m(self):
        matrix = np.zeros((5, 5), dtype=np.int64)
        matrix[0, 1] = 1
        matrix[3, 4] = 1
        landmarks = sample_landmarks(matrix, m=10, rng=0)
        assert set(landmarks) == {0, 3}


class TestSampleLandmarksDeterministic:
    def test_same_seed_same_result(self):
        rng = np.random.default_rng(0)
        matrix = rng.integers(1, 50, size=(100, 20))
        a = sample_landmarks(matrix, m=10, rng=42)
        b = sample_landmarks(matrix, m=10, rng=42)
        np.testing.assert_array_equal(a, b)


class TestSampleLandmarksEmpty:
    def test_empty_matrix(self):
        matrix = np.zeros((8, 8), dtype=np.int64)
        landmarks = sample_landmarks(matrix, m=5, rng=0)
        assert len(landmarks) == 0


class TestSampleLandmarksFrequencyBias:
    def test_high_frequency_row_favoured(self):
        matrix = np.zeros((20, 4), dtype=np.int64)
        # Row 5 has overwhelmingly high frequency
        matrix[5, :] = 10_000
        # All other active rows have count 1
        for i in range(20):
            if i != 5:
                matrix[i, 0] = 1
        hits = sum(
            5 in sample_landmarks(matrix, m=1, rng=seed)
            for seed in range(200)
        )
        assert hits > 190  # should be selected nearly always


class TestSampleLandmarksNoDuplicates:
    def test_no_duplicate_indices(self):
        rng = np.random.default_rng(0)
        matrix = rng.integers(1, 50, size=(100, 20))
        landmarks = sample_landmarks(matrix, m=30, rng=0)
        assert len(landmarks) == len(set(landmarks))


class TestSampleLandmarksZeroWeightExcluded:
    def test_zero_rows_never_selected(self):
        matrix = np.zeros((50, 10), dtype=np.int64)
        matrix[10, 3] = 100
        matrix[20, 5] = 100
        for seed in range(100):
            landmarks = sample_landmarks(matrix, m=1, rng=seed)
            assert landmarks[0] in (10, 20)


# ---------------------------------------------------------------------------
# cluster_landmarks
# ---------------------------------------------------------------------------

class TestClusterLandmarksCentroidsAreDistributions:
    def test_centroids_sum_to_one(self):
        matrix = np.zeros((8, 8), dtype=np.int64)
        matrix[0, 1] = 90
        matrix[0, 2] = 10
        matrix[1, 1] = 85
        matrix[1, 2] = 15
        matrix[2, 0] = 5
        matrix[2, 3] = 95
        landmarks = np.array([0, 1, 2])
        labels, centroids, _ = cluster_landmarks(matrix, landmarks, threshold=0.5)
        for row in centroids:
            assert row.sum() == pytest.approx(1.0)


class TestClusterLandmarksCentroidsNoNaN:
    def test_no_nan_with_sparse_rows(self):
        matrix = np.zeros((8, 8), dtype=np.int64)
        matrix[0, 0] = 1
        matrix[3, 7] = 1
        landmarks = np.array([0, 3])
        labels, centroids, _ = cluster_landmarks(matrix, landmarks, threshold=1.0)
        assert np.all(np.isfinite(centroids))


class TestClusterLandmarksThresholdAffectsK:
    def test_lower_threshold_more_clusters(self):
        rng = np.random.default_rng(42)
        matrix = rng.integers(0, 100, size=(20, 20))
        active = np.where(matrix.sum(axis=1) > 0)[0]
        labels_low, _, _ = cluster_landmarks(matrix, active, threshold=0.01)
        labels_high, _, _ = cluster_landmarks(matrix, active, threshold=1.0)
        assert len(set(labels_low)) >= len(set(labels_high))


class TestClusterLandmarksSingleCluster:
    def test_high_threshold_one_cluster(self):
        rng = np.random.default_rng(42)
        matrix = rng.integers(0, 100, size=(8, 8))
        active = np.where(matrix.sum(axis=1) > 0)[0]
        labels, centroids, _ = cluster_landmarks(matrix, active, threshold=math.log(2) + 1.0)
        assert len(set(labels)) == 1
        assert centroids.shape[0] == 1


class TestClusterLandmarksMergesMatchBuildClusterTree:
    def test_merges_match(self):
        from langstats.trie.clustering import build_cluster_tree
        matrix = np.zeros((6, 6), dtype=np.int64)
        matrix[0, 1] = 90
        matrix[0, 2] = 10
        matrix[1, 1] = 85
        matrix[1, 2] = 15
        matrix[3, 0] = 5
        matrix[3, 5] = 95
        landmarks = np.array([0, 1, 3])
        _, _, merges_lm = cluster_landmarks(matrix, landmarks, threshold=0.01)
        merges_full = build_cluster_tree(matrix[landmarks])
        assert len(merges_lm) == len(merges_full)
        for (_, _, d1), (_, _, d2) in zip(merges_lm, merges_full):
            assert d1 == pytest.approx(d2)


# ---------------------------------------------------------------------------
# assign_remaining
# ---------------------------------------------------------------------------

class TestAssignIdenticalDistribution:
    def test_matches_landmark(self):
        matrix = np.zeros((6, 4), dtype=np.int64)
        # Landmark rows
        matrix[0] = [90, 10, 0, 0]
        matrix[1] = [0, 0, 10, 90]
        # Non-landmark identical to row 0
        matrix[3] = [90, 10, 0, 0]
        landmarks = np.array([0, 1])
        labels = np.array([1, 2])
        # Centroid for cluster 1 ≈ [0.9, 0.1, 0, 0]; cluster 2 ≈ [0, 0, 0.1, 0.9]
        centroids = np.array([[0.9, 0.1, 0.0, 0.0], [0.0, 0.0, 0.1, 0.9]])
        full = assign_remaining(matrix, landmarks, labels, centroids)
        assert full[3] == full[0]  # same cluster as landmark 0


class TestAssignAllActiveCovered:
    def test_all_active_assigned(self):
        rng = np.random.default_rng(7)
        matrix = rng.integers(0, 50, size=(30, 10))
        active = set(np.where(matrix.sum(axis=1) > 0)[0])
        landmarks = np.array(sorted(active)[:5])
        labels = np.arange(1, len(landmarks) + 1)
        smoothed = matrix[landmarks].astype(float) + 1e-12
        centroids = smoothed / smoothed.sum(axis=1, keepdims=True)
        full = assign_remaining(matrix, landmarks, labels, centroids)
        assert set(full.keys()) == active


class TestAssignLandmarksKeepLabels:
    def test_landmarks_unchanged(self):
        matrix = np.zeros((6, 4), dtype=np.int64)
        matrix[0] = [90, 10, 0, 0]
        matrix[1] = [0, 0, 10, 90]
        matrix[3] = [50, 50, 0, 0]
        landmarks = np.array([0, 1])
        labels = np.array([1, 2])
        centroids = np.array([[0.9, 0.1, 0.0, 0.0], [0.0, 0.0, 0.1, 0.9]])
        full = assign_remaining(matrix, landmarks, labels, centroids)
        assert full[0] == 1
        assert full[1] == 2


class TestAssignInactiveExcluded:
    def test_zero_rows_absent(self):
        matrix = np.zeros((6, 4), dtype=np.int64)
        matrix[0] = [90, 10, 0, 0]
        matrix[1] = [0, 0, 10, 90]
        landmarks = np.array([0, 1])
        labels = np.array([1, 2])
        centroids = np.array([[0.9, 0.1, 0.0, 0.0], [0.0, 0.0, 0.1, 0.9]])
        full = assign_remaining(matrix, landmarks, labels, centroids)
        for i in (2, 3, 4, 5):
            assert i not in full


class TestAssignNearestCentroidWins:
    def test_nearest(self):
        matrix = np.zeros((6, 4), dtype=np.int64)
        matrix[0] = [100, 0, 0, 0]
        matrix[1] = [0, 0, 0, 100]
        # Row 3 is close to row 0
        matrix[3] = [95, 5, 0, 0]
        landmarks = np.array([0, 1])
        labels = np.array([1, 2])
        centroids = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]])
        full = assign_remaining(matrix, landmarks, labels, centroids)
        assert full[3] == 1


# ---------------------------------------------------------------------------
# cluster_two_phase (end-to-end)
# ---------------------------------------------------------------------------

class TestTwoPhaseSmallExact:
    def test_all_codes_are_landmarks(self):
        """When n <= m, every active code is a landmark."""
        rng = np.random.default_rng(42)
        matrix = rng.integers(0, 100, size=(8, 8))
        full_labels, merges = cluster_two_phase(matrix, m=100, threshold=0.2, seed=0)
        active = set(np.where(matrix.sum(axis=1) > 0)[0])
        assert set(full_labels.keys()) == active


class TestTwoPhaseDeterministic:
    def test_same_seed_same_result(self):
        rng = np.random.default_rng(42)
        matrix = rng.integers(0, 100, size=(50, 50))
        a_labels, a_merges = cluster_two_phase(matrix, m=10, threshold=0.2, seed=7)
        b_labels, b_merges = cluster_two_phase(matrix, m=10, threshold=0.2, seed=7)
        assert a_labels == b_labels
        assert a_merges == b_merges


class TestTwoPhaseLargeNoErrors:
    def test_runs_cleanly(self):
        rng = np.random.default_rng(99)
        matrix = rng.integers(0, 20, size=(1000, 50))
        full_labels, merges = cluster_two_phase(matrix, m=50, threshold=0.3, seed=0)
        active = set(np.where(matrix.sum(axis=1) > 0)[0])
        assert set(full_labels.keys()) == active
        for code, label in full_labels.items():
            assert isinstance(label, (int, np.integer))
        for _, _, d in merges:
            assert np.isfinite(d)


class TestTwoPhaseLabelsContiguous:
    def test_contiguous(self):
        rng = np.random.default_rng(42)
        matrix = rng.integers(0, 100, size=(30, 20))
        full_labels, _ = cluster_two_phase(matrix, m=10, threshold=0.2, seed=0)
        label_vals = set(full_labels.values())
        assert label_vals == set(range(1, max(label_vals) + 1))


class TestTwoPhaseEmpty:
    def test_empty_matrix(self):
        matrix = np.zeros((10, 10), dtype=np.int64)
        full_labels, merges = cluster_two_phase(matrix, m=5, threshold=0.2, seed=0)
        assert full_labels == {}
        assert merges == []


class TestTwoPhaseClusterCountMonotonic:
    def test_more_clusters_at_lower_threshold(self):
        rng = np.random.default_rng(42)
        matrix = rng.integers(0, 100, size=(50, 50))
        labels_low, _ = cluster_two_phase(matrix, m=20, threshold=0.05, seed=0)
        labels_high, _ = cluster_two_phase(matrix, m=20, threshold=0.5, seed=0)
        k_low = len(set(labels_low.values()))
        k_high = len(set(labels_high.values()))
        assert k_low >= k_high
