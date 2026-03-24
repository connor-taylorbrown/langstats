import numpy as np


def js_divergence(p, q):
    m = 0.5 * (p + q)
    return 0.5 * (_kl(p, m) + _kl(q, m))


def _kl(p, q):
    mask = p > 0
    return np.sum(p[mask] * np.log(p[mask] / q[mask]))


def build_cluster_tree(matrix):
    row_sums = matrix.sum(axis=1, keepdims=True).astype(float)
    P = np.divide(
        matrix, row_sums,
        where=row_sums > 0,
        out=np.zeros(matrix.shape, dtype=float),
    )

    active = [i for i in range(P.shape[0]) if row_sums[i, 0] > 0]
    n = len(active)
    if n <= 1:
        return []

    # Pairwise JSD matrix over active codes
    dist = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            d = js_divergence(P[active[i]], P[active[j]])
            dist[i, j] = dist[j, i] = d

    # Agglomerative clustering with complete linkage
    # Map active index -> cluster (set of active indices)
    clusters = {i: frozenset([i]) for i in range(n)}
    merges = []

    while len(clusters) > 1:
        ids = sorted(clusters.keys())
        best_dist = float("inf")
        best_i, best_j = -1, -1
        for ai in range(len(ids)):
            for aj in range(ai + 1, len(ids)):
                d = _complete_linkage(dist, clusters[ids[ai]], clusters[ids[aj]])
                if d < best_dist:
                    best_dist = d
                    best_i, best_j = ids[ai], ids[aj]

        # Record merge using original code ids
        left = active[min(clusters[best_i])]
        right = active[min(clusters[best_j])]
        merges.append((left, right, best_dist))

        new_id = max(clusters.keys()) + 1
        clusters[new_id] = clusters.pop(best_i) | clusters.pop(best_j)

    return merges


def _complete_linkage(dist, cluster_a, cluster_b):
    return max(dist[i, j] for i in cluster_a for j in cluster_b)
