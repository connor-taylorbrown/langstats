import numpy as np
from dataclasses import dataclass
from gensim.models import Word2Vec


@dataclass
class CodeEmbedding:
    """Trained code embeddings.

    vectors : ndarray of shape (vocab_size, dim)
        Row i is the embedding for code i.
        Codes absent from training get a zero vector.
    dim : int
        Embedding dimensionality.
    vocab_size : int
        Total number of codes (including code 0).
    """
    vectors: np.ndarray
    dim: int
    vocab_size: int

    def __getitem__(self, code: int) -> np.ndarray:
        if code >= self.vocab_size:
            raise IndexError(
                f"Code {code} out of range for vocab_size {self.vocab_size}"
            )
        return self.vectors[code]

    def nearest(self, code: int, k: int = 5) -> list[tuple[int, float]]:
        """Return the k nearest codes by cosine similarity.

        Codes with zero-norm embeddings are excluded from results
        (unless the query code itself is zero-norm, in which case
        an empty list is returned).
        """
        query = self.vectors[code]
        qnorm = np.linalg.norm(query)
        if qnorm == 0:
            return []

        norms = np.linalg.norm(self.vectors, axis=1)
        nonzero = norms > 0
        sims = np.full(self.vocab_size, -np.inf)
        sims[nonzero] = (
            self.vectors[nonzero] @ query / (norms[nonzero] * qnorm)
        )

        top_k = min(k, int(nonzero.sum()))
        indices = np.argpartition(sims, -top_k)[-top_k:]
        indices = indices[np.argsort(-sims[indices])]
        return [(int(i), float(sims[i])) for i in indices]

    def cluster(self, k: int) -> dict[int, int]:
        """K-means clustering in embedding space.

        Returns dict mapping code -> cluster_id (0-indexed)
        for every code that has a nonzero embedding.
        """
        from sklearn.cluster import KMeans

        norms = np.linalg.norm(self.vectors, axis=1)
        active = np.where(norms > 0)[0]

        if len(active) == 0:
            return {}

        effective_k = min(k, len(active))
        km = KMeans(n_clusters=effective_k, n_init=10, random_state=42)
        labels = km.fit_predict(self.vectors[active])

        return {int(code): int(label) for code, label in zip(active, labels)}


def train_embeddings(
    sentences,
    vocab_size: int,
    dim: int = 128,
    window: int = 5,
    min_count: int = 1,
    epochs: int = 5,
    seed: int = 42,
) -> CodeEmbedding:
    """Train skip-gram embeddings on code sequences.

    Parameters
    ----------
    sentences : iterable of list[int]
        Code sequences (e.g. from encode_corpus).
    vocab_size : int
        Total code count (1 << codebook.width). Determines
        the size of the embedding matrix.
    dim : int
        Embedding dimensionality.
    window : int
        Context window size (symmetric).
    min_count : int
        Minimum token frequency to include in training.
    epochs : int
        Training passes over the corpus.
    seed : int
        For reproducibility.

    Returns
    -------
    CodeEmbedding
    """
    # Gensim expects strings, so convert code ints to string tokens
    str_sentences = [[str(c) for c in s] for s in sentences]

    vectors = np.zeros((vocab_size, dim), dtype=np.float32)

    if not str_sentences:
        return CodeEmbedding(vectors=vectors, dim=dim, vocab_size=vocab_size)

    model = Word2Vec(
        sentences=str_sentences,
        vector_size=dim,
        window=window,
        min_count=min_count,
        sg=1,  # skip-gram
        epochs=epochs,
        seed=seed,
        workers=1,  # deterministic
    )

    for word in model.wv.index_to_key:
        code = int(word)
        if code < vocab_size:
            vectors[code] = model.wv[word]

    return CodeEmbedding(vectors=vectors, dim=dim, vocab_size=vocab_size)
