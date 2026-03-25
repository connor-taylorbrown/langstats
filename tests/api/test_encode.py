import sqlite3
import zipfile

from langstats.api.loader import load_dataset
from langstats.api.encode import handle_encode
from langstats.api.dataset import Dataset
from langstats.api.store import SqliteStore
from langstats.trie.encoding import UNKNOWN_CODE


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


def _setup(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    store = SqliteStore(con)
    ds = Dataset(
        dataset_id=1,
        codebook_fn=store.codebook,
        continuations_fn=store.continuations,
        clusters_fn=store.clusters,
        neighbors_fn=store.neighbors,
        segments_fn=store.segments,
    )
    return ds


class TestEncodeEndToEnd:
    def test_committed_plus_buffer_covers_input(self, tmp_path):
        ds = _setup(tmp_path)
        text = "the cat"
        result = handle_encode(text, ds)
        total = sum(c.length for c in result.committed)
        if result.buffer is not None:
            total += len(result.buffer.text)
        assert total == len(text)

    def test_committed_codes_valid(self, tmp_path):
        ds = _setup(tmp_path)
        cb = ds.codebook()
        result = handle_encode("the cat", ds)
        valid = set(cb.suffix_to_code.values()) | {UNKNOWN_CODE}
        for c in result.committed:
            assert c.code in valid

    def test_buffer_code_matches_suffix(self, tmp_path):
        ds = _setup(tmp_path)
        cb = ds.codebook()
        result = handle_encode("th", ds)
        if result.buffer is not None and result.buffer.text in cb.suffix_to_code:
            assert result.buffer.code == cb.suffix_to_code[result.buffer.text]

    def test_continuations_extend_buffer(self, tmp_path):
        ds = _setup(tmp_path)
        result = handle_encode("th", ds)
        if result.buffer is not None:
            for cont in result.continuations:
                assert cont.suffix.startswith(result.buffer.text)
                assert cont.suffix != result.buffer.text

    def test_continuations_are_codebook_entries(self, tmp_path):
        ds = _setup(tmp_path)
        cb = ds.codebook()
        result = handle_encode("th", ds)
        for cont in result.continuations:
            assert cont.suffix in cb.suffix_to_code
            assert cont.code == cb.suffix_to_code[cont.suffix]


class TestEncodeIncremental:
    def test_adding_char_extends_or_commits(self, tmp_path):
        ds = _setup(tmp_path)
        prev = handle_encode("t", ds)
        for text in ["th", "the"]:
            curr = handle_encode(text, ds)
            assert len(curr.committed) >= len(prev.committed)
            prev = curr

    def test_continuations_narrow_with_input(self, tmp_path):
        ds = _setup(tmp_path)
        r1 = handle_encode("t", ds)
        r2 = handle_encode("th", ds)
        s1 = {c.suffix for c in r1.continuations}
        s2 = {c.suffix for c in r2.continuations}
        assert s2 <= s1


class TestEncodeEdgeCases:
    def test_empty_input(self, tmp_path):
        ds = _setup(tmp_path)
        cb = ds.codebook()
        result = handle_encode("", ds)
        assert result.committed == []
        assert result.buffer is None
        assert len(result.continuations) == len(cb.suffix_to_code)

    def test_all_unknown(self, tmp_path):
        ds = _setup(tmp_path)
        result = handle_encode("$$$", ds)
        assert all(c.code == UNKNOWN_CODE for c in result.committed)
        assert result.buffer is None

    def test_single_char_known(self, tmp_path):
        ds = _setup(tmp_path)
        cb = ds.codebook()
        assert "t" in cb.suffix_to_code
        result = handle_encode("t", ds)
        assert result.committed == []
        assert result.buffer is not None
        assert result.buffer.text == "t"


# -- Regression: dataset_id != 1 --------------------------------------------

CORPUS_A = ["the cat sat.", "the dog sat."]
CORPUS_B = ["hello world.", "happy days."]


def _make_archive_single(tmp_path, lines, name, lang):
    archive = tmp_path / f"{name}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{name}.{lang}", "\n".join(lines) + "\n")
    return str(archive)


