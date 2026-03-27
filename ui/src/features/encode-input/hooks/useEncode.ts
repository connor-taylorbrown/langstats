import { useReducer, useRef, useCallback } from "react";
import {
  encodeReducer,
  type EncodeState,
} from "../state/encode";
import { fetchEncode } from "../api/fetch-encode";

const DEBOUNCE_MS = 50;

function initialState(dataset: string, lang: string): EncodeState {
  return {
    dataset,
    lang,
    inputText: "",
    committed: [],
    buffer: null,
    continuations: [],
    focusedCode: null,
  };
}

export function useEncode(dataset: string, lang: string) {
  const [state, dispatch] = useReducer(
    encodeReducer,
    { dataset, lang },
    (init) => initialState(init.dataset, init.lang),
  );

  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const stateRef = useRef(state);
  stateRef.current = state;

  const doFetch = useCallback(
    (inputText: string, ds: string, ln: string) => {
      if (timeoutRef.current !== null) {
        clearTimeout(timeoutRef.current);
      }
      if (controllerRef.current) {
        controllerRef.current.abort();
      }

      const controller = new AbortController();
      controllerRef.current = controller;

      timeoutRef.current = setTimeout(() => {
        fetchEncode(ds, ln, inputText, controller.signal)
          .then((response) => {
            dispatch({
              type: "ENCODE_RESPONSE",
              buffer: response.buffer,
              continuations: response.continuations,
            });
          })
          .catch((err: unknown) => {
            if (err instanceof DOMException && err.name === "AbortError") {
              return;
            }
          });
      }, DEBOUNCE_MS);
    },
    [],
  );

  const appendChar = useCallback(
    (char: string) => {
      dispatch({ type: "APPEND_CHAR", char });

      // After dispatch, check if we need to fetch
      // We need to read the state after dispatch, but useReducer is sync
      // so stateRef.current still has the OLD state. We compute the next
      // state manually to decide.
      const current = stateRef.current;
      const newText = (current.buffer?.text ?? "") + char;
      const hasPrefix = current.continuations.some((c) =>
        c.suffix.startsWith(newText),
      );

      if (!hasPrefix) {
        // Buffer was committed, new buffer started with `char`
        doFetch(char, current.dataset, current.lang);
      }
    },
    [doFetch],
  );

  const setDataset = useCallback(
    (newDataset: string, newLang: string) => {
      if (timeoutRef.current !== null) {
        clearTimeout(timeoutRef.current);
      }
      if (controllerRef.current) {
        controllerRef.current.abort();
      }

      const controller = new AbortController();
      controllerRef.current = controller;

      const currentInputText = stateRef.current.inputText;

      if (currentInputText.length === 0) {
        dispatch({
          type: "DATASET_CHANGE",
          dataset: newDataset,
          lang: newLang,
          committed: [],
          buffer: null,
          continuations: [],
          inputText: "",
        });
        return;
      }

      fetchEncode(newDataset, newLang, currentInputText, controller.signal)
        .then((response) => {
          dispatch({
            type: "DATASET_CHANGE",
            dataset: newDataset,
            lang: newLang,
            committed: response.committed,
            buffer: response.buffer,
            continuations: response.continuations,
            inputText: currentInputText,
          });
        })
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === "AbortError") {
            return;
          }
        });
    },
    [],
  );

  const setHoveredCode = useCallback(
    (code: number) => {
      dispatch({ type: "HOVER_CODE", code });
    },
    [],
  );

  const clearHover = useCallback(() => {
    dispatch({ type: "UNHOVER" });
  }, []);

  return { state, appendChar, setDataset, setHoveredCode, clearHover };
}
