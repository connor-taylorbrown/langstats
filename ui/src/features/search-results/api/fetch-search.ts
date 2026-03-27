import { apiGet } from "../../../lib/api-client";

interface SearchHit {
  segment_id: number;
  line: number;
  content: string;
  score: number;
}

interface SearchResult {
  total: number;
  segments: SearchHit[];
}

export type { SearchHit, SearchResult };

export function fetchSearch(
  dataset: string,
  lang: string,
  codes: number[],
  options?: { minSim?: number; limit?: number; offset?: number },
  signal?: AbortSignal,
): Promise<SearchResult> {
  const params: Record<string, string> = {
    dataset,
    lang,
    codes: codes.join(","),
  };
  if (options?.minSim !== undefined) params.min_sim = String(options.minSim);
  if (options?.limit !== undefined) params.limit = String(options.limit);
  if (options?.offset !== undefined) params.offset = String(options.offset);

  return apiGet<SearchResult>("/search", params, signal);
}
