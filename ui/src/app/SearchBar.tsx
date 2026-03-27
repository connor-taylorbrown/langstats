import { DatasetSelector } from "../features/dataset-select/components/DatasetSelector";
import type { DatasetEntry } from "../features/dataset-select/api/fetch-datasets";
import { SearchInput } from "../features/encode-input/components/SearchInput";
import type { CommittedCode, BufferState } from "../features/encode-input/state/encode";

interface SearchBarProps {
  datasets: DatasetEntry[];
  archive: string;
  lang: string;
  onArchiveChange: (archive: string) => void;
  onLangChange: (lang: string) => void;
  committed: CommittedCode[];
  buffer: BufferState | null;
  onInput: (char: string) => void;
  onHoverCode: (code: number) => void;
  onUnhover: () => void;
}

export function SearchBar({
  datasets,
  archive,
  lang,
  onArchiveChange,
  onLangChange,
  committed,
  buffer,
  onInput,
  onHoverCode,
  onUnhover,
}: SearchBarProps) {
  return (
    <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
      <DatasetSelector
        datasets={datasets}
        archive={archive}
        lang={lang}
        onArchiveChange={onArchiveChange}
        onLangChange={onLangChange}
      />
      <SearchInput
        committed={committed}
        buffer={buffer}
        onInput={onInput}
        onHoverCode={onHoverCode}
        onUnhover={onUnhover}
      />
    </div>
  );
}
