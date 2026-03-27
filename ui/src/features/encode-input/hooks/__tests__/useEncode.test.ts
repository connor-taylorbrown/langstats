import { renderHook, act, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { server } from "../../../../testing/setup";
import { useEncode } from "../useEncode";
import type { EncodeResponse } from "../../api/fetch-encode";

const DEBOUNCE_MS = 50;

function makeEncodeResponse(overrides: Partial<EncodeResponse> = {}): EncodeResponse {
  return {
    committed: [],
    buffer: { text: "t", code: 10, offset: 0, neighbors: [] },
    continuations: [
      { code: 20, suffix: "th" },
      { code: 21, suffix: "the" },
    ],
    ...overrides,
  };
}

describe("useEncode", () => {
  it("test_initial_state_empty", () => {
    const { result } = renderHook(() =>
      useEncode("en-xx.txt", "xx"),
    );

    expect(result.current.state.committed).toEqual([]);
    expect(result.current.state.buffer).toBeNull();
    expect(result.current.state.continuations).toEqual([]);
    expect(result.current.state.inputText).toBe("");
    expect(result.current.state.focusedCode).toBeNull();
  });

  it("test_keystroke_extends_buffer", async () => {
    // Setup: first keystroke triggers fetch, response gives continuations
    let fetchCount = 0;
    server.use(
      http.get("/encode", () => {
        fetchCount++;
        return HttpResponse.json(
          makeEncodeResponse({
            buffer: { text: "t", code: 10, offset: 0, neighbors: [] },
            continuations: [
              { code: 20, suffix: "th" },
              { code: 21, suffix: "the" },
            ],
          }),
        );
      }),
    );

    vi.useFakeTimers();
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    // First keystroke: no continuations, so it fetches
    act(() => {
      result.current.appendChar("t");
    });

    // Advance past debounce
    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(fetchCount).toBe(1);
    });

    // Now we have continuations. Second keystroke 'h' matches "th"
    act(() => {
      result.current.appendChar("h");
    });

    // No additional fetch should have been triggered
    expect(fetchCount).toBe(1);
    expect(result.current.state.buffer!.text).toBe("th");
    expect(result.current.state.buffer!.code).toBe(20);
    expect(result.current.state.committed).toEqual([]);
  });

  it("test_keystroke_outside_continuations_commits", async () => {
    server.use(
      http.get("/encode", () => {
        return HttpResponse.json(
          makeEncodeResponse({
            buffer: { text: "t", code: 10, offset: 0, neighbors: [] },
            continuations: [
              { code: 20, suffix: "th" },
            ],
          }),
        );
      }),
    );

    vi.useFakeTimers();
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    // First keystroke triggers fetch
    act(() => {
      result.current.appendChar("t");
    });

    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(result.current.state.buffer!.text).toBe("t");
    });

    // Now type 'x' which is NOT a prefix of any continuation
    act(() => {
      result.current.appendChar("x");
    });

    // Buffer committed, new buffer started
    expect(result.current.state.committed).toHaveLength(1);
    expect(result.current.state.committed[0].code).toBe(10);
    expect(result.current.state.committed[0].suffix).toBe("t");
    expect(result.current.state.buffer!.text).toBe("x");
    expect(result.current.state.buffer!.code).toBe(0);
  });

  it("test_commit_triggers_fetch", async () => {
    const fetchedInputs: string[] = [];
    server.use(
      http.get("/encode", ({ request }) => {
        const url = new URL(request.url);
        const input = url.searchParams.get("input") ?? "";
        fetchedInputs.push(input);
        return HttpResponse.json(
          makeEncodeResponse({
            buffer: { text: input, code: 10, offset: 0, neighbors: [] },
            continuations: [
              { code: 20, suffix: input + "h" },
            ],
          }),
        );
      }),
    );

    vi.useFakeTimers();
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    // First keystroke: 't' - no continuations, triggers fetch
    act(() => {
      result.current.appendChar("t");
    });
    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(fetchedInputs).toContain("t");
    });

    // Now type 'x' which doesn't match continuation "th"
    vi.useFakeTimers();
    act(() => {
      result.current.appendChar("x");
    });
    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    // /encode called with buffer text only (just "x", not "tx")
    await waitFor(() => {
      expect(fetchedInputs).toContain("x");
    });
  });

  it("test_fetch_replaces_buffer_and_continuations", async () => {
    const serverBuffer = { text: "t", code: 99, offset: 0, neighbors: [{ code: 88, suffix: "s", similarity: 0.9 }] };
    const serverContinuations = [{ code: 77, suffix: "to" }];
    server.use(
      http.get("/encode", () => {
        return HttpResponse.json(
          makeEncodeResponse({
            committed: [{ code: 5, suffix: "a", offset: 0, length: 1, neighbors: [] }],
            buffer: serverBuffer,
            continuations: serverContinuations,
          }),
        );
      }),
    );

    vi.useFakeTimers();
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    act(() => {
      result.current.appendChar("t");
    });
    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(result.current.state.buffer).toEqual(serverBuffer);
    });

    // Buffer and continuations replaced from server
    expect(result.current.state.continuations).toEqual(serverContinuations);
    // committed unchanged (ENCODE_RESPONSE doesn't touch committed)
    expect(result.current.state.committed).toEqual([]);
    expect(result.current.state.focusedCode).toBe(99);
  });

  it("test_dataset_change_reencodes_full_input", async () => {
    const fetchedInputs: string[] = [];
    const fetchedDatasets: string[] = [];
    server.use(
      http.get("/encode", ({ request }) => {
        const url = new URL(request.url);
        fetchedInputs.push(url.searchParams.get("input") ?? "");
        fetchedDatasets.push(url.searchParams.get("dataset") ?? "");
        return HttpResponse.json(
          makeEncodeResponse({
            buffer: { text: url.searchParams.get("input") ?? "", code: 10, offset: 0, neighbors: [] },
            continuations: [],
          }),
        );
      }),
    );

    vi.useFakeTimers();
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    // Type "the"
    act(() => {
      result.current.appendChar("t");
    });
    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(fetchedInputs.length).toBe(1);
    });

    // Now switch dataset — should send full inputText "t"
    act(() => {
      result.current.setDataset("en-yy.txt", "yy");
    });

    await waitFor(() => {
      expect(fetchedDatasets).toContain("en-yy.txt");
    });

    // The dataset change call should include full inputText
    const yyIndex = fetchedDatasets.indexOf("en-yy.txt");
    expect(fetchedInputs[yyIndex]).toBe("t");
  });

  it("test_dataset_change_replaces_all_state", async () => {
    const newCommitted = [{ code: 50, suffix: "t", offset: 0, length: 1, neighbors: [] }];
    const newBuffer = { text: "h", code: 51, offset: 1, neighbors: [] };
    const newContinuations = [{ code: 60, suffix: "he" }];

    let callCount = 0;
    server.use(
      http.get("/encode", () => {
        callCount++;
        if (callCount === 1) {
          // First call: initial keystroke
          return HttpResponse.json(
            makeEncodeResponse({
              buffer: { text: "t", code: 10, offset: 0, neighbors: [] },
              continuations: [],
            }),
          );
        }
        // Dataset change call
        return HttpResponse.json({
          committed: newCommitted,
          buffer: newBuffer,
          continuations: newContinuations,
        });
      }),
    );

    vi.useFakeTimers();
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    act(() => {
      result.current.appendChar("t");
    });
    // Type 'h' which will commit since no continuations from first response
    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(callCount).toBe(1);
    });

    act(() => {
      result.current.appendChar("h");
    });

    // Now switch dataset
    act(() => {
      result.current.setDataset("en-yy.txt", "yy");
    });

    await waitFor(() => {
      expect(result.current.state.dataset).toBe("en-yy.txt");
    });

    expect(result.current.state.lang).toBe("yy");
    expect(result.current.state.committed).toEqual(newCommitted);
    expect(result.current.state.buffer).toEqual(newBuffer);
    expect(result.current.state.continuations).toEqual(newContinuations);
  });

  it("test_debounce_cancels_inflight", async () => {
    const fetchedInputs: string[] = [];
    server.use(
      http.get("/encode", ({ request }) => {
        const url = new URL(request.url);
        const input = url.searchParams.get("input") ?? "";
        fetchedInputs.push(input);
        return HttpResponse.json(
          makeEncodeResponse({
            buffer: { text: input, code: 10, offset: 0, neighbors: [] },
            continuations: [],
          }),
        );
      }),
    );

    vi.useFakeTimers();
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    // Rapid keystrokes: each commits because no continuations
    act(() => {
      result.current.appendChar("a");
    });
    // Don't advance timers — fire another keystroke before debounce
    act(() => {
      result.current.appendChar("b");
    });

    // Now advance past debounce — only the last should fire
    act(() => {
      vi.advanceTimersByTime(DEBOUNCE_MS);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(fetchedInputs.length).toBeGreaterThan(0);
    });

    // Only the last keystroke's buffer text should have been fetched
    // First 'a' keystroke's fetch was cancelled by 'b' keystroke
    expect(fetchedInputs).toEqual(["b"]);
  });

  it("test_empty_input", () => {
    const { result } = renderHook(() => useEncode("en-xx.txt", "xx"));

    // With no input, state should be empty
    expect(result.current.state.committed).toEqual([]);
    expect(result.current.state.buffer).toBeNull();
    expect(result.current.state.inputText).toBe("");
  });
});
