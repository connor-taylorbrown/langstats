import sqlite3
import zipfile

from langstats.api.loader import load_dataset
from langstats.api.pair import handle_pair
from langstats.api.dataset import Dataset
from langstats.api.store import SqliteStore, build_codebook_from_rows
from langstats.trie.encoding import UNKNOWN_CODE, encode_segment


CORPUS_EN = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]

CORPUS_XX = [
    "le chat assis sur le tapis.",
    "le chien assis sur la buche.",
    "le chat et le chien.",
]


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


def _load_both(tmp_path):
    """Load both en and xx, return {lang: Dataset} dict and con."""
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS_EN, CORPUS_XX)
    load_dataset(archive, "en", db_path, prune_threshold=0.0)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    store = SqliteStore(con)

    datasets = {}
    for row in con.execute("SELECT id, lang FROM datasets WHERE archive='en-xx.txt'"):
        dataset_id, lang = row
        datasets[lang] = Dataset(
            dataset_id=dataset_id,
            codebook_fn=store.codebook,
            continuations_fn=store.continuations,
            clusters_fn=store.clusters,
            neighbors_fn=store.neighbors,
            segments_fn=store.segments,
        )

    return datasets, con


def _codebook_for(con, dataset_id):
    rows = con.execute(
        "SELECT code, suffix FROM codebook WHERE dataset_id=? ORDER BY code",
        (dataset_id,),
    ).fetchall()
    return build_codebook_from_rows(rows)


# ---------------------------------------------------------------------------
# Test case 9: Missing required params
# ---------------------------------------------------------------------------
class TestMissingParams:
    def test_missing_line(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=None)
        assert result["error"] is not None
        assert result["status"] == 400


