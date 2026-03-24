import numpy as np
from scipy.cluster.hierarchy import fcluster

from langstats.trie.clustering import (
    EPSILON,
    build_cluster_tree,
    _pairwise_jsd,
)


def sample_landmarks(matrix, m, rng=None):
    """Select up to *m* landmark row indices, weighted by row frequency.

    Rows with higher total counts are more likely to be selected.
    Returns a sorted array of original row indices.
    """
    row_sums = matrix.sum(axis=1).astype(float)
    active = np.where(row_sums > 0)[0]

    if len(active) <= m:
        return active

    rng = np.random.default_rng(rng)
    weights = row_sums[active]
    weights /= weights.sum()
    chosen = rng.choice(active, size=m, replace=False, p=weights)
    return np.sort(chosen)


def cluster_landmarks(matrix, landmarks, threshold):
    """Full agglomerative clustering on a landmark subset.

    Returns
    -------
    labels : ndarray of shape (len(landmarks),)
        1-indexed cluster id for each landmark.
    centroids : ndarray of shape (k, d)
        Mean distribution per cluster (row-stochastic).
    merges : list of (left, right, distance)
        Dendrogram over the landmark sub-matrix.
    """
    from scipy.cluster.hierarchy import linkage
    from scipy.spatial.distance import squareform

    sub = matrix[landmarks]
    merges = build_cluster_tree(sub)

    # Reconstruct scipy Z from merges so we can call fcluster
    smoothed = sub.astype(float) + EPSILON
    P = smoothed / smoothed.sum(axis=1, keepdims=True)
    dist = _pairwise_jsd(P)
    condensed = squareform(dist, checks=False)
    Z = linkage(condensed, method="complete")
    labels = fcluster(Z, t=threshold, criterion="distance")

    # Build centroids as mean distribution per cluster
    k = int(labels.max())
    centroids = np.zeros((k, P.shape[1]))
    for c in range(k):
        centroids[c] = P[labels == c + 1].mean(axis=0)
    centroids /= centroids.sum(axis=1, keepdims=True)

    return labels, centroids, merges


def _rectangular_jsd(P, centroids):
    """JSD from each row of P to each centroid. Returns (len(P), k) array."""
    # M[i, j, :] = 0.5 * (P[i] + centroids[j])
    M = 0.5 * (P[:, np.newaxis, :] + centroids[np.newaxis, :, :])

    Px = P[:, np.newaxis, :]
    kl_pm = np.sum(
        np.where(Px > 0, Px * np.log(np.where(Px > 0, Px, 1.0) / M), 0.0),
        axis=2,
    )
    C = centroids[np.newaxis, :, :]
    kl_qm = np.sum(
        np.where(C > 0, C * np.log(np.where(C > 0, C, 1.0) / M), 0.0),
        axis=2,
    )
    return 0.5 * (kl_pm + kl_qm)


def assign_remaining(matrix, landmarks, labels, centroids):
    """Assign every active row to its nearest cluster centroid.

    Landmark rows keep their given labels. Non-landmark active rows are
    assigned to the centroid with the smallest JSD.

    Returns
    -------
    full_labels : dict[int, int]
        Mapping from original row index to 1-indexed cluster id.
    """
    row_sums = matrix.sum(axis=1).astype(float)
    active = np.where(row_sums > 0)[0]
    landmark_set = set(landmarks.tolist())

    full_labels = {}
    for i, lm in enumerate(landmarks):
        full_labels[int(lm)] = int(labels[i])

    remaining = np.array([i for i in active if i not in landmark_set])
    if len(remaining) == 0:
        return full_labels

    smoothed = matrix[remaining].astype(float) + EPSILON
    P_rem = smoothed / smoothed.sum(axis=1, keepdims=True)

    distances = _rectangular_jsd(P_rem, centroids)
    nearest = distances.argmin(axis=1) + 1  # 1-indexed

    for idx, row_id in enumerate(remaining):
        full_labels[int(row_id)] = int(nearest[idx])

    return full_labels


def cluster_two_phase(matrix, m=2000, threshold=0.2, seed=None):
    """Two-phase landmark clustering over a transition matrix.

    1. Sample *m* landmarks (frequency-weighted).
    2. Agglomerative complete-linkage clustering on landmarks.
    3. Assign remaining codes to nearest landmark cluster centroid.

    Returns
    -------
    full_labels : dict[int, int]
        Row index -> 1-indexed cluster id for every active row.
    merges : list of (left, right, distance)
        Dendrogram over the landmark sub-matrix.
    """
    landmarks = sample_landmarks(matrix, m, rng=seed)

    if len(landmarks) <= 1:
        if len(landmarks) == 1:
            return {int(landmarks[0]): 1}, []
        return {}, []

    labels, centroids, merges = cluster_landmarks(matrix, landmarks, threshold)

    full_labels = assign_remaining(matrix, landmarks, labels, centroids)
    return full_labels, merges
