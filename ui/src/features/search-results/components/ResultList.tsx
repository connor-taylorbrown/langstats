import type { SearchResult } from "../api/fetch-search";
import { ResultRow } from "./ResultRow";

export function ResultList({
  results,
  loading: _loading,
}: {
  results: SearchResult | null;
  loading: boolean;
}) {
  if (!results || results.segments.length === 0) {
    return <div>No results</div>;
  }

  return (
    <div>
      {results.segments.map((hit) => (
        <ResultRow key={hit.segment_id} hit={hit} />
      ))}
    </div>
  );
}
