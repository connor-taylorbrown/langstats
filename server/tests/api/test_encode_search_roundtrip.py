import sqlite3
import zipfile

from langstats.api.encode import handle_encode
from langstats.api.dataset import Dataset
from langstats.api.store import SqliteStore
from langstats.api.loader import load_dataset
from langstats.api.search import handle_search
from langstats.trie.encoding import UNKNOWN_CODE


CORPUS = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]


def _make_archive(tmp_path, lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(lines) + "\n")
    return str(archive)


def _setup(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    dataset_id = con.execute(
        "SELECT id FROM datasets WHERE lang='xx'"
    ).fetchone()[0]
    store = SqliteStore(con)
    ds = Dataset(
        dataset_id=dataset_id,
        codebook_fn=store.codebook,
        continuations_fn=store.continuations,
        clusters_fn=store.clusters,
        neighbors_fn=store.neighbors,
        segments_fn=store.segments,
    )
    return con, dataset_id, ds


class TestEncodeSearchRoundTrip:
    def test_encode_then_search_finds_segment(self, tmp_path):
        con, dataset_id, ds = _setup(tmp_path)

        seg = con.execute(
            "SELECT content FROM segments WHERE dataset_id=? LIMIT 1",
            (dataset_id,),
        ).fetchone()
        assert seg is not None
        content = seg[0]

        result = handle_encode(content, ds)
        codes = [c.code for c in result.committed]
        if result.buffer is not None:
            codes.append(result.buffer.code)
        codes = [c for c in codes if c != UNKNOWN_CODE]
        assert len(codes) > 0

        search = handle_search(con, dataset_id, codes=codes)
        found_contents = [s["content"] for s in search["segments"]]
        assert content in found_contents

    def test_encode_unique_segment_returns_only_that_line(self, tmp_path):
        con, dataset_id, ds = _setup(tmp_path)

        seg = con.execute(
            "SELECT content, line FROM segments"
            " WHERE dataset_id=? AND content LIKE '%mat%'",
            (dataset_id,),
        ).fetchone()
        assert seg is not None
        content, expected_line = seg

        result = handle_encode(content, ds)
        codes = [c.code for c in result.committed]
        if result.buffer is not None:
            codes.append(result.buffer.code)
        codes = [c for c in codes if c != UNKNOWN_CODE]

        search = handle_search(con, dataset_id, codes=codes)
        lines = {s["line"] for s in search["segments"]}
        assert lines == {expected_line}

    def test_encode_shared_text_returns_all_matching_lines(self, tmp_path):
        con, dataset_id, ds = _setup(tmp_path)

        rows = con.execute(
            "SELECT DISTINCT line FROM segments"
            " WHERE dataset_id=? AND content LIKE '%the %'",
            (dataset_id,),
        ).fetchall()
        expected_lines = {r[0] for r in rows}
        assert len(expected_lines) > 1

        result = handle_encode("the ", ds)
        codes = [c.code for c in result.committed]
        if result.buffer is not None:
            codes.append(result.buffer.code)
        codes = [c for c in codes if c != UNKNOWN_CODE]

        search = handle_search(con, dataset_id, codes=codes)
        found_lines = {s["line"] for s in search["segments"]}
        assert expected_lines <= found_lines

    def test_unknown_code_not_in_postings(self, tmp_path):
        con, dataset_id, ds = _setup(tmp_path)

        posting_codes = {r[0] for r in con.execute(
            "SELECT DISTINCT code FROM postings WHERE dataset_id=?",
            (dataset_id,),
        )}
        assert UNKNOWN_CODE not in posting_codes
