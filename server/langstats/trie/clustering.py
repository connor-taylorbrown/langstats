import numpy as np
from scipy.cluster.hierarchy import linkage
from scipy.spatial.distance import squareform

EPSILON = 1e-12


def js_divergence(p, q):
    m = 0.5 * (p + q)
    return 0.5 * (_kl(p, m) + _kl(q, m))


def _kl(p, q):
    mask = (p > 0) & (q > 0)
    return np.sum(p[mask] * np.log(p[mask] / q[mask]))


def _pairwise_jsd(P):
    """Vectorised pairwise Jensen-Shannon divergence for row-stochastic P."""
    # M[i,j,:] = 0.5 * (P[i] + P[j])
    M = 0.5 * (P[:, np.newaxis, :] + P[np.newaxis, :, :])

    # With smoothing, all entries > 0, so log is safe everywhere
    kl_pm = np.sum(
        np.where(P[:, np.newaxis, :] > 0,
                 P[:, np.newaxis, :] * np.log(P[:, np.newaxis, :] / M),
                 0.0),
        axis=2,
    )
    kl_qm = np.sum(
        np.where(P[np.newaxis, :, :] > 0,
                 P[np.newaxis, :, :] * np.log(P[np.newaxis, :, :] / M),
                 0.0),
        axis=2,
    )
    dist = 0.5 * (kl_pm + kl_qm)
    # Clamp diagonal and any floating-point noise to zero
    np.fill_diagonal(dist, 0.0)
    return dist


def build_cluster_tree(matrix):
    row_sums = matrix.sum(axis=1)
    active = [i for i in range(matrix.shape[0]) if row_sums[i] > 0]
    n = len(active)
    if n <= 1:
        return []

    # Additive smoothing then normalise to distributions
    smoothed = matrix[active].astype(float) + EPSILON
    P = smoothed / smoothed.sum(axis=1, keepdims=True)

    # Vectorised pairwise JSD
    dist = _pairwise_jsd(P)

    # Agglomerative clustering via scipy (complete linkage, O(n² log n))
    condensed = squareform(dist, checks=False)
    Z = linkage(condensed, method="complete")

    # Convert scipy merge matrix back to (left_code_id, right_code_id, distance)
    # scipy indices 0..n-1 correspond to active[0..n-1]; higher indices are merges
    cluster_members = {i: frozenset([i]) for i in range(n)}
    merges = []
    for step, (ci, cj, d, _) in enumerate(Z):
        ci, cj = int(ci), int(cj)
        left = active[min(cluster_members[ci])]
        right = active[min(cluster_members[cj])]
        merges.append((left, right, float(d)))
        cluster_members[n + step] = cluster_members[ci] | cluster_members[cj]

    return merges
