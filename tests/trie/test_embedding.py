import numpy as np
import pytest
from langstats.trie.embedding import train_embeddings, CodeEmbedding


# ---------------------------------------------------------------------------
# train_embeddings
# ---------------------------------------------------------------------------

class TestTrainOutputShape:
    def test_shape(self):
        sentences = [[0, 1, 2, 1, 0], [2, 1, 0, 1, 2]]
        emb = train_embeddings(sentences, vocab_size=4, dim=32)
        assert emb.vectors.shape == (4, 32)
        assert emb.dim == 32
        assert emb.vocab_size == 4


class TestTrainDeterministic:
    def test_same_seed(self):
        sentences = [[0, 1, 2, 1, 0], [2, 1, 0, 1, 2]]
        a = train_embeddings(sentences, vocab_size=4, dim=32, seed=42)
        b = train_embeddings(sentences, vocab_size=4, dim=32, seed=42)
        np.testing.assert_array_equal(a.vectors, b.vectors)


class TestTrainCooccurringSimilar:
    def test_adjacent_codes_more_similar(self):
        # Codes 1 and 2 always appear adjacent; code 3 appears in isolation
        sentences = [[1, 2, 1, 2, 1, 2]] * 50 + [[3, 3, 3, 3, 3]] * 50
        emb = train_embeddings(sentences, vocab_size=5, dim=32, seed=0, epochs=20)

        def cosine(a, b):
            d = np.dot(a, b)
            n = np.linalg.norm(a) * np.linalg.norm(b)
            return d / n if n > 0 else 0.0

        sim_12 = cosine(emb[1], emb[2])
        sim_13 = cosine(emb[1], emb[3])
        assert sim_12 > sim_13


class TestTrainMinCount:
    def test_rare_code_zero_vector(self):
        # Code 3 appears once, below min_count=5
        sentences = [[0, 1, 2, 1, 0, 1, 2]] * 20 + [[3]]
        emb = train_embeddings(sentences, vocab_size=5, dim=32, min_count=5)
        assert np.allclose(emb[3], 0.0)


class TestTrainEmptySentences:
    def test_empty(self):
        emb = train_embeddings([], vocab_size=8, dim=16)
        assert emb.vectors.shape == (8, 16)
        assert np.allclose(emb.vectors, 0.0)


class TestTrainSingleCodeNoError:
    def test_single_code_sentences(self):
        sentences = [[5], [5], [5]]
        emb = train_embeddings(sentences, vocab_size=8, dim=16)
        assert emb.vectors.shape == (8, 16)


class TestTrainUnseenCodeZeroVector:
    def test_unseen(self):
        sentences = [[0, 1, 0, 1]]
        emb = train_embeddings(sentences, vocab_size=8, dim=16)
        # Codes 2-7 never appear
        for code in range(2, 8):
            assert np.allclose(emb[code], 0.0)


# ---------------------------------------------------------------------------
# CodeEmbedding.__getitem__
# ---------------------------------------------------------------------------

class TestGetItem:
    def test_returns_correct_vector(self):
        vecs = np.random.default_rng(0).random((4, 8))
        emb = CodeEmbedding(vectors=vecs, dim=8, vocab_size=4)
        np.testing.assert_array_equal(emb[2], vecs[2])

    def test_out_of_range_raises(self):
        vecs = np.zeros((4, 8))
        emb = CodeEmbedding(vectors=vecs, dim=8, vocab_size=4)
        with pytest.raises(IndexError):
            emb[4]


# ---------------------------------------------------------------------------
# CodeEmbedding.nearest
# ---------------------------------------------------------------------------

class TestNearestSelfMostSimilar:
    def test_self(self):
        vecs = np.eye(4)
        emb = CodeEmbedding(vectors=vecs, dim=4, vocab_size=4)
        result = emb.nearest(1, k=1)
        assert result[0][0] == 1
        assert result[0][1] == pytest.approx(1.0)


class TestNearestReturnsK:
    def test_k(self):
        vecs = np.random.default_rng(0).random((10, 4))
        emb = CodeEmbedding(vectors=vecs, dim=4, vocab_size=10)
        assert len(emb.nearest(0, k=3)) == 3


class TestNearestExcludesZeroVectors:
    def test_zero_excluded(self):
        vecs = np.zeros((5, 4))
        vecs[0] = [1, 0, 0, 0]
        vecs[2] = [0, 1, 0, 0]
        emb = CodeEmbedding(vectors=vecs, dim=4, vocab_size=5)
        result = emb.nearest(0, k=5)
        codes_returned = {code for code, _ in result}
        assert codes_returned.issubset({0, 2})


class TestNearestSortedDescending:
    def test_sorted(self):
        vecs = np.random.default_rng(0).random((10, 4))
        emb = CodeEmbedding(vectors=vecs, dim=4, vocab_size=10)
        result = emb.nearest(0, k=5)
        sims = [s for _, s in result]
        for i in range(len(sims) - 1):
            assert sims[i] >= sims[i + 1]


# ---------------------------------------------------------------------------
# CodeEmbedding.cluster
# ---------------------------------------------------------------------------

class TestClusterAllActiveCodes:
    def test_all_assigned(self):
        vecs = np.zeros((8, 4))
        vecs[1] = [1, 0, 0, 0]
        vecs[3] = [0, 1, 0, 0]
        vecs[5] = [0, 0, 1, 0]
        emb = CodeEmbedding(vectors=vecs, dim=4, vocab_size=8)
        labels = emb.cluster(k=2)
        assert set(labels.keys()) == {1, 3, 5}


class TestClusterInactiveExcluded:
    def test_excluded(self):
        vecs = np.zeros((8, 4))
        vecs[0] = [1, 0, 0, 0]
        vecs[1] = [0, 1, 0, 0]
        emb = CodeEmbedding(vectors=vecs, dim=4, vocab_size=8)
        labels = emb.cluster(k=2)
        for code in (2, 3, 4, 5, 6, 7):
            assert code not in labels


class TestClusterKClusters:
    def test_k_distinct(self):
        # 6 well-separated codes, k=3
        vecs = np.zeros((6, 3))
        vecs[0] = [10, 0, 0]
        vecs[1] = [10, 0.1, 0]
        vecs[2] = [0, 10, 0]
        vecs[3] = [0, 10, 0.1]
        vecs[4] = [0, 0, 10]
        vecs[5] = [0, 0.1, 10]
        emb = CodeEmbedding(vectors=vecs, dim=3, vocab_size=6)
        labels = emb.cluster(k=3)
        assert len(set(labels.values())) == 3


class TestClusterDeterministic:
    def test_deterministic(self):
        vecs = np.random.default_rng(0).random((20, 8))
        emb = CodeEmbedding(vectors=vecs, dim=8, vocab_size=20)
        a = emb.cluster(k=3)
        b = emb.cluster(k=3)
        assert a == b


class TestClusterSimilarCodesSameCluster:
    def test_similar(self):
        vecs = np.zeros((6, 4))
        vecs[0] = [1.0, 0.0, 0.0, 0.0]
        vecs[1] = [0.99, 0.01, 0.0, 0.0]
        vecs[2] = [0.0, 0.0, 0.0, 1.0]
        vecs[3] = [0.0, 0.0, 0.01, 0.99]
        emb = CodeEmbedding(vectors=vecs, dim=4, vocab_size=6)
        labels = emb.cluster(k=2)
        assert labels[0] == labels[1]
        assert labels[2] == labels[3]
        assert labels[0] != labels[2]
