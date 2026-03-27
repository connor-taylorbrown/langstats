import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { server } from "../../../../testing/setup";
import { useDatasets } from "../useDatasets";

describe("useDatasets", () => {
  it("test_fetches_on_mount", async () => {
    let callCount = 0;
    server.use(
      http.get("/datasets", () => {
        callCount++;
        return HttpResponse.json({ datasets: [] });
      }),
    );

    renderHook(() => useDatasets());

    await waitFor(() => {
      expect(callCount).toBe(1);
    });
  });

  it("test_populates_datasets", async () => {
    const datasets = [
      { archive: "en-xx.txt", lang: "xx" },
      { archive: "en-yy.txt", lang: "yy" },
    ];
    server.use(
      http.get("/datasets", () => {
        return HttpResponse.json({ datasets });
      }),
    );

    const { result } = renderHook(() => useDatasets());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });
    expect(result.current.datasets).toEqual(datasets);
    expect(result.current.error).toBeNull();
  });

  it("test_empty_response", async () => {
    server.use(
      http.get("/datasets", () => {
        return HttpResponse.json({ datasets: [] });
      }),
    );

    const { result } = renderHook(() => useDatasets());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });
    expect(result.current.datasets).toEqual([]);
    expect(result.current.error).toBeNull();
  });
});
