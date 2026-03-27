import type { DatasetEntry } from "../api/fetch-datasets";

interface DatasetSelectorProps {
  datasets: DatasetEntry[];
  archive: string;
  lang: string;
  onArchiveChange: (archive: string) => void;
  onLangChange: (lang: string) => void;
}

export function DatasetSelector({
  datasets,
  archive,
  lang,
  onArchiveChange,
  onLangChange,
}: DatasetSelectorProps) {
  const uniqueArchives = [...new Set(datasets.map((d) => d.archive))];
  const langsForArchive = datasets
    .filter((d) => d.archive === archive)
    .map((d) => d.lang);

  return (
    <>
      <label>
        Archive
        <select
          value={archive}
          onChange={(e) => onArchiveChange(e.target.value)}
        >
          {uniqueArchives.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
      </label>
      <label>
        Lang
        <select value={lang} onChange={(e) => onLangChange(e.target.value)}>
          {langsForArchive.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}
