import { useState, useEffect, useRef } from "react";
import { fetchSearch } from "../api/fetch-search";
import type { SearchResult } from "../api/fetch-search";

export function useSearch(
  codes: number[],
  dataset: string,
  lang: string,
): { results: SearchResult | null; loading: boolean } {
  const [results, setResults] = useState<SearchResult | null>(null);
  const [loading, setLoading] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Stable string key for codes array to use as dependency
  const codesKey = codes.join(",");

  useEffect(() => {
    // Filter out code 0 (unknown)
    const filtered = codes.filter((c) => c !== 0);

    if (filtered.length === 0) {
      setResults(null);
      setLoading(false);
      return;
    }

    setLoading(true);

    // Clear previous debounce timer
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
    }

    timerRef.current = setTimeout(() => {
      // Cancel in-flight request
      if (abortRef.current) {
        abortRef.current.abort();
      }

      const controller = new AbortController();
      abortRef.current = controller;

      fetchSearch(dataset, lang, filtered, undefined, controller.signal)
        .then((data) => {
          if (!controller.signal.aborted) {
            setResults(data);
            setLoading(false);
          }
        })
        .catch((err: unknown) => {
          if (err instanceof Error && err.name !== "AbortError") {
            setLoading(false);
          }
        });
    }, 150);

    return () => {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
      }
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [codesKey, dataset, lang]);

  return { results, loading };
}
