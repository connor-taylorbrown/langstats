from langstats.segmentation.segment import segment


def phrases(text):
    """Helper: return list of full slices (open + content + close) for quick assertions."""
    return [text[offset : offset + length] for offset, _, _, length in segment(text)]


def contents(text):
    """Helper: return list of content-only slices (no open/close markers)."""
    return [
        text[offset + open_len : offset + close_off]
        for offset, open_len, close_off, length in segment(text)
    ]


class TestBasicLatin:
    def test_no_punctuation(self):
        result = segment("hello world")
        assert len(result) == 1
        offset, open_len, close_off, length = result[0]
        assert offset == 0
        assert open_len == 0
        assert close_off == 11
        assert length == 11

    def test_simple_two_sentences(self):
        text = "Hello. World."
        p = phrases(text)
        assert p == ["Hello. ", "World."]

    def test_trailing_space(self):
        text = "Hello. "
        p = phrases(text)
        assert p == ["Hello. "]

    def test_abbreviation_mid_word(self):
        text = "U.S.A. is big."
        p = phrases(text)
        assert p == ["U.S.A. ", "is big."]

    def test_newline_closes(self):
        text = "Line one\nLine two"
        p = phrases(text)
        assert p == ["Line one\n", "Line two"]

    def test_compound_closing_marker(self):
        text = "she said.\u201d"
        result = segment(text)
        assert len(result) == 1

    def test_multiple_sentences(self):
        text = "A. B. C."
        p = phrases(text)
        assert p == ["A. ", "B. ", "C."]


class TestOpenCloseMarkers:
    def test_parens(self):
        text = "(Hello), next."
        result = segment(text)
        first = result[0]
        assert first[1] == 1  # open_len

    def test_compound_opening(self):
        text = "(\u201cHi\u201d)"
        result = segment(text)
        first = result[0]
        assert first[1] == 2  # open_len for ("

    def test_round_trip(self):
        text = "(Hello), next."
        reconstructed = "".join(
            text[offset : offset + length]
            for offset, _, _, length in segment(text)
        )
        assert reconstructed == text


class TestCJK:
    def test_cjk_full_stop_no_space(self):
        text = "\u8a9e\u3002\u6b21"
        p = phrases(text)
        assert len(p) == 2

    def test_mixed_cjk_latin(self):
        text = "Hello. \u8a9e\u3002Next."
        p = phrases(text)
        assert len(p) == 3


class TestHebrew:
    def test_standard_period(self):
        text = "\u05e9\u05dc\u05d5\u05dd. \u05e2\u05d5\u05dc\u05dd."
        p = phrases(text)
        assert len(p) == 2

    def test_gershayim_acronym_no_segment(self):
        text = "\u05e6\u05d4\u05f4\u05dc \u05d7\u05d6\u05e7."
        p = phrases(text)
        assert len(p) == 1

    def test_geresh_mid_word_no_segment(self):
        text = "\u05d2\u05f3\u05d9\u05e0\u05e1 \u05d9\u05e4\u05d4."
        p = phrases(text)
        assert len(p) == 1

    def test_geresh_word_boundary(self):
        text = "\u05d3\u05f3 \u05de\u05e8\u05e5."
        p = phrases(text)
        assert len(p) == 2

    def test_gershayim_as_quotes(self):
        text = "\u05d0\u05de\u05e8 \u05f4\u05e9\u05dc\u05d5\u05dd\u05f4 \u05dc\u05db\u05d5\u05dc\u05dd."
        result = segment(text)
        # ״שלום״ should produce a segment — opening and closing ״
        assert len(result) == 3

    def test_sof_pasuq_no_space(self):
        text = "\u05d1\u05e8\u05d0\u05e9\u05d9\u05ea\u05c3\u05d5\u05d9\u05d4\u05d9."
        p = phrases(text)
        assert len(p) == 2

    def test_acronym_and_quotes_same_sentence(self):
        text = "\u05e6\u05d4\u05f4\u05dc \u05d0\u05de\u05e8 \u05f4\u05d4\u05db\u05dc \u05d1\u05e1\u05d3\u05e8\u05f4 \u05d4\u05d9\u05d5\u05dd."
        result = segment(text)
        # acronym ״ should not segment; quote ״ should
        assert len(result) == 3


class TestMixedLatinHebrew:
    def test_latin_then_hebrew(self):
        text = "Hello. \u05e9\u05dc\u05d5\u05dd."
        p = phrases(text)
        assert len(p) == 2

    def test_hebrew_then_latin(self):
        text = "\u05e9\u05dc\u05d5\u05dd. Hello."
        p = phrases(text)
        assert len(p) == 2

    def test_latin_parens_hebrew_content(self):
        text = "(\u05e9\u05dc\u05d5\u05dd) hello."
        result = segment(text)
        assert result[0][1] == 1  # open_len for (
        assert len(result) == 2

    def test_hebrew_sentence_latin_abbreviation(self):
        text = "\u05d4\u05d5\u05d0 \u05d2\u05e8 \u05d1U.S.A. \u05d5\u05d7\u05d6\u05e8."
        p = phrases(text)
        # U.S.A. has dots mid-word (no segment), then ". " segments
        assert len(p) == 2

    def test_round_trip_mixed(self):
        text = "Hello. \u05e9\u05dc\u05d5\u05dd. World."
        reconstructed = "".join(
            text[offset : offset + length]
            for offset, _, _, length in segment(text)
        )
        assert reconstructed == text


class TestEdgeCases:
    def test_empty_input(self):
        assert segment("") == []

    def test_whitespace_only(self):
        result = segment("   ")
        assert len(result) <= 1
