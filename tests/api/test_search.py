import sqlite3
import zipfile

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


def _setup(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    dataset_id = con.execute(
        "SELECT id FROM datasets WHERE archive='en-xx.txt' AND lang='xx'"
    ).fetchone()[0]
    return con, dataset_id


class TestSearchResponseIncludesLine:
    """Test 1: Each result has an integer 'line' field."""

    def test_results_have_line_field(self, tmp_path):
        con, dataset_id = _setup(tmp_path)
        # Find a code that exists in postings
        row = con.execute(
            "SELECT code FROM postings WHERE dataset_id=? LIMIT 1",
            (dataset_id,),
        ).fetchone()
        assert row is not None, "need at least one posting"
        code = row[0]

        from langstats.api.search import handle_search

        result = handle_search(con, dataset_id, codes=[code])
        assert isinstance(result["total"], int)
        assert isinstance(result["segments"], list)
        for seg in result["segments"]:
            assert "line" in seg
            assert isinstance(seg["line"], int)


class TestSearchLineValuesCorrect:
    """Test 2: Code unique to a specific line returns the expected line number."""

    def test_unique_code_returns_correct_line(self, tmp_path):
        con, dataset_id = _setup(tmp_path)
        # Find a segment and its line, pick a code unique to that segment
        # "mat" only appears in line 0: "the cat sat on the mat."
        # Find the segment containing "mat"
        seg_row = con.execute(
            "SELECT segment_id, line FROM segments"
            " WHERE dataset_id=? AND content LIKE '%mat%'",
            (dataset_id,),
        ).fetchone()
        assert seg_row is not None, "need a segment containing 'mat'"
        target_seg_id, expected_line = seg_row

        # Find a code posted only to that segment
        code_row = con.execute(
            "SELECT code FROM postings"
            " WHERE dataset_id=? AND segment_id=?"
            " AND code NOT IN ("
            "   SELECT code FROM postings"
            "   WHERE dataset_id=? AND segment_id!=?"
            " )"
            " LIMIT 1",
            (dataset_id, target_seg_id, dataset_id, target_seg_id),
        ).fetchone()
        assert code_row is not None, "need a code unique to the 'mat' segment"
        unique_code = code_row[0]

        from langstats.api.search import handle_search

        result = handle_search(con, dataset_id, codes=[unique_code])
        assert result["total"] == 1
        assert result["segments"][0]["line"] == expected_line


class TestSearchAndSemantics:
    """Test 3: Two co-occurring codes return only the co-occurring segment."""

    def test_and_intersection(self, tmp_path):
        con, dataset_id = _setup(tmp_path)
        # "mat" is unique to line 0, "cat" appears in lines 0 and 2.
        # We need two codes that co-occur in exactly one segment.
        mat_seg = con.execute(
            "SELECT segment_id FROM segments"
            " WHERE dataset_id=? AND content LIKE '%mat%'",
            (dataset_id,),
        ).fetchone()
        assert mat_seg is not None

        # Get a code unique to the mat segment
        unique_code = con.execute(
            "SELECT code FROM postings"
            " WHERE dataset_id=? AND segment_id=?"
            " AND code NOT IN ("
            "   SELECT code FROM postings"
            "   WHERE dataset_id=? AND segment_id!=?"
            " )"
            " LIMIT 1",
            (dataset_id, mat_seg[0], dataset_id, mat_seg[0]),
        ).fetchone()
        assert unique_code is not None

        # Get a common code that appears in multiple segments
        common_code = con.execute(
            "SELECT code FROM postings"
            " WHERE dataset_id=? AND segment_id=?"
            " AND code IN ("
            "   SELECT code FROM postings"
            "   WHERE dataset_id=? AND segment_id!=?"
            " )"
            " LIMIT 1",
            (dataset_id, mat_seg[0], dataset_id, mat_seg[0]),
        ).fetchone()
        assert common_code is not None

        from langstats.api.search import handle_search

        result = handle_search(
            con, dataset_id, codes=[unique_code[0], common_code[0]],
        )
        assert result["total"] == 1
        assert result["segments"][0]["segment_id"] == mat_seg[0]


class TestSearchPagination:
    """Test 4: limit and offset work; total reflects full count."""

    def test_limit_restricts_results(self, tmp_path):
        con, dataset_id = _setup(tmp_path)
        # Use a common code that appears in multiple segments
        code_row = con.execute(
            "SELECT code, COUNT(*) as cnt FROM postings"
            " WHERE dataset_id=? GROUP BY code"
            " HAVING cnt > 1 LIMIT 1",
            (dataset_id,),
        ).fetchone()
        assert code_row is not None, "need a code with >1 posting"
        code = code_row[0]

        from langstats.api.search import handle_search

        full = handle_search(con, dataset_id, codes=[code])
        assert full["total"] > 1

        page1 = handle_search(con, dataset_id, codes=[code], limit=1)
        assert len(page1["segments"]) == 1
        assert page1["total"] == full["total"]

        page2 = handle_search(con, dataset_id, codes=[code], limit=1, offset=1)
        assert len(page2["segments"]) == 1
        assert page2["total"] == full["total"]
        assert page2["segments"][0]["segment_id"] != page1["segments"][0]["segment_id"]


class TestSearchNoMatches:
    """Test 5: Valid code with no postings returns empty."""

    def test_no_matches(self, tmp_path):
        con, dataset_id = _setup(tmp_path)
        # Use code 999999 which won't exist in postings
        from langstats.api.search import handle_search

        result = handle_search(con, dataset_id, codes=[999999])
        assert result["total"] == 0
        assert result["segments"] == []
