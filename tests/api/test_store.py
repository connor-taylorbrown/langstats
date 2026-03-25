import math

from langstats.api.store import build_codebook_from_rows


class TestBuildCodebookFromRows:
    def test_reads_code_suffix_pairs(self):
        rows = [(1, "a"), (2, "b"), (3, "ab")]
        cb = build_codebook_from_rows(rows)
        assert cb.code_to_suffix == {1: "a", 2: "b", 3: "ab"}
        assert cb.suffix_to_code == {"a": 1, "b": 2, "ab": 3}

    def test_preserves_code_assignment(self):
        # Codes are not sequential — should preserve the input codes
        rows = [(5, "x"), (10, "y"), (15, "xy")]
        cb = build_codebook_from_rows(rows)
        assert cb.code_to_suffix[5] == "x"
        assert cb.code_to_suffix[10] == "y"
        assert cb.code_to_suffix[15] == "xy"
        assert cb.suffix_to_code["x"] == 5

    def test_width_calculation(self):
        # 3 codes + 1 unknown = 4 -> ceil(log2(4)) = 2
        rows = [(1, "a"), (2, "b"), (3, "c")]
        cb = build_codebook_from_rows(rows)
        assert cb.width == math.ceil(math.log2(4))

        # 4 codes + 1 unknown = 5 -> ceil(log2(5)) = 3
        rows = [(1, "a"), (2, "b"), (3, "c"), (4, "d")]
        cb = build_codebook_from_rows(rows)
        assert cb.width == math.ceil(math.log2(5))

    def test_empty_rows(self):
        cb = build_codebook_from_rows([])
        assert cb.width == 0
        assert cb.code_to_suffix == {}
        assert cb.suffix_to_code == {}
        assert cb.max_len == 0
