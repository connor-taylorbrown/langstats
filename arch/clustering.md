This is a well-defined problem in information geometry and hierarchical clustering. Let me identify the algorithm and contrast it with alternatives.

## What You're Describing

You're building a **hierarchical clustering tree (dendrogram)** over a token vocabulary, where:

- The **transition matrix** is an n×n row-stochastic matrix M, where M[i][j] = P(next token = j | current token = i)
- Each token's **next-token distribution** is a row of M (a probability simplex vector)
- The **dissimilarity measure** is KL divergence: D_KL(p‖q) between token distributions
- The **tree invariant** is: for any node, its distance to its parent < its distance to any sibling — i.e. you're enforcing the **ultrametric property** locally

This is specifically **agglomerative hierarchical clustering with KL divergence as the linkage metric**, producing a **token taxonomy** grounded in predictive context similarity.

---

## The Core Algorithm

**Agglomerative Hierarchical Clustering (AHC)** — bottom-up:

1. Initialise each token as its own cluster
2. Compute the full pairwise D_KL matrix (note: KL is asymmetric, so you must symmetrise — typically via the **Jensen-Shannon divergence**, JS(p‖q) = ½D_KL(p‖m) + ½D_KL(q‖m) where m = ½(p+q), which is also a proper metric)
3. Merge the two closest clusters
4. Recompute distances under a chosen **linkage criterion**
5. Repeat until one root cluster remains

The linkage criterion is the critical choice:

| Linkage | Distance between clusters A, B | Effect |
|---|---|---|
| **Single** | min over pairs | Chaining, loose trees |
| **Complete** | max over pairs | Compact, tight clusters |
| **Average (UPGMA)** | mean over pairs | Balanced, most common for token/sequence data |
| **Ward's** | minimise intra-cluster variance | Spherical clusters, but incompatible with KL unless approximated |

Your invariant — parent-child divergence < parent-sibling divergence — is precisely what **complete linkage** enforces most strictly, since it guarantees the furthest members of a merged cluster are still closer than members of other clusters.

---

## Why KL / JS Divergence Here Is Principled

Using the transition row as a sufficient statistic is equivalent to asking: *do these tokens occupy the same predictive role?* This connects to:

- **Distributional hypothesis** — tokens with similar next-token distributions are semantically/functionally similar
- **Brown clustering** — which does exactly this, greedily, to produce a binary tree of tokens by maximising the **average mutual information** preserved in the clustering. Brown clustering is arguably the canonical named algorithm closest to what you describe
- **Information-theoretic clustering** — your setup is a discrete instance of clustering in the statistical manifold (the probability simplex), where KL divergence is the natural Bregman divergence

---

## Brown Clustering — The Named Algorithm

**Brown et al. (1992)** produces a hierarchical binary clustering of vocabulary tokens from a corpus. It greedily merges token clusters to maximise:

> the mutual information between adjacent cluster sequences — equivalently, minimising the loss in bigram mutual information at each merge step

This is **not** identical to your formulation but is the closest canonical algorithm: it uses bigram co-occurrence (equivalent to your transition matrix), builds a binary dendrogram, and the merge criterion is an information-theoretic distance over token distributions. The resulting tree assigns each token a **bit-string path** (prefix = coarse class, full string = fine class).

---

## Alternatives and Contrasts

### Divisive Hierarchical Clustering (top-down)
Split the full vocabulary recursively, e.g. by spectral methods on the transition matrix. Computationally cheaper for very large vocabularies but produces worse local splits than AHC because early splits cannot be revised.

### K-Means / Mixture Models on the Simplex
Flat clustering (no tree). Can use KL-based assignments (equivalent to fitting a Dirichlet mixture). Loses the hierarchical structure entirely but scales better. Cannot enforce your parent-child invariant.

### Spectral Clustering on the Transition Matrix
Treat M as a graph adjacency, embed tokens via eigenvectors of the Laplacian or M itself, then cluster in Euclidean space. Loses the distributional geometry — KL structure is not preserved under eigenvector embedding. Better for community detection than taxonomy.

### t-SNE / UMAP Embedding + Tree
Project token distributions to 2D, then build a spanning tree. The tree invariant is not guaranteed and distances are not faithfully preserved. Useful for visualisation only.

### Huffman Coding Tree
Also builds a binary tree over tokens from a probability distribution, but the criterion is **marginal frequency** (for compression efficiency), not pairwise divergence between conditional distributions. Structurally similar but informationally orthogonal to your goal.

---

## Key Tension to Navigate

KL divergence is **asymmetric**: D_KL(p‖q) ≠ D_KL(q‖p). This creates a problem for any algorithm that requires a symmetric distance matrix. Your options are:

- **Symmetrise to JS divergence** (recommended — it's a true metric, its square root satisfies the triangle inequality, which is required for the ultrametric tree property to be consistent)
- Use **D_KL(p‖q) + D_KL(q‖p)** (Jeffrey's divergence — symmetric but doesn't satisfy the triangle inequality)
- Work with the asymmetry explicitly using directed clustering, at the cost of losing standard dendrogram guarantees

The cleanest formulation of your algorithm is therefore: **agglomerative hierarchical clustering with Jensen-Shannon divergence on rows of the bigram transition matrix**, which is a smoothed, symmetrised, and metrically valid version of Brown clustering.