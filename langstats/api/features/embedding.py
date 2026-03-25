import logging

import numpy as np

from langstats.api.feature import Feature
from langstats.analysis.pipeline import encode_corpus
from langstats.trie.embedding import train_embeddings

log = logging.getLogger(__name__)

SCHEMA = """\
CREATE TABLE IF NOT EXISTS embeddings (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    vector      BLOB NOT NULL,
    PRIMARY KEY (dataset_id, code)
);

CREATE TABLE IF NOT EXISTS clusters (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    cluster_id  INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, code)
);

CREATE INDEX IF NOT EXISTS ix_clusters_cluster
    ON clusters(dataset_id, cluster_id);

CREATE TABLE IF NOT EXISTS neighbors (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    neighbor    INTEGER NOT NULL,
    similarity  REAL NOT NULL,
    PRIMARY KEY (dataset_id, code, neighbor)
);
"""


def _get_param(args, name, default):
    if args is None:
        return default
    return getattr(args, name, default)


class EmbeddingFeature(Feature):
    name = "embedding"

    def setup(self, parser):
        parser.add_argument("--embed-dim", type=int, default=128)
        parser.add_argument("--embed-window", type=int, default=5)
        parser.add_argument("--embed-min-count", type=int, default=1)
        parser.add_argument("--embed-epochs", type=int, default=5)
        parser.add_argument("--embed-clusters", type=int, default=32)
        parser.add_argument("--embed-seed", type=int, default=42)
        parser.add_argument("--embed-neighbors", type=int, default=10)
        parser.add_argument("--embed-sim-threshold", type=float, default=0.0)
        parser.add_argument("--no-embed", action="store_true", default=False)

    def schema(self):
        return SCHEMA

    def reload(self, con, dataset_id):
        con.execute("DELETE FROM embeddings WHERE dataset_id=?", (dataset_id,))
        con.execute("DELETE FROM clusters WHERE dataset_id=?", (dataset_id,))
        con.execute("DELETE FROM neighbors WHERE dataset_id=?", (dataset_id,))

    def load(self, con, dataset_id, codebook, corpus, args):
        if _get_param(args, "no_embed", False):
            return

        dim = _get_param(args, "embed_dim", 128)
        window = _get_param(args, "embed_window", 5)
        min_count = _get_param(args, "embed_min_count", 1)
        epochs = _get_param(args, "embed_epochs", 5)
        k_clusters = _get_param(args, "embed_clusters", 32)
        seed = _get_param(args, "embed_seed", 42)
        k_neighbors = _get_param(args, "embed_neighbors", 10)
        sim_threshold = _get_param(args, "embed_sim_threshold", 0.0)

        # 1. Collect code sequences
        sentences = []
        for _, content, _, _, codes in encode_corpus(corpus, codebook):
            if content and codes:
                sentences.append(codes)

        log.info("embedding: collected %d sentences, dataset_id=%d",
                 len(sentences), dataset_id)

        # 2. Train embeddings
        embedding = train_embeddings(
            sentences,
            vocab_size=1 << codebook.width,
            dim=dim,
            window=window,
            min_count=min_count,
            epochs=epochs,
            seed=seed,
        )

        # 3. Persist nonzero vectors
        norms = np.linalg.norm(embedding.vectors, axis=1)
        active = np.where(norms > 0)[0]

        log.info("embedding: %d active codes out of %d vocab, dataset_id=%d",
                 len(active), embedding.vocab_size, dataset_id)

        con.executemany(
            "INSERT INTO embeddings (dataset_id, code, vector) VALUES (?, ?, ?)",
            [(dataset_id, int(code), embedding.vectors[code].tobytes())
             for code in active],
        )

        # 4. Cluster and persist labels
        labels = embedding.cluster(k=k_clusters)
        con.executemany(
            "INSERT INTO clusters (dataset_id, code, cluster_id) VALUES (?, ?, ?)",
            [(dataset_id, int(code), int(cluster_id))
             for code, cluster_id in labels.items()],
        )

        log.info("embedding: %d cluster assignments, dataset_id=%d",
                 len(labels), dataset_id)

        # 5. Compute and persist nearest neighbors
        if k_neighbors > 0:
            for code in active:
                pairs = embedding.nearest(int(code), k=k_neighbors)
                con.executemany(
                    "INSERT INTO neighbors"
                    " (dataset_id, code, neighbor, similarity)"
                    " VALUES (?, ?, ?, ?)",
                    [(dataset_id, int(code), neighbor, sim)
                     for neighbor, sim in pairs
                     if sim >= sim_threshold],
                )

        log.info("embedding: neighbors persisted, dataset_id=%d", dataset_id)
