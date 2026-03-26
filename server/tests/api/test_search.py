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


# ---------------------------------------------------------------------------
# Similarity search tests
# ---------------------------------------------------------------------------


def _setup_with_neighbors(tmp_path):
    """Setup DB and insert synthetic neighbor rows for similarity testing."""
    con, dataset_id = _setup(tmp_path)

    # Find two codes that appear in different segments (not co-occurring)
    # We'll make one a "neighbor" of the other so fuzzy search can bridge them
    rows = con.execute(
        "SELECT code, segment_id FROM postings WHERE dataset_id=?",
        (dataset_id,),
    ).fetchall()

    from collections import defaultdict

    code_to_segs = defaultdict(set)
    for code, seg_id in rows:
        code_to_segs[code].add(seg_id)

    # Find two codes in disjoint segments
    codes = list(code_to_segs.keys())
    code_a = code_b = None
    for i, ca in enumerate(codes):
        for cb in codes[i + 1 :]:
            if code_to_segs[ca].isdisjoint(code_to_segs[cb]):
                code_a, cb_candidate = ca, cb
                code_b = cb_candidate
                break
        if code_a is not None:
            break

    assert code_a is not None, "need two codes in disjoint segments"

    # Insert a neighbor relationship: code_a -> code_b with similarity 0.7
    con.execute(
        "INSERT OR IGNORE INTO neighbors (dataset_id, code, neighbor, similarity)"
        " VALUES (?, ?, ?, ?)",
        (dataset_id, code_a, code_b, 0.7),
    )
    con.commit()

    return con, dataset_id, code_a, code_b, code_to_segs


class TestSimilaritySearch:
    """Similarity-scored search with neighbor expansion."""

    def test_default_min_sim_is_and(self, tmp_path):
        """min_sim=1.0 (default) matches only segments with all exact codes."""
        con, dataset_id, code_a, code_b, code_to_segs = _setup_with_neighbors(
            tmp_path
        )
        from langstats.api.search import handle_search

        # Searching for both codes with default min_sim should find nothing
        # (they're in disjoint segments)
        result = handle_search(con, dataset_id, codes=[code_a, code_b])
        assert result["total"] == 0

    def test_fuzzy_returns_more_results(self, tmp_path):
        """min_sim=0.3 returns >= results of min_sim=1.0."""
        con, dataset_id, code_a, code_b, code_to_segs = _setup_with_neighbors(
            tmp_path
        )
        from langstats.api.search import handle_search

        strict = handle_search(con, dataset_id, codes=[code_a], min_sim=1.0)
        fuzzy = handle_search(con, dataset_id, codes=[code_a], min_sim=0.3)
        assert fuzzy["total"] >= strict["total"]

    def test_score_descending_order(self, tmp_path):
        """Results sorted by score descending."""
        con, dataset_id, code_a, code_b, code_to_segs = _setup_with_neighbors(
            tmp_path
        )
        from langstats.api.search import handle_search

        result = handle_search(con, dataset_id, codes=[code_a], min_sim=0.3)
        scores = [s["score"] for s in result["segments"]]
        assert scores == sorted(scores, reverse=True)

    def test_exact_match_scores_n(self, tmp_path):
        """Segment with all exact codes scores len(codes)."""
        con, dataset_id = _setup(tmp_path)
        from langstats.api.search import handle_search

        # Find a code that appears in at least one segment
        row = con.execute(
            "SELECT code FROM postings WHERE dataset_id=? LIMIT 1",
            (dataset_id,),
        ).fetchone()
        code = row[0]

        result = handle_search(con, dataset_id, codes=[code], min_sim=1.0)
        for seg in result["segments"]:
            assert seg["score"] == 1.0

    def test_score_field_present(self, tmp_path):
        """Each segment has a float score field."""
        con, dataset_id = _setup(tmp_path)
        from langstats.api.search import handle_search

        row = con.execute(
            "SELECT code FROM postings WHERE dataset_id=? LIMIT 1",
            (dataset_id,),
        ).fetchone()
        result = handle_search(con, dataset_id, codes=[row[0]])
        for seg in result["segments"]:
            assert "score" in seg
            assert isinstance(seg["score"], float)

    def test_neighbor_contributes_score(self, tmp_path):
        """Segment with neighbor match has 0 < score < n."""
        con, dataset_id, code_a, code_b, code_to_segs = _setup_with_neighbors(
            tmp_path
        )
        from langstats.api.search import handle_search

        # Search for code_a with fuzzy matching; segments containing code_b
        # (a neighbor of code_a) should appear with score = 0.7
        result = handle_search(con, dataset_id, codes=[code_a], min_sim=0.3)
        neighbor_segs = [
            s
            for s in result["segments"]
            if s["segment_id"] in code_to_segs[code_b]
            and s["segment_id"] not in code_to_segs[code_a]
        ]
        assert len(neighbor_segs) > 0
        for seg in neighbor_segs:
            assert 0 < seg["score"] < 1.0

    def test_no_embeddings_same_as_and(self, tmp_path):
        """Without neighbor rows, fuzzy search degrades to AND."""
        con, dataset_id = _setup(tmp_path)
        from langstats.api.search import handle_search

        # No neighbors in a plain _setup() DB
        strict = handle_search(con, dataset_id, codes=[1], min_sim=1.0)
        fuzzy = handle_search(con, dataset_id, codes=[1], min_sim=0.3)
        assert strict["total"] == fuzzy["total"]
        strict_ids = {s["segment_id"] for s in strict["segments"]}
        fuzzy_ids = {s["segment_id"] for s in fuzzy["segments"]}
        assert strict_ids == fuzzy_ids


class TestSimilarityPagination:
    """Pagination works with similarity-scored results."""

    def test_total_reflects_all_matches(self, tmp_path):
        """total counts all scored segments, not just the page."""
        con, dataset_id, code_a, code_b, code_to_segs = _setup_with_neighbors(
            tmp_path
        )
        from langstats.api.search import handle_search

        full = handle_search(con, dataset_id, codes=[code_a], min_sim=0.3)
        page = handle_search(
            con, dataset_id, codes=[code_a], min_sim=0.3, limit=1
        )
        assert page["total"] == full["total"]
        assert len(page["segments"]) == 1

    def test_offset_skips_top_results(self, tmp_path):
        """offset=1 skips the highest-scoring result."""
        con, dataset_id, code_a, code_b, code_to_segs = _setup_with_neighbors(
            tmp_path
        )
        from langstats.api.search import handle_search

        full = handle_search(con, dataset_id, codes=[code_a], min_sim=0.3)
        if full["total"] < 2:
            return  # skip if not enough results
        page = handle_search(
            con, dataset_id, codes=[code_a], min_sim=0.3, offset=1
        )
        assert full["segments"][0]["segment_id"] not in [
            s["segment_id"] for s in page["segments"]
        ]
