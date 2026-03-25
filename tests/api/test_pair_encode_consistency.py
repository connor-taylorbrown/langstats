import sqlite3
import zipfile

from langstats.api.encode import handle_encode
from langstats.api.dataset import Dataset
from langstats.api.store import SqliteStore
from langstats.api.loader import load_dataset
from langstats.api.pair import handle_pair
from langstats.trie.encoding import UNKNOWN_CODE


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
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS_EN, CORPUS_XX)
    load_dataset(archive, "en", db_path, prune_threshold=0.0)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    return db_path, con


class TestPairEncodeConsistency:
    def test_pair_codes_match_encode_codes(self, tmp_path):
        db_path, con = _load_both(tmp_path)
        pair_result = handle_pair(con, dataset="en-xx.txt", line=0)
        assert pair_result["status"] == 200

        store = SqliteStore(con)

        for lang in ("en", "xx"):
            ds_row = con.execute(
                "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang=?",
                (lang,),
            ).fetchone()
            dataset_id = ds_row[0]
            ds = Dataset(
                dataset_id=dataset_id,
                codebook_fn=store.codebook,
                continuations_fn=store.continuations,
                clusters_fn=store.clusters,
                neighbors_fn=store.neighbors,
                segments_fn=store.segments,
            )

            for seg in pair_result["data"][lang]["segments"]:
                enc = handle_encode(seg["content"], ds)
                enc_codes = [c.code for c in enc.committed]
                if enc.buffer is not None:
                    enc_codes.append(enc.buffer.code)
                assert seg["codes"] == enc_codes

    def test_pair_codes_match_postings(self, tmp_path):
        db_path, con = _load_both(tmp_path)
        pair_result = handle_pair(con, dataset="en-xx.txt", line=0)
        assert pair_result["status"] == 200

        for lang in ("en", "xx"):
            ds_row = con.execute(
                "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang=?",
                (lang,),
            ).fetchone()
            dataset_id = ds_row[0]

            seg_rows = con.execute(
                "SELECT segment_id, content FROM segments"
                " WHERE dataset_id=? AND line=0 ORDER BY segment_id",
                (dataset_id,),
            ).fetchall()

            pair_segs = pair_result["data"][lang]["segments"]
            assert len(pair_segs) == len(seg_rows)

            for (seg_id, _content), pair_seg in zip(seg_rows, pair_segs):
                posting_codes = {r[0] for r in con.execute(
                    "SELECT code FROM postings"
                    " WHERE dataset_id=? AND segment_id=?",
                    (dataset_id, seg_id),
                )}

                pair_codes = {c for c in pair_seg["codes"] if c != UNKNOWN_CODE}
                assert pair_codes <= posting_codes, (
                    f"lang={lang} seg_id={seg_id}: pair codes {pair_codes} "
                    f"not subset of posting codes {posting_codes}"
                )