def _setup_two_datasets(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive_a = _make_archive_single(tmp_path, CORPUS_A, "ds-a", "en")
    archive_b = _make_archive_single(tmp_path, CORPUS_B, "ds-b", "en")
    load_dataset(archive_a, "en", db_path, prune_threshold=0.0)
    load_dataset(archive_b, "en", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)

    row = con.execute(
        "SELECT id FROM datasets WHERE archive='ds-b.txt' AND lang='en'"
    ).fetchone()
    dataset_id_b = row[0]
    assert dataset_id_b != 1

    store = SqliteStore(con)
    ds = Dataset(
        dataset_id=dataset_id_b,
        codebook_fn=store.codebook,
        continuations_fn=store.continuations,
        clusters_fn=store.clusters,
        neighbors_fn=store.neighbors,
        segments_fn=store.segments,
    )
    return ds


class TestEncodeMultipleDatasets:
    def test_second_dataset_does_not_crash(self, tmp_path):
        ds = _setup_two_datasets(tmp_path)
        result = handle_encode("h", ds)
        assert result.buffer is not None or len(result.committed) > 0

    def test_continuations_match_correct_codebook(self, tmp_path):
        ds = _setup_two_datasets(tmp_path)
        cb = ds.codebook()
        result = handle_encode("h", ds)
        for cont in result.continuations:
            assert cont.suffix in cb.suffix_to_code
            assert cont.code == cb.suffix_to_code[cont.suffix]

    def test_committed_codes_from_correct_codebook(self, tmp_path):
        ds = _setup_two_datasets(tmp_path)
        cb = ds.codebook()
        result = handle_encode("hello", ds)
        valid = set(cb.suffix_to_code.values()) | {UNKNOWN_CODE}
        for c in result.committed:
            assert c.code in valid


# -- Neighbor tests (stub Dataset) ------------------------------------------

def _stub_dataset(*, neighbors_fn=None, codebook_suffixes=None):
    if codebook_suffixes is None:
        codebook_suffixes = {"t": 1, "th": 2, "the": 3, "c": 4, "ca": 5, "cat": 6}
    suffix_to_code = codebook_suffixes
    code_to_suffix = {v: k for k, v in suffix_to_code.items()}
    cb = type("CB", (), {
        "suffix_to_code": suffix_to_code,
        "code_to_suffix": code_to_suffix,
        "max_len": max(len(s) for s in suffix_to_code),
    })()

    if neighbors_fn is None:
        def neighbors_fn(did, codes, k, min_sim):
            return {}

    return Dataset(
        dataset_id=1,
        codebook_fn=lambda did: cb,
        continuations_fn=lambda did, buf, s2c: [],
        clusters_fn=lambda did: {},
        neighbors_fn=neighbors_fn,
        segments_fn=lambda did, line: [],
    )


class TestEncodeNeighbors:
    def test_committed_has_neighbors_key(self, tmp_path):
        ds = _stub_dataset(neighbors_fn=lambda did, codes, k, min_sim: {
            3: [(2, 0.9)],  # "the" -> "th"
        })
        result = handle_encode("the", ds, neighbors_k=5, min_sim=0.0)
        # "the" should be in buffer (prefix match), but test with committed
        # Use "the cat" to get committed codes
        result = handle_encode("the cat", ds, neighbors_k=5, min_sim=0.0)
        assert hasattr(result, "neighbor_map")
        assert isinstance(result.neighbor_map, dict)

    def test_neighbors_match_injected_data(self):
        ds = _stub_dataset(neighbors_fn=lambda did, codes, k, min_sim: {
            3: [(2, 0.9), (1, 0.8)],
        })
        result = handle_encode("the cat", ds, neighbors_k=5, min_sim=0.0)
        assert 3 in result.neighbor_map
        entries = result.neighbor_map[3]
        assert len(entries) == 2
        assert entries[0].code == 2
        assert entries[0].similarity == 0.9

    def test_unknown_code_has_empty_neighbors(self):
        ds = _stub_dataset()
        result = handle_encode("$$$", ds, neighbors_k=5, min_sim=0.0)
        # Unknown codes should not appear in neighbor_map
        assert UNKNOWN_CODE not in result.neighbor_map

    def test_neighbors_zero_disables(self):
        call_count = 0

        def neigh_fn(did, codes, k, min_sim):
            nonlocal call_count
            call_count += 1
            return {3: [(2, 0.9)]}

        ds = _stub_dataset(neighbors_fn=neigh_fn)
        result = handle_encode("the cat", ds, neighbors_k=0, min_sim=0.0)
        assert result.neighbor_map == {}
        assert call_count == 0

    def test_neighbors_have_suffix(self):
        ds = _stub_dataset(neighbors_fn=lambda did, codes, k, min_sim: {
            3: [(2, 0.9)],
        })
        result = handle_encode("the cat", ds, neighbors_k=5, min_sim=0.0)
        if 3 in result.neighbor_map:
            entry = result.neighbor_map[3][0]
            assert entry.suffix == "th"  # code 2 -> "th"

    def test_neighbors_have_similarity(self):
        ds = _stub_dataset(neighbors_fn=lambda did, codes, k, min_sim: {
            3: [(2, 0.9)],
        })
        result = handle_encode("the cat", ds, neighbors_k=5, min_sim=0.0)
        if 3 in result.neighbor_map:
            entry = result.neighbor_map[3][0]
            assert isinstance(entry.similarity, float)


class TestEncodeNeighborsGraceful:
    def test_no_embeddings_returns_empty(self):
        ds = _stub_dataset(neighbors_fn=lambda did, codes, k, min_sim: {})
        result = handle_encode("the cat", ds, neighbors_k=5, min_sim=0.0)
        assert result.neighbor_map == {}

    def test_buffer_unknown_code_empty(self):
        ds = _stub_dataset(
            codebook_suffixes={"a": 1, "b": 2},
        )
        # "$" is unknown, buffer won't have it
        result = handle_encode("$", ds, neighbors_k=5, min_sim=0.0)
        assert result.neighbor_map == {}


class TestEncodeNeighborsIntegration:
    def test_empty_neighbors_without_embedding_feature(self, tmp_path):
        # Use a setup that skips embeddings
        import argparse
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS, CORPUS)
        args = argparse.Namespace(
            no_embed=True, embed_dim=16, embed_window=3,
            embed_min_count=1, embed_epochs=5, embed_clusters=4,
            embed_neighbors=5, embed_seed=42, embed_sim_threshold=0.0,
        )
        load_dataset(archive, "xx", db_path, prune_threshold=0.0, args=args)
        con = sqlite3.connect(db_path)
        store = SqliteStore(con)
        ds = Dataset(
            dataset_id=1,
            codebook_fn=store.codebook,
            continuations_fn=store.continuations,
            clusters_fn=store.clusters,
            neighbors_fn=store.neighbors,
            segments_fn=store.segments,
        )
        result = handle_encode("the cat", ds, neighbors_k=5, min_sim=0.0)
        assert result.neighbor_map == {}
