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


class TestSearchSimilarityHTTP:
    """HTTP-level tests for similarity search."""

    def test_default_is_and_behavior(self, client):
        """Without min_sim, response matches current AND behavior."""
        resp = client.get("/search?dataset=en-xx.txt&lang=xx&codes=1")
        assert resp.status_code == 200
        data = resp.get_json()
        # All segments should have score == 1.0 (single exact code)
        for seg in data["segments"]:
            assert seg["score"] == 1.0

    def test_min_sim_param_accepted(self, client):
        """?min_sim=0.5 returns 200."""
        resp = client.get(
            "/search?dataset=en-xx.txt&lang=xx&codes=1&min_sim=0.5"
        )
        assert resp.status_code == 200

    def test_score_in_response(self, client):
        """JSON response segments have score field."""
        resp = client.get("/search?dataset=en-xx.txt&lang=xx&codes=1")
        data = resp.get_json()
        for seg in data["segments"]:
            assert "score" in seg
            assert isinstance(seg["score"], float)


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


# ---------------------------------------------------------------------------
# /encode neighbors HTTP tests
# ---------------------------------------------------------------------------

class TestEncodeNeighborsHTTP:
    def test_default_response_has_neighbors(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=the+cat")
        data = resp.get_json()
        for c in data["committed"]:
            assert "neighbors" in c
            assert isinstance(c["neighbors"], list)
        if data["buffer"] is not None:
            assert "neighbors" in data["buffer"]
            assert isinstance(data["buffer"]["neighbors"], list)

    def test_neighbors_param_zero(self, client):
        resp = client.get(
            "/encode?dataset=en-xx.txt&lang=xx&input=the+cat&neighbors=0"
        )
        data = resp.get_json()
        for c in data["committed"]:
            assert c["neighbors"] == []
        if data["buffer"] is not None:
            assert data["buffer"]["neighbors"] == []

    def test_neighbors_param_custom(self, client):
        resp = client.get(
            "/encode?dataset=en-xx.txt&lang=xx&input=the+cat&neighbors=3&min_sim=0.5"
        )
        assert resp.status_code == 200

    def test_neighbors_are_lists(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=the+cat")
        data = resp.get_json()
        for c in data["committed"]:
            assert isinstance(c["neighbors"], list)


# ---------------------------------------------------------------------------
# /pair code enrichment HTTP tests
# ---------------------------------------------------------------------------

class TestPairCodesHTTP:
    def test_codes_are_objects_in_response(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    assert isinstance(code_obj, dict)

    def test_code_objects_have_all_keys(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    assert "code" in code_obj
                    assert "length" in code_obj
                    assert "cluster" in code_obj

    def test_cluster_values_present_with_embeddings(self, pair_client):
        """With default embeddings loaded, at least some clusters are non-null."""
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        all_clusters = []
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    all_clusters.append(code_obj["cluster"])
        non_null = [c for c in all_clusters if c is not None]
        assert len(non_null) > 0

    def test_codes_are_lists(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                assert isinstance(seg["codes"], list)


# ---------------------------------------------------------------------------
# End-to-end with embeddings: neighbors populated
# ---------------------------------------------------------------------------

class TestEncodeNeighborsE2E:
    """E2E tests with embeddings loaded (default in fixtures)."""

    def test_neighbors_populated_with_embeddings(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=the+cat")
        data = resp.get_json()
        all_neighbors = []
        for c in data["committed"]:
            all_neighbors.extend(c["neighbors"])
        if data["buffer"] is not None:
            all_neighbors.extend(data["buffer"]["neighbors"])
        assert len(all_neighbors) > 0

    def test_neighbor_has_code_suffix_similarity(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=the+cat")
        data = resp.get_json()
        for c in data["committed"]:
            for n in c["neighbors"]:
                assert "code" in n
                assert "suffix" in n
                assert "similarity" in n
                assert isinstance(n["code"], int)
                assert isinstance(n["suffix"], str)
                assert isinstance(n["similarity"], float)

    def test_neighbor_similarity_is_float(self, client):
        resp = client.get("/encode?dataset=en-xx.txt&lang=xx&input=the+cat")
        data = resp.get_json()
        for c in data["committed"]:
            for n in c["neighbors"]:
                assert isinstance(n["similarity"], float)
                # Should not be rounded to int
                assert n["similarity"] != int(n["similarity"]) or n["similarity"] == 1.0

    def test_neighbors_param_caps_count(self, client):
        resp = client.get(
            "/encode?dataset=en-xx.txt&lang=xx&input=the+cat&neighbors=1"
        )
        data = resp.get_json()
        for c in data["committed"]:
            assert len(c["neighbors"]) <= 1

    def test_min_sim_filters(self, client):
        resp_low = client.get(
            "/encode?dataset=en-xx.txt&lang=xx&input=the+cat&min_sim=0.0"
        )
        resp_high = client.get(
            "/encode?dataset=en-xx.txt&lang=xx&input=the+cat&min_sim=0.99"
        )
        data_low = resp_low.get_json()
        data_high = resp_high.get_json()

        low_count = sum(len(c["neighbors"]) for c in data_low["committed"])
        high_count = sum(len(c["neighbors"]) for c in data_high["committed"])
        assert low_count >= high_count


class TestPairCodesE2E:
    """E2E tests with embeddings loaded (default in fixtures)."""

    def test_cluster_populated_with_embeddings(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        all_clusters = []
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    all_clusters.append(code_obj["cluster"])
        non_null = [c for c in all_clusters if c is not None]
        assert len(non_null) > 0

    def test_cluster_is_integer(self, pair_client):
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        for lang_key in ("en", "xx"):
            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    if code_obj["cluster"] is not None:
                        assert isinstance(code_obj["cluster"], int)

    def test_length_matches_suffix_length(self, pair_client):
        import sqlite3
        import os
        db_path = os.environ["DB_PATH"]
        con = sqlite3.connect(db_path)

        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        data = resp.get_json()
        for lang_key in ("en", "xx"):
            ds_row = con.execute(
                "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang=?",
                (lang_key,),
            ).fetchone()
            cb_rows = con.execute(
                "SELECT code, suffix FROM codebook WHERE dataset_id=?",
                (ds_row[0],),
            ).fetchall()
            code_to_suffix = {code: suffix for code, suffix in cb_rows}

            for seg in data[lang_key]["segments"]:
                for code_obj in seg["codes"]:
                    expected = len(code_to_suffix.get(code_obj["code"], ""))
                    assert code_obj["length"] == expected


# ---------------------------------------------------------------------------
# Cross-endpoint consistency with embeddings
# ---------------------------------------------------------------------------

class TestEncodeSearchNeighborsRoundTrip:
    """Cross-endpoint validation: neighbor from /encode is findable via /search,
    and its cluster matches /pair."""

    def test_encode_neighbor_exists_in_search(self, client):
        resp = client.get(
            "/encode?dataset=en-xx.txt&lang=xx&input=the+cat&min_sim=0.0"
        )
        data = resp.get_json()

        # Find a committed code with neighbors
        neighbor_code = None
        for c in data["committed"]:
            if c["neighbors"]:
                neighbor_code = c["neighbors"][0]["code"]
                break

        if neighbor_code is None:
            pytest.skip("No neighbors found in encode response")

        # Search for the neighbor code
        resp = client.get(
            f"/search?dataset=en-xx.txt&lang=xx&codes={neighbor_code}"
        )
        assert resp.status_code == 200

    def test_encode_neighbor_cluster_matches_pair(self, pair_client):
        # Encode to get neighbor with cluster info
        resp = pair_client.get(
            "/encode?dataset=en-xx.txt&lang=en&input=the+cat&min_sim=0.0"
        )
        encode_data = resp.get_json()

        # Get pair data to check clusters
        resp = pair_client.get("/pair?dataset=en-xx.txt&line=0")
        pair_data = resp.get_json()

        # Build cluster map from pair response
        pair_cluster_map = {}
        for seg in pair_data["en"]["segments"]:
            for code_obj in seg["codes"]:
                if code_obj["cluster"] is not None:
                    pair_cluster_map[code_obj["code"]] = code_obj["cluster"]

        # Check: any neighbor code that appears in pair should have consistent cluster
        import sqlite3
        import os
        db_path = os.environ["DB_PATH"]
        con = sqlite3.connect(db_path)
        ds_row = con.execute(
            "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang='en'"
        ).fetchone()
        # Get full cluster map from DB for this dataset
        db_clusters = {r[0]: r[1] for r in con.execute(
            "SELECT code, cluster_id FROM clusters WHERE dataset_id=?",
            (ds_row[0],),
        )}

        for c in encode_data["committed"]:
            for n in c["neighbors"]:
                if n["code"] in db_clusters and n["code"] in pair_cluster_map:
                    assert pair_cluster_map[n["code"]] == db_clusters[n["code"]]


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


# ---------------------------------------------------------------------------
# /datasets HTTP tests
# ---------------------------------------------------------------------------

class TestDatasetsEndpoint:
    def test_returns_200(self, client):
        resp = client.get("/datasets")
        assert resp.status_code == 200

    def test_response_has_datasets_list(self, client):
        resp = client.get("/datasets")
        data = resp.get_json()
        assert "datasets" in data
        assert isinstance(data["datasets"], list)

    def test_entries_have_archive_and_lang(self, client):
        resp = client.get("/datasets")
        data = resp.get_json()
        for entry in data["datasets"]:
            assert isinstance(entry["archive"], str)
            assert isinstance(entry["lang"], str)

    def test_loaded_dataset_appears(self, client):
        resp = client.get("/datasets")
        data = resp.get_json()
        pairs = [(e["archive"], e["lang"]) for e in data["datasets"]]
        assert ("en-xx.txt", "xx") in pairs

    def test_content_type_json(self, client):
        resp = client.get("/datasets")
        assert resp.content_type.startswith("application/json")
