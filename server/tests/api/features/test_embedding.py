import argparse
import sqlite3
import zipfile

import numpy as np

from langstats.api.loader import load_dataset
from langstats.api.features.embedding import EmbeddingFeature

# NOTE: These tests use a 3-line corpus and validate structure only (vector
# length, cluster bounds, neighbor ordering).  Embedding *quality* (e.g.,
# co-occurring codes are more similar) is tested in tests/trie/test_embedding.py
# against the underlying train_embeddings function.


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


CORPUS = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]


def _load_with_embeddings(tmp_path, lang="xx", embed_dim=16, embed_clusters=4,
                          embed_neighbors=5, embed_seed=42):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    args = argparse.Namespace(
        no_embed=False,
        embed_dim=embed_dim,
        embed_window=3,
        embed_min_count=1,
        embed_epochs=5,
        embed_clusters=embed_clusters,
        embed_neighbors=embed_neighbors,
        embed_seed=embed_seed,
        embed_sim_threshold=0.0,
    )
    load_dataset(archive, lang, db_path, prune_threshold=0.0, args=args)
    con = sqlite3.connect(db_path)
    return db_path, con


# -- Embedding load ----------------------------------------------------------

class TestEmbeddingLoad:
    def test_embeddings_populated(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        count = con.execute(
            "SELECT COUNT(*) FROM embeddings WHERE dataset_id=1"
        ).fetchone()[0]
        assert count > 0

    def test_vector_length_matches_dim(self, tmp_path):
        dim = 16
        db_path, con = _load_with_embeddings(tmp_path, embed_dim=dim)
        rows = con.execute(
            "SELECT vector FROM embeddings WHERE dataset_id=1"
        ).fetchall()
        assert len(rows) > 0
        for (blob,) in rows:
            assert len(blob) == dim * 4  # float32

    def test_only_active_codes_persisted(self, tmp_path):
        dim = 16
        db_path, con = _load_with_embeddings(tmp_path, embed_dim=dim)
        rows = con.execute(
            "SELECT code, vector FROM embeddings WHERE dataset_id=1"
        ).fetchall()
        for code, blob in rows:
            vec = np.frombuffer(blob, dtype=np.float32)
            assert np.linalg.norm(vec) > 0

    def test_codes_subset_of_codebook(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        embed_codes = {r[0] for r in con.execute(
            "SELECT code FROM embeddings WHERE dataset_id=1"
        )}
        cb_codes = {r[0] for r in con.execute(
            "SELECT code FROM codebook WHERE dataset_id=1"
        )}
        assert embed_codes <= cb_codes

    def test_clusters_populated(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        count = con.execute(
            "SELECT COUNT(*) FROM clusters WHERE dataset_id=1"
        ).fetchone()[0]
        assert count > 0

    def test_cluster_codes_match_embedding_codes(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        embed_codes = {r[0] for r in con.execute(
            "SELECT code FROM embeddings WHERE dataset_id=1"
        )}
        cluster_codes = {r[0] for r in con.execute(
            "SELECT code FROM clusters WHERE dataset_id=1"
        )}
        assert cluster_codes == embed_codes

    def test_cluster_ids_bounded(self, tmp_path):
        k = 4
        db_path, con = _load_with_embeddings(tmp_path, embed_clusters=k)
        cluster_ids = {r[0] for r in con.execute(
            "SELECT DISTINCT cluster_id FROM clusters WHERE dataset_id=1"
        )}
        assert all(0 <= cid < k for cid in cluster_ids)

    def test_neighbors_populated(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        count = con.execute(
            "SELECT COUNT(*) FROM neighbors WHERE dataset_id=1"
        ).fetchone()[0]
        assert count > 0

    def test_neighbor_similarity_descending(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        codes = [r[0] for r in con.execute(
            "SELECT DISTINCT code FROM neighbors WHERE dataset_id=1"
        )]
        for code in codes:
            sims = [r[0] for r in con.execute(
                "SELECT similarity FROM neighbors"
                " WHERE dataset_id=1 AND code=?"
                " ORDER BY rowid",
                (code,),
            )]
            assert sims == sorted(sims, reverse=True)

    def test_neighbor_codes_in_codebook(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        cb_codes = {r[0] for r in con.execute(
            "SELECT code FROM codebook WHERE dataset_id=1"
        )}
        neighbor_codes = {r[0] for r in con.execute(
            "SELECT DISTINCT neighbor FROM neighbors WHERE dataset_id=1"
        )}
        assert neighbor_codes <= cb_codes

    def test_neighbor_similarity_above_threshold(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        rows = con.execute(
            "SELECT similarity FROM neighbors WHERE dataset_id=1"
        ).fetchall()
        assert len(rows) > 0
        for (sim,) in rows:
            assert sim >= 0.0  # threshold is 0.0 in fixture

    def test_neighbor_count_bounded(self, tmp_path):
        k = 5
        db_path, con = _load_with_embeddings(tmp_path, embed_neighbors=k)
        codes = [r[0] for r in con.execute(
            "SELECT DISTINCT code FROM neighbors WHERE dataset_id=1"
        )]
        for code in codes:
            count = con.execute(
                "SELECT COUNT(*) FROM neighbors"
                " WHERE dataset_id=1 AND code=?",
                (code,),
            ).fetchone()[0]
            assert count <= k

    def test_zero_neighbors_skips(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path, embed_neighbors=0)
        count = con.execute(
            "SELECT COUNT(*) FROM neighbors WHERE dataset_id=1"
        ).fetchone()[0]
        assert count == 0


# -- Embedding reload --------------------------------------------------------

class TestEmbeddingReload:
    def _load_one(self, tmp_path):
        db_path, con = _load_with_embeddings(tmp_path)
        con.close()
        return db_path

    def test_reload_clears_embeddings(self, tmp_path):
        db_path = self._load_one(tmp_path)
        con = sqlite3.connect(db_path)
        feature = EmbeddingFeature()
        feature.reload(con, dataset_id=1)
        con.commit()
        count = con.execute(
            "SELECT COUNT(*) FROM embeddings WHERE dataset_id=1"
        ).fetchone()[0]
        assert count == 0

    def test_reload_clears_clusters(self, tmp_path):
        db_path = self._load_one(tmp_path)
        con = sqlite3.connect(db_path)
        feature = EmbeddingFeature()
        feature.reload(con, dataset_id=1)
        con.commit()
        count = con.execute(
            "SELECT COUNT(*) FROM clusters WHERE dataset_id=1"
        ).fetchone()[0]
        assert count == 0

    def test_reload_clears_neighbors(self, tmp_path):
        db_path = self._load_one(tmp_path)
        con = sqlite3.connect(db_path)
        feature = EmbeddingFeature()
        feature.reload(con, dataset_id=1)
        con.commit()
        count = con.execute(
            "SELECT COUNT(*) FROM neighbors WHERE dataset_id=1"
        ).fetchone()[0]
        assert count == 0

    def test_reload_preserves_other_dataset(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        args = argparse.Namespace(
            no_embed=False, embed_dim=16, embed_window=3,
            embed_min_count=1, embed_epochs=5, embed_clusters=4,
            embed_neighbors=5, embed_seed=42, embed_sim_threshold=0.0,
        )
        load_dataset(archive, "en", db_path, prune_threshold=0.0, args=args)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0, args=args)

        con = sqlite3.connect(db_path)
        feature = EmbeddingFeature()
        feature.reload(con, dataset_id=1)
        con.commit()

        count = con.execute(
            "SELECT COUNT(*) FROM embeddings WHERE dataset_id=2"
        ).fetchone()[0]
        assert count > 0


# -- Embedding skip ----------------------------------------------------------

class TestEmbeddingSkip:
    def test_no_embed_flag_skips(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        args = argparse.Namespace(
            no_embed=True, embed_dim=16, embed_window=3,
            embed_min_count=1, embed_epochs=5, embed_clusters=4,
            embed_neighbors=5, embed_seed=42, embed_sim_threshold=0.0,
        )
        load_dataset(archive, "xx", db_path, prune_threshold=0.0, args=args)
        con = sqlite3.connect(db_path)
        for table in ("embeddings", "clusters", "neighbors"):
            count = con.execute(
                f"SELECT COUNT(*) FROM {table} WHERE dataset_id=1"
            ).fetchone()[0]
            assert count == 0, f"{table} should be empty with --no-embed"


# -- Embedding setup ---------------------------------------------------------

class TestEmbeddingSetup:
    def test_registers_arguments(self):
        parser = argparse.ArgumentParser()
        feature = EmbeddingFeature()
        feature.setup(parser)
        args = parser.parse_args([
            "--embed-dim", "64",
            "--embed-window", "3",
            "--embed-min-count", "2",
            "--embed-epochs", "10",
            "--embed-clusters", "16",
            "--embed-seed", "123",
            "--embed-neighbors", "8",
            "--embed-sim-threshold", "0.5",
            "--no-embed",
        ])
        assert args.embed_dim == 64
        assert args.embed_window == 3
        assert args.embed_min_count == 2
        assert args.embed_epochs == 10
        assert args.embed_clusters == 16
        assert args.embed_seed == 123
        assert args.embed_neighbors == 8
        assert args.embed_sim_threshold == 0.5
        assert args.no_embed is True

    def test_defaults(self):
        parser = argparse.ArgumentParser()
        feature = EmbeddingFeature()
        feature.setup(parser)
        args = parser.parse_args([])
        assert args.embed_dim == 128
        assert args.embed_window == 5
        assert args.embed_min_count == 1
        assert args.embed_epochs == 5
        assert args.embed_clusters == 32
        assert args.embed_seed == 42
        assert args.embed_neighbors == 10
        assert args.embed_sim_threshold == 0.0
        assert args.no_embed is False


# -- Determinism -------------------------------------------------------------

class TestEmbeddingDeterministic:
    def test_deterministic(self, tmp_path):
        def _load_and_read(subdir):
            p = tmp_path / subdir
            p.mkdir()
            db_path, con = _load_with_embeddings(p, embed_dim=16, embed_seed=42)
            vecs = con.execute(
                "SELECT code, vector FROM embeddings"
                " WHERE dataset_id=1 ORDER BY code"
            ).fetchall()
            labels = con.execute(
                "SELECT code, cluster_id FROM clusters"
                " WHERE dataset_id=1 ORDER BY code"
            ).fetchall()
            neighs = con.execute(
                "SELECT code, neighbor, similarity FROM neighbors"
                " WHERE dataset_id=1 ORDER BY code, neighbor"
            ).fetchall()
            con.close()
            return vecs, labels, neighs

        v1, l1, n1 = _load_and_read("run1")
        v2, l2, n2 = _load_and_read("run2")
        assert v1 == v2
        assert l1 == l2
        assert n1 == n2
