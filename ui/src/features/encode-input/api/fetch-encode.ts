import { apiGet } from "../../../lib/api-client";
import type {
  CommittedCode,
  BufferState,
  Continuation,
} from "../state/encode";

export interface EncodeResponse {
  committed: CommittedCode[];
  buffer: BufferState | null;
  continuations: Continuation[];
}

export function fetchEncode(
  dataset: string,
  lang: string,
  input: string,
  signal?: AbortSignal,
): Promise<EncodeResponse> {
  return apiGet<EncodeResponse>(
    "/encode",
    { dataset, lang, input },
    signal,
  );
}
