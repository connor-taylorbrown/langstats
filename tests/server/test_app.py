import zipfile

import pytest

from langstats.api.loader import load_dataset


CORPUS = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)

    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("LRU_CACHE_MAXSIZE", "64")

    from server.app import create_app

    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


class TestEncodeHappyPath:
    def test_returns_200(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=th")
        assert resp.status_code == 200

    def test_response_has_committed_buffer_continuations(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=th")
        data = resp.get_json()
        assert "committed" in data
        assert "buffer" in data
        assert "continuations" in data

    def test_committed_codes_are_ints(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=the+cat")
        data = resp.get_json()
        for c in data["committed"]:
            assert isinstance(c["code"], int)

    def test_buffer_reflects_input(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=th")
        data = resp.get_json()
        assert data["buffer"] is not None
        assert "th".endswith(data["buffer"]["text"])

    def test_continuations_extend_buffer(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=th")
        data = resp.get_json()
        if data["buffer"] is not None:
            buf = data["buffer"]["text"]
            for cont in data["continuations"]:
                assert cont["suffix"].startswith(buf)


class TestEncodeEdgeCases:
    def test_empty_input(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["committed"] == []
        assert data["buffer"] is None
        assert len(data["continuations"]) > 0

    def test_missing_dataset_param(self, client):
        resp = client.get("/encode?lang=xx&input=th")
        assert resp.status_code == 400

    def test_missing_lang_param(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&input=th")
        assert resp.status_code == 400

    def test_missing_input_param(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx")
        assert resp.status_code == 400

    def test_unknown_dataset(self, client):
        resp = client.get("/encode?dataset=nonexistent&lang=xx&input=th")
        assert resp.status_code == 404

    def test_unknown_lang(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=zz&input=th")
        assert resp.status_code == 404


class TestEncodeContentType:
    def test_content_type_json(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=th")
        assert resp.content_type.startswith("application/json")


class TestSearchMissingParams:
    """Test 6: Omit dataset, lang, or codes returns 400."""

    def test_missing_dataset(self, client):
        resp = client.get("/search?lang=xx&codes=1")
        assert resp.status_code == 400

    def test_missing_lang(self, client):
        resp = client.get("/search?dataset=en-xx.txt&codes=1")
        assert resp.status_code == 400

    def test_missing_codes(self, client):
        resp = client.get("/search?dataset=en-xx.txt&lang=xx")
        assert resp.status_code == 400


class TestSearchUnknownDataset:
    """Test 7: Non-existent dataset returns 404."""

    def test_unknown_dataset(self, client):
        resp = client.get("/search?dataset=nonexistent&lang=xx&codes=1")
        assert resp.status_code == 404

    def test_unknown_lang(self, client):
        resp = client.get("/search?dataset=en-xx.txt&lang=zz&codes=1")
        assert resp.status_code == 404


class TestSearchHappyPath:
    """Integration: /search returns expected structure."""

    def test_returns_200_with_total_and_segments(self, client):
        resp = client.get("/search?dataset=en-xx.txt&lang=xx&codes=1")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "total" in data
        assert "segments" in data
        assert isinstance(data["total"], int)
        assert isinstance(data["segments"], list)

    def test_segments_have_line_and_content(self, client):
        # Use a code that likely exists (code 1 is the first assigned code)
        resp = client.get("/search?dataset=en-xx.txt&lang=xx&codes=1")
        data = resp.get_json()
        for seg in data["segments"]:
            assert "segment_id" in seg
            assert "line" in seg
            assert "content" in seg
            assert isinstance(seg["line"], int)

    def test_content_type_json(self, client):
        resp = client.get("/search?dataset=en-xx.txt&lang=xx&codes=1")
        assert resp.content_type.startswith("application/json")


# ---------------------------------------------------------------------------
# /pair integration tests
# ---------------------------------------------------------------------------

CORPUS_XX = [
    "le chat assis sur le tapis.",
    "le chien assis sur la buche.",
    "le chat et le chien.",
]


@pytest.fixture()
def pair_client(tmp_path, monkeypatch):
    """Client with both en and xx loaded for the same archive."""
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS_XX)
    load_dataset(archive, "en", db_path, prune_threshold=0.0)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)

    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("LRU_CACHE_MAXSIZE", "64")

    from server.app import create_app

    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


class TestPairHappyPath:
    def test_returns_200(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        assert resp.status_code == 200

    def test_both_languages_present(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        assert "en" in data
        assert "xx" in data

    def test_segments_have_expected_keys(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                assert "content" in seg
                assert "open_punc" in seg
                assert "close_punc" in seg
                assert "codes" in seg
                assert isinstance(seg["codes"], list)

    def test_content_type_json(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        assert resp.content_type.startswith("application/json")


class TestPairEdgeCases:
    def test_missing_dataset(self, pair_client):
        resp = pair_client.get("/pair?line=0")
        assert resp.status_code == 400

    def test_missing_line(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt")
        assert resp.status_code == 400

    def test_unknown_archive(self, pair_client):
        resp = pair_client.get("/pair?dataset=nonexistent&line=0")
        assert resp.status_code == 404

    def test_nonexistent_line(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=99999")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["en"]["segments"] == []
        assert data["xx"]["segments"] == []


class TestEncodeSearchIntegration:
    """Round-trip: /encode text -> extract codes -> /search -> find segment."""

    def test_encode_search_round_trip_via_http(self, client):
        import sqlite3

        # Find a segment in the DB to use as input
        db_path = client.application.config.get("TESTING") and None
        # Access the DB through the env var used by the fixture
        import os
        db_path = os.environ["DB_PATH"]
        con = sqlite3.connect(db_path)
        seg = con.execute(
            "SELECT content FROM segments WHERE dataset_id=1 LIMIT 1"
        ).fetchone()
        con.close()
        assert seg is not None
        content = seg[0]

        # Encode via HTTP
        resp = client.get(f"/encode?dataset=en-xx.txt&lang=xx&input={content}")
        assert resp.status_code == 200
        data = resp.get_json()

        codes = [c["code"] for c in data["committed"]]
        if data["buffer"] is not None:
            codes.append(data["buffer"]["code"])
        # Filter unknown
        codes = [c for c in codes if c != 0]
        assert len(codes) > 0

        # Search via HTTP
        codes_param = ",".join(str(c) for c in codes)
        resp = client.get(
            f"/search?dataset=en-xx.txt&lang=xx&codes={codes_param}"
        )
        assert resp.status_code == 200
        result = resp.get_json()
        found = [s["content"] for s in result["segments"]]
        assert content in found
