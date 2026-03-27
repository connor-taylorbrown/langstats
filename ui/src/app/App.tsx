import { useState, useEffect, useMemo } from "react";
import { useDatasets } from "../features/dataset-select/hooks/useDatasets";
import { useEncode } from "../features/encode-input/hooks/useEncode";
import { useSearch } from "../features/search-results/hooks/useSearch";
import { NeighborView } from "../features/neighbors/components/NeighborView";
import { ResultList } from "../features/search-results/components/ResultList";
import { SearchBar } from "./SearchBar";
import "./App.css";

export function App() {
  const { datasets } = useDatasets();

  const [archive, setArchive] = useState("");
  const [lang, setLang] = useState("");

  // Set default archive/lang when datasets load
  useEffect(() => {
    if (datasets.length > 0 && archive === "") {
      const first = datasets[0];
      setArchive(first.archive);
      setLang(first.lang);
    }
  }, [datasets, archive]);

  const encode = useEncode(archive, lang);

  const codes = useMemo(() => {
    const result = [
      ...encode.state.committed.map((c) => c.code),
    ];
    if (encode.state.buffer?.code != null && encode.state.buffer.code !== 0) {
      result.push(encode.state.buffer.code);
    }
    return result;
  }, [encode.state.committed, encode.state.buffer]);

  const { results, loading: searchLoading } = useSearch(codes, archive, lang);

  // Find neighbors for the focused code
  const neighbors = useMemo(() => {
    const fc = encode.state.focusedCode;
    if (fc == null) return [];

    // Check buffer first
    if (encode.state.buffer && encode.state.buffer.code === fc) {
      return encode.state.buffer.neighbors;
    }

    // Check committed codes
    const match = encode.state.committed.find((c) => c.code === fc);
    if (match) return match.neighbors;

    return [];
  }, [encode.state.focusedCode, encode.state.buffer, encode.state.committed]);

  const handleArchiveChange = (newArchive: string) => {
    setArchive(newArchive);
    // Pick first lang for the new archive
    const langsForArchive = datasets.filter((d) => d.archive === newArchive);
    const newLang = langsForArchive.length > 0 ? langsForArchive[0].lang : "";
    setLang(newLang);
    encode.setDataset(newArchive, newLang);
  };

  const handleLangChange = (newLang: string) => {
    setLang(newLang);
    encode.setDataset(archive, newLang);
  };

  return (
    <div className="app">
      <SearchBar
        datasets={datasets}
        archive={archive}
        lang={lang}
        onArchiveChange={handleArchiveChange}
        onLangChange={handleLangChange}
        committed={encode.state.committed}
        buffer={encode.state.buffer}
        onInput={encode.appendChar}
        onHoverCode={encode.setHoveredCode}
        onUnhover={encode.clearHover}
      />
      <NeighborView neighbors={neighbors} />
      <ResultList results={results} loading={searchLoading} />
    </div>
  );
}
