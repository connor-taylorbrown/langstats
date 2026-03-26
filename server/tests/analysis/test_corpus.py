import zipfile
from langstats.analysis.corpus import CorpusConfig


def _make_archive(tmp_path, en_lines, xx_lines, pair="en-xx"):
    archive = tmp_path / f"{pair}.txt.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"OpenSubtitles.{pair}.en", "\n".join(en_lines) + "\n")
        zf.writestr(f"OpenSubtitles.{pair}.xx", "\n".join(xx_lines) + "\n")
    return str(archive)


class TestSelectsLangFile:
    def test_selects_correct_lang_file(self, tmp_path):
        en = [f"en{i}" for i in range(5)]
        xx = [f"xx{i}" for i in range(5)]
        archive = _make_archive(tmp_path, en, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        text = "".join(config)
        assert "xx0" in text
        assert "en0" not in text


class TestPageSize:
    def test_exact_division(self, tmp_path):
        xx = [f"line{i}" for i in range(10)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=5)
        pages = list(config)
        assert len(pages) == 2
        for page in pages:
            assert page.count("\n") == 5

    def test_remainder(self, tmp_path):
        xx = [f"line{i}" for i in range(10)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=3)
        pages = list(config)
        assert len(pages) == 4
        assert pages[0].count("\n") == 3
        assert pages[-1].count("\n") == 1

    def test_larger_than_file(self, tmp_path):
        xx = [f"line{i}" for i in range(10)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=100)
        pages = list(config)
        assert len(pages) == 1

    def test_preserves_newlines(self, tmp_path):
        xx = ["alpha", "beta", "gamma"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=2)
        pages = list(config)
        assert pages[0] == "alpha\nbeta\n"
        assert pages[1] == "gamma\n"


class TestCutoff:
    def test_cutoff_none_yields_all(self, tmp_path):
        xx = [f"line{i}" for i in range(10)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=3)
        pages = list(config)
        assert len(pages) == 4

    def test_cutoff_limits_pages(self, tmp_path):
        xx = [f"line{i}" for i in range(10)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=3, cutoff=2)
        pages = list(config)
        assert len(pages) == 2

    def test_cutoff_one(self, tmp_path):
        xx = [f"line{i}" for i in range(10)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=3, cutoff=1)
        pages = list(config)
        assert len(pages) == 1
        assert pages[0].count("\n") == 3

    def test_cutoff_larger_than_total_pages(self, tmp_path):
        xx = [f"line{i}" for i in range(4)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=2, cutoff=100)
        pages = list(config)
        assert len(pages) == 2

    def test_cutoff_zero_yields_nothing(self, tmp_path):
        xx = [f"line{i}" for i in range(4)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=2, cutoff=0)
        pages = list(config)
        assert len(pages) == 0

    def test_cutoff_with_iterates_twice(self, tmp_path):
        xx = [f"line{i}" for i in range(10)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=3, cutoff=2)
        assert list(config) == list(config)


class TestEdgeCases:
    def test_missing_lang_raises(self, tmp_path):
        xx = ["line"]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="zz", page_size=10)
        try:
            list(config)
            assert False, "expected an error"
        except KeyError:
            pass

    def test_iterates_twice(self, tmp_path):
        xx = [f"line{i}" for i in range(4)]
        archive = _make_archive(tmp_path, xx, xx)
        config = CorpusConfig(archive=archive, lang="xx", page_size=2)
        first = list(config)
        second = list(config)
        assert first == second
