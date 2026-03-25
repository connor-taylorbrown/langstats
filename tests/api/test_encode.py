import sqlite3
import zipfile

from langstats.api.loader import load_dataset
from langstats.api.encode import handle_encode, setup_dataset
from langstats.trie.encoding import UNKNOWN_CODE


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


CORPUS = [
    "the cat sat on the mat.",
    "the dog sat on the log.",
    "the cat and the dog.",
]


def _setup(tmp_path):
    db_path = str(tmp_path / "test.db")
    archive = _make_archive(tmp_path, CORPUS, CORPUS)
    load_dataset(archive, "xx", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)
    codebook, get_continuations = setup_dataset(con, 1)
    return con, 1, codebook, get_continuations


class TestEncodeEndToEnd:
    def test_committed_plus_buffer_covers_input(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        text = "the cat"
        result = handle_encode(text, cb, get_cont, dataset_id=did)
        total = sum(c.length for c in result.committed)
        if result.buffer is not None:
            total += len(result.buffer.text)
        assert total == len(text)

    def test_committed_codes_valid(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        result = handle_encode("the cat", cb, get_cont, dataset_id=did)
        valid = set(cb.suffix_to_code.values()) | {UNKNOWN_CODE}
        for c in result.committed:
            assert c.code in valid

    def test_buffer_code_matches_suffix(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        result = handle_encode("th", cb, get_cont, dataset_id=did)
        if result.buffer is not None and result.buffer.text in cb.suffix_to_code:
            assert result.buffer.code == cb.suffix_to_code[result.buffer.text]

    def test_continuations_extend_buffer(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        result = handle_encode("th", cb, get_cont, dataset_id=did)
        if result.buffer is not None:
            for cont in result.continuations:
                assert cont.suffix.startswith(result.buffer.text)
                assert cont.suffix != result.buffer.text

    def test_continuations_are_codebook_entries(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        result = handle_encode("th", cb, get_cont, dataset_id=did)
        for cont in result.continuations:
            assert cont.suffix in cb.suffix_to_code
            assert cont.code == cb.suffix_to_code[cont.suffix]


class TestEncodeIncremental:
    def test_adding_char_extends_or_commits(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        prev = handle_encode("t", cb, get_cont, dataset_id=did)
        for text in ["th", "the"]:
            curr = handle_encode(text, cb, get_cont, dataset_id=did)
            # Either buffer grew (same committed count) or a code was committed
            assert (
                len(curr.committed) >= len(prev.committed)
            )
            prev = curr

    def test_continuations_narrow_with_input(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        r1 = handle_encode("t", cb, get_cont, dataset_id=did)
        r2 = handle_encode("th", cb, get_cont, dataset_id=did)
        # "th" continuations should be a subset of "t" continuations
        # (both are subtrees, and "th" subtree is within "t" subtree)
        s1 = {c.suffix for c in r1.continuations}
        s2 = {c.suffix for c in r2.continuations}
        assert s2 <= s1


class TestEncodeEdgeCases:
    def test_empty_input(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        result = handle_encode("", cb, get_cont, dataset_id=did)
        assert result.committed == []
        assert result.buffer is None
        # Continuations for empty buffer = all suffixes
        assert len(result.continuations) == len(cb.suffix_to_code)

    def test_all_unknown(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        result = handle_encode("$$$", cb, get_cont, dataset_id=did)
        assert all(c.code == UNKNOWN_CODE for c in result.committed)
        assert result.buffer is None

    def test_single_char_known(self, tmp_path):
        con, did, cb, get_cont = _setup(tmp_path)
        # 't' should be in the codebook (common in our corpus)
        assert "t" in cb.suffix_to_code
        result = handle_encode("t", cb, get_cont, dataset_id=did)
        assert result.committed == []
        assert result.buffer is not None
        assert result.buffer.text == "t"


# -- Regression: dataset_id != 1 --------------------------------------------

CORPUS_A = ["the cat sat.", "the dog sat."]
CORPUS_B = ["hello world.", "happy days."]


def _make_archive_single(tmp_path, lines, name, lang):
    """Create a zip with a single language member."""
    archive = tmp_path / f"{name}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{name}.{lang}", "\n".join(lines) + "\n")
    return str(archive)


def _setup_two_datasets(tmp_path):
    """Load two different datasets into the same DB.

    Dataset A (id=1) has 't','th','the',... in its codebook.
    Dataset B (id=2) has 'h','he','hel',... in its codebook.
    The bug: handle_encode hardcodes dataset_id=1 for continuations,
    so querying dataset B returns dataset A's suffixes -> KeyError.
    """
    db_path = str(tmp_path / "test.db")
    archive_a = _make_archive_single(tmp_path, CORPUS_A, "ds-a", "en")
    archive_b = _make_archive_single(tmp_path, CORPUS_B, "ds-b", "en")
    load_dataset(archive_a, "en", db_path, prune_threshold=0.0)
    load_dataset(archive_b, "en", db_path, prune_threshold=0.0)
    con = sqlite3.connect(db_path)

    # Verify dataset B got id=2
    row = con.execute(
        "SELECT id FROM datasets WHERE archive='ds-b.txt' AND lang='en'"
    ).fetchone()
    dataset_id_b = row[0]
    assert dataset_id_b != 1

    codebook_b, get_cont_b = setup_dataset(con, dataset_id_b)
    return con, dataset_id_b, codebook_b, get_cont_b


class TestEncodeMultipleDatasets:
    def test_second_dataset_does_not_crash(self, tmp_path):
        con, did, cb, get_cont = _setup_two_datasets(tmp_path)
        result = handle_encode("h", cb, get_cont, dataset_id=did)
        assert result.buffer is not None or len(result.committed) > 0

    def test_continuations_match_correct_codebook(self, tmp_path):
        con, did, cb, get_cont = _setup_two_datasets(tmp_path)
        result = handle_encode("h", cb, get_cont, dataset_id=did)
        for cont in result.continuations:
            assert cont.suffix in cb.suffix_to_code
            assert cont.code == cb.suffix_to_code[cont.suffix]

    def test_committed_codes_from_correct_codebook(self, tmp_path):
        con, did, cb, get_cont = _setup_two_datasets(tmp_path)
        result = handle_encode("hello", cb, get_cont, dataset_id=did)
        valid = set(cb.suffix_to_code.values()) | {UNKNOWN_CODE}
        for c in result.committed:
            assert c.code in valid
