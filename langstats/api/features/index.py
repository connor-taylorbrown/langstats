import logging

from langstats.api.feature import Feature
from langstats.analysis.pipeline import encode_corpus

log = logging.getLogger(__name__)

SCHEMA = """\
CREATE TABLE IF NOT EXISTS postings (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    code        INTEGER NOT NULL,
    segment_id  INTEGER NOT NULL,
    PRIMARY KEY (dataset_id, code, segment_id)
);

CREATE TABLE IF NOT EXISTS segments (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(id),
    segment_id  INTEGER NOT NULL,
    line        INTEGER NOT NULL,
    content     TEXT NOT NULL,
    open_punc   TEXT NOT NULL DEFAULT '',
    close_punc  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (dataset_id, segment_id)
);

CREATE INDEX IF NOT EXISTS ix_segments_line
    ON segments(dataset_id, line);
"""


class IndexFeature(Feature):
    name = "index"

    def setup(self, parser):
        pass

    def schema(self):
        return SCHEMA

    def reload(self, con, dataset_id):
        con.execute("DELETE FROM postings WHERE dataset_id=?", (dataset_id,))
        con.execute("DELETE FROM segments WHERE dataset_id=?", (dataset_id,))

    def load(self, con, dataset_id, codebook, corpus, args):
        segment_id = 0
        for line, content, open_punc, close_punc, codes in encode_corpus(
            corpus, codebook
        ):
            if not content:
                continue
            con.execute(
                "INSERT INTO segments"
                " (dataset_id, segment_id, line, content, open_punc, close_punc)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (dataset_id, segment_id, line, content, open_punc, close_punc),
            )
            for code in set(codes):
                con.execute(
                    "INSERT OR IGNORE INTO postings (dataset_id, code, segment_id)"
                    " VALUES (?, ?, ?)",
                    (dataset_id, code, segment_id),
                )
            segment_id += 1
        log.info("index: committed %d segments, dataset_id=%d", segment_id, dataset_id)