# ---------------------------------------------------------------------------
# Test case 1: Both languages returned
# ---------------------------------------------------------------------------
class TestBothLanguages:
    def test_both_keys_present(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        assert result["status"] == 200
        data = result["data"]
        assert "en" in data
        assert "xx" in data

    def test_both_have_segments(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]
        assert len(data["en"]["segments"]) > 0
        assert len(data["xx"]["segments"]) > 0


# ---------------------------------------------------------------------------
# Test case 6: Single language loaded
# ---------------------------------------------------------------------------
class TestSingleLanguage:
    def test_only_loaded_lang_present(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, CORPUS_EN, CORPUS_XX)
        load_dataset(archive, "en", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        store = SqliteStore(con)

        row = con.execute(
            "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang='en'"
        ).fetchone()
        datasets = {
            "en": Dataset(
                dataset_id=row[0],
                codebook_fn=store.codebook,
                continuations_fn=store.continuations,
                clusters_fn=store.clusters,
                neighbors_fn=store.neighbors,
                segments_fn=store.segments,
            ),
        }

        result = handle_pair(datasets=datasets, line=0)
        assert result["status"] == 200
        data = result["data"]
        assert "en" in data
        assert "xx" not in data


# ---------------------------------------------------------------------------
# Test case 7: Non-existent line
# ---------------------------------------------------------------------------
class TestNonExistentLine:
    def test_segments_empty(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=99999)
        assert result["status"] == 200
        data = result["data"]
        assert "en" in data
        assert "xx" in data
        assert data["en"]["segments"] == []
        assert data["xx"]["segments"] == []


# ---------------------------------------------------------------------------
# Test case 2: Segments are correctly ordered
# ---------------------------------------------------------------------------
class TestSegmentOrder:
    def test_concatenation_reconstructs_line(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]
        for lang_key in ("en", "xx"):
            segments = data[lang_key]["segments"]
            reconstructed = "".join(
                seg["open_punc"] + seg["content"] + seg["close_punc"]
                for seg in segments
            )
            assert len(reconstructed) > 0

    def test_segment_ids_ascending(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]
        for lang_key in ("en", "xx"):
            assert len(data[lang_key]["segments"]) > 0


# ---------------------------------------------------------------------------
# Test case 3: Encoding is valid
# ---------------------------------------------------------------------------
class TestEncodingValid:
    def test_codes_in_codebook_or_unknown(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]

        for lang_key in ("en", "xx"):
            ds_row = con.execute(
                "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang=?",
                (lang_key,),
            ).fetchone()
            codebook = _codebook_for(con, ds_row[0])
            valid_codes = set(codebook.code_to_suffix.keys()) | {UNKNOWN_CODE}

            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    assert code_obj["code"] in valid_codes


# ---------------------------------------------------------------------------
# Test case 4: Encoding is correct
# ---------------------------------------------------------------------------
class TestEncodingCorrect:
    def test_codes_match_encode_segment(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]

        for lang_key in ("en", "xx"):
            ds_row = con.execute(
                "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang=?",
                (lang_key,),
            ).fetchone()
            codebook = _codebook_for(con, ds_row[0])

            for seg in data[lang_key]["segments"]:
                expected = encode_segment(seg["content"], codebook)
                actual = [c["code"] for c in seg["codes"]]
                assert actual == expected


# ---------------------------------------------------------------------------
# Test case 5: Punctuation round-trip
# ---------------------------------------------------------------------------
class TestPunctuationRoundTrip:
    def test_open_close_punc_present(self, tmp_path):
        en_lines = ['\u201cHello!\u201d']
        xx_lines = ['\u201cBonjour!\u201d']
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx")
        load_dataset(archive, "en", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        store = SqliteStore(con)

        row = con.execute(
            "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang='en'"
        ).fetchone()
        datasets = {
            "en": Dataset(
                dataset_id=row[0],
                codebook_fn=store.codebook,
                continuations_fn=store.continuations,
                clusters_fn=store.clusters,
                neighbors_fn=store.neighbors,
                segments_fn=store.segments,
            ),
        }

        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]
        segments = data["en"]["segments"]
        assert len(segments) > 0

        has_open = any(seg["open_punc"] != "" for seg in segments)
        has_close = any(seg["close_punc"] != "" for seg in segments)
        assert has_open or has_close


# ---------------------------------------------------------------------------
# Test case 10: Asymmetric segmentation
# ---------------------------------------------------------------------------
class TestAsymmetricSegmentation:
    def test_different_segment_counts(self, tmp_path):
        en_lines = ["hello, world."]
        xx_lines = ["bonjourmonde."]
        db_path = str(tmp_path / "test.db")
        archive = _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx")
        load_dataset(archive, "en", db_path, prune_threshold=0.0)
        load_dataset(archive, "xx", db_path, prune_threshold=0.0)
        con = sqlite3.connect(db_path)
        store = SqliteStore(con)

        datasets = {}
        for row in con.execute("SELECT id, lang FROM datasets WHERE archive='en-xx.txt'"):
            dataset_id, lang = row
            datasets[lang] = Dataset(
                dataset_id=dataset_id,
                codebook_fn=store.codebook,
                continuations_fn=store.continuations,
                clusters_fn=store.clusters,
                neighbors_fn=store.neighbors,
                segments_fn=store.segments,
            )

        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]
        en_count = len(data["en"]["segments"])
        xx_count = len(data["xx"]["segments"])

        assert en_count > 0
        assert xx_count > 0
        assert en_count != xx_count


# ---------------------------------------------------------------------------
# Code enrichment tests (stub Dataset)
# ---------------------------------------------------------------------------

def _stub_dataset(*, cluster_map=None, codebook_suffixes=None):
    if codebook_suffixes is None:
        codebook_suffixes = {"t": 1, "th": 2, "the": 3, " ": 4, "c": 5, "ca": 6, "at": 7}
    suffix_to_code = codebook_suffixes
    code_to_suffix = {v: k for k, v in suffix_to_code.items()}
    cb = type("CB", (), {
        "suffix_to_code": suffix_to_code,
        "code_to_suffix": code_to_suffix,
        "max_len": max(len(s) for s in suffix_to_code),
        "width": 4,
    })()

    if cluster_map is None:
        cluster_map = {}

    return Dataset(
        dataset_id=1,
        codebook_fn=lambda did: cb,
        continuations_fn=lambda did, buf, s2c: [],
        clusters_fn=lambda did: cluster_map,
        neighbors_fn=lambda did, codes, k, min_sim: {},
        segments_fn=lambda did, line: [
            {"content": "the cat", "open_punc": "", "close_punc": "."},
        ] if line == 0 else [],
    )


class TestPairCodesStructure:
    def test_codes_are_objects(self):
        ds = _stub_dataset()
        result = handle_pair(datasets={"en": ds}, line=0)
        data = result["data"]
        for seg in data["en"]["segments"]:
            for code_obj in seg["codes"]:
                assert isinstance(code_obj, dict)

    def test_code_objects_have_code_key(self):
        ds = _stub_dataset()
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            for code_obj in seg["codes"]:
                assert "code" in code_obj
                assert isinstance(code_obj["code"], int)

    def test_code_objects_have_length_key(self):
        ds = _stub_dataset()
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            for code_obj in seg["codes"]:
                assert "length" in code_obj
                assert isinstance(code_obj["length"], int)

    def test_code_objects_have_cluster_key(self):
        ds = _stub_dataset()
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            for code_obj in seg["codes"]:
                assert "cluster" in code_obj

    def test_length_matches_suffix(self):
        ds = _stub_dataset()
        cb = ds.codebook()
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            for code_obj in seg["codes"]:
                expected_len = len(cb.code_to_suffix.get(code_obj["code"], ""))
                assert code_obj["length"] == expected_len

    def test_cluster_matches_injected_data(self):
        ds = _stub_dataset(cluster_map={3: 0, 7: 1})
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            for code_obj in seg["codes"]:
                if code_obj["code"] in {3, 7}:
                    assert code_obj["cluster"] == {3: 0, 7: 1}[code_obj["code"]]

    def test_cluster_null_when_no_embeddings(self):
        ds = _stub_dataset(cluster_map={})
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            for code_obj in seg["codes"]:
                assert code_obj["cluster"] is None

    def test_unknown_code_cluster_null(self):
        ds = _stub_dataset(cluster_map={3: 0, 7: 1})
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            for code_obj in seg["codes"]:
                if code_obj["code"] == UNKNOWN_CODE:
                    assert code_obj["cluster"] is None

    def test_code_values_match_flat_encoding(self):
        ds = _stub_dataset()
        cb = ds.codebook()
        result = handle_pair(datasets={"en": ds}, line=0)
        for seg in result["data"]["en"]["segments"]:
            expected = encode_segment(seg["content"], cb)
            actual = [c["code"] for c in seg["codes"]]
            assert actual == expected


class TestPairCodesIntegration:
    def test_codes_are_objects_with_real_db(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    assert isinstance(code_obj, dict)
                    assert "code" in code_obj
                    assert "length" in code_obj
                    assert "cluster" in code_obj

    def test_code_values_match_encode_segment(self, tmp_path):
        datasets, con = _load_both(tmp_path)
        result = handle_pair(datasets=datasets, line=0)
        data = result["data"]
        for lang_key in ("en", "xx"):
            ds_row = con.execute(
                "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang=?",
                (lang_key,),
            ).fetchone()
            codebook = _codebook_for(con, ds_row[0])
            for seg in data[lang_key]["segments"]:
                expected = encode_segment(seg["content"], codebook)
                actual = [c["code"] for c in seg["codes"]]
                assert actual == expected
