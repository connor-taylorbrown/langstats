import type { SearchHit } from "../api/fetch-search";

export function ResultRow({ hit }: { hit: SearchHit }) {
  return (
    <div>
      <span>{hit.content}</span>
      <span>{hit.score}</span>
      <span>{hit.line}</span>
    </div>
  );
}
