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
