import { apiGet } from "../../../lib/api-client";

export interface DatasetEntry {
  archive: string;
  lang: string;
}

export interface DatasetList {
  datasets: DatasetEntry[];
}

export function fetchDatasets(): Promise<DatasetList> {
  return apiGet<DatasetList>("/datasets", {});
}
