import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { server } from "../../../../testing/setup";
import { useSearch } from "../useSearch";

const searchResponse = { total: 1, segments: [{ segment_id: 1, line: 0, content: "hello", score: 1.0 }] };

describe("useSearch", () => {
  it("test_fires_on_code_change", async () => {
    let requestUrl: URL | null = null;
    server.use(
      http.get("/search", ({ request }) => {
        requestUrl = new URL(request.url);
        return HttpResponse.json(searchResponse);
      }),
    );

    const { rerender } = renderHook(
      ({ codes }) => useSearch(codes, "test.txt", "en"),
      { initialProps: { codes: [1] } },
    );

    await waitFor(() => {
      expect(requestUrl).not.toBeNull();
    });

    expect(requestUrl!.searchParams.get("codes")).toBe("1");

    requestUrl = null;
    rerender({ codes: [1, 2] });

    await waitFor(() => {
      expect(requestUrl).not.toBeNull();
    });

    expect(requestUrl!.searchParams.get("codes")).toBe("1,2");
  });

  it("test_filters_unknown_codes", async () => {
    let requestUrl: URL | null = null;
    server.use(
      http.get("/search", ({ request }) => {
        requestUrl = new URL(request.url);
        return HttpResponse.json(searchResponse);
      }),
    );

    renderHook(() => useSearch([0, 3, 0, 5], "test.txt", "en"));

    await waitFor(() => {
      expect(requestUrl).not.toBeNull();
    });

    expect(requestUrl!.searchParams.get("codes")).toBe("3,5");
  });

  it("test_debounce_150ms", async () => {
    vi.useFakeTimers();
    let callCount = 0;
    let lastCodes: string | null = null;

    server.use(
      http.get("/search", ({ request }) => {
        callCount++;
        lastCodes = new URL(request.url).searchParams.get("codes");
        return HttpResponse.json(searchResponse);
      }),
    );

    const { rerender } = renderHook(
      ({ codes }) => useSearch(codes, "test.txt", "en"),
      { initialProps: { codes: [1] } },
    );

    // Rapid changes before debounce fires
    rerender({ codes: [2] });
    rerender({ codes: [3] });

    // Advance past debounce
    await vi.advanceTimersByTimeAsync(200);

    expect(callCount).toBe(1);
    expect(lastCodes).toBe("3");

    vi.useRealTimers();
  });

  it("test_cancels_inflight", async () => {
    let abortedSignals = 0;
    server.use(
      http.get("/search", ({ request }) => {
        request.signal.addEventListener("abort", () => {
          abortedSignals++;
        });
        return HttpResponse.json(searchResponse);
      }),
    );

    vi.useFakeTimers();

    const { rerender } = renderHook(
      ({ codes }) => useSearch(codes, "test.txt", "en"),
      { initialProps: { codes: [1] } },
    );

    // Let first request fire
    await vi.advanceTimersByTimeAsync(200);

    // Trigger a new search which should abort the previous controller
    rerender({ codes: [2] });
    await vi.advanceTimersByTimeAsync(200);

    expect(abortedSignals).toBe(1);

    vi.useRealTimers();
  });

  it("test_empty_codes_skips_fetch", async () => {
    let called = false;
    server.use(
      http.get("/search", () => {
        called = true;
        return HttpResponse.json(searchResponse);
      }),
    );

    vi.useFakeTimers();

    renderHook(() => useSearch([], "test.txt", "en"));

    await vi.advanceTimersByTimeAsync(300);

    expect(called).toBe(false);

    vi.useRealTimers();
  });

  it("test_results_replaced", async () => {
    const response1 = { total: 1, segments: [{ segment_id: 1, line: 0, content: "first", score: 1.0 }] };
    const response2 = { total: 1, segments: [{ segment_id: 2, line: 1, content: "second", score: 0.8 }] };

    let callCount = 0;
    server.use(
      http.get("/search", () => {
        callCount++;
        return HttpResponse.json(callCount === 1 ? response1 : response2);
      }),
    );

    const { result, rerender } = renderHook(
      ({ codes }) => useSearch(codes, "test.txt", "en"),
      { initialProps: { codes: [1] } },
    );

    await waitFor(() => {
      expect(result.current.results).not.toBeNull();
    });

    expect(result.current.results!.segments[0].content).toBe("first");

    rerender({ codes: [2] });

    await waitFor(() => {
      expect(result.current.results!.segments[0].content).toBe("second");
    });
  });
});
