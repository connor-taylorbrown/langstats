import io
import zipfile
from dataclasses import dataclass


@dataclass
class CorpusConfig:
    archive: str
    lang: str
    page_size: int = 1000
    cutoff: int | None = None

    def with_cutoff(self, cutoff):
        return CorpusConfig(
            archive=self.archive,
            lang=self.lang,
            page_size=self.page_size,
            cutoff=cutoff
        )

    def _member_name(self, zf):
        # archive stem is the pair, e.g. "en-he.txt" from "en-he.txt.zip"
        for name in zf.namelist():
            if name.endswith(f".{self.lang}"):
                return name
        raise KeyError(
            f"no member ending with '.{self.lang}' in {self.archive}"
        )

    def __iter__(self):
        with zipfile.ZipFile(self.archive, "r") as zf:
            member = self._member_name(zf)
            with zf.open(member) as raw:
                reader = io.TextIOWrapper(raw, encoding="utf-8")
                buf = []
                pages_yielded = 0
                for line in reader:
                    buf.append(line)
                    if len(buf) == self.page_size:
                        if self.cutoff is not None and pages_yielded >= self.cutoff:
                            return
                        yield "".join(buf)
                        pages_yielded += 1
                        buf = []
                if buf:
                    if self.cutoff is not None and pages_yielded >= self.cutoff:
                        return
                    yield "".join(buf)
