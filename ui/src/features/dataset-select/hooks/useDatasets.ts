import { useEffect, useState } from "react";
import {
  fetchDatasets,
  type DatasetEntry,
} from "../api/fetch-datasets";

export function useDatasets(): {
  datasets: DatasetEntry[];
  loading: boolean;
  error: Error | null;
} {
  const [datasets, setDatasets] = useState<DatasetEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    fetchDatasets()
      .then((data) => {
        setDatasets(data.datasets);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err : new Error(String(err)));
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  return { datasets, loading, error };
}
