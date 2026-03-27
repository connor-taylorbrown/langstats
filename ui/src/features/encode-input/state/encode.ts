export interface NeighborEntry {
  code: number;
  suffix: string;
  similarity: number;
}

export interface CommittedCode {
  code: number;
  suffix: string;
  offset: number;
  length: number;
  neighbors: NeighborEntry[];
}

export interface BufferState {
  text: string;
  code: number;
  offset: number;
  neighbors: NeighborEntry[];
}

export interface Continuation {
  code: number;
  suffix: string;
}

export interface EncodeState {
  dataset: string;
  lang: string;
  inputText: string;
  committed: CommittedCode[];
  buffer: BufferState | null;
  continuations: Continuation[];
  focusedCode: number | null;
}

export type EncodeAction =
  | { type: "APPEND_CHAR"; char: string }
  | {
      type: "ENCODE_RESPONSE";
      buffer: BufferState | null;
      continuations: Continuation[];
    }
  | {
      type: "DATASET_CHANGE";
      dataset: string;
      lang: string;
      committed: CommittedCode[];
      buffer: BufferState | null;
      continuations: Continuation[];
      inputText: string;
    }
  | { type: "HOVER_CODE"; code: number }
  | { type: "UNHOVER" };

export function encodeReducer(
  state: EncodeState,
  action: EncodeAction,
): EncodeState {
  switch (action.type) {
    case "APPEND_CHAR": {
      const newText = (state.buffer?.text ?? "") + action.char;
      const newInputText = state.inputText + action.char;

      // Check if newText is a prefix of any continuation suffix
      const matchingContinuation = state.continuations.find(
        (c) => c.suffix.startsWith(newText),
      );

      if (matchingContinuation) {
        // Extend buffer locally
        const exactMatch = state.continuations.find(
          (c) => c.suffix === newText,
        );
        const newCode = exactMatch
          ? exactMatch.code
          : (state.buffer?.code ?? 0);
        const newBuffer: BufferState = {
          text: newText,
          code: newCode,
          offset: state.buffer?.offset ?? state.inputText.length,
          neighbors: state.buffer?.neighbors ?? [],
        };
        return {
          ...state,
          inputText: newInputText,
          buffer: newBuffer,
          focusedCode: newCode,
        };
      } else {
        // Commit current buffer, start new buffer
        const newCommitted = state.buffer
          ? [
              ...state.committed,
              {
                code: state.buffer.code,
                suffix: state.buffer.text,
                offset: state.buffer.offset,
                length: state.buffer.text.length,
                neighbors: state.buffer.neighbors,
              },
            ]
          : [...state.committed];

        const newBuffer: BufferState = {
          text: action.char,
          code: 0,
          offset: state.inputText.length,
          neighbors: [],
        };

        return {
          ...state,
          inputText: newInputText,
          committed: newCommitted,
          buffer: newBuffer,
          continuations: [],
          focusedCode: 0,
        };
      }
    }
    case "DATASET_CHANGE": {
      return {
        dataset: action.dataset,
        lang: action.lang,
        inputText: action.inputText,
        committed: action.committed,
        buffer: action.buffer,
        continuations: action.continuations,
        focusedCode: action.buffer?.code ?? null,
      };
    }
    case "ENCODE_RESPONSE": {
      return {
        ...state,
        buffer: action.buffer,
        continuations: action.continuations,
        focusedCode: action.buffer?.code ?? null,
      };
    }
    case "HOVER_CODE": {
      return { ...state, focusedCode: action.code };
    }
    case "UNHOVER": {
      return { ...state, focusedCode: state.buffer?.code ?? null };
    }
    default:
      return state;
  }
}
