import { http, HttpResponse } from "msw";
import { server } from "../../testing/setup";
import { apiGet } from "../api-client";

describe("apiGet", () => {
  it("constructs URL with query params and returns parsed JSON", async () => {
    server.use(
      http.get("/test", ({ request }) => {
        const url = new URL(request.url);
        const a = url.searchParams.get("a");
        const b = url.searchParams.get("b");
        return HttpResponse.json({ a, b });
      }),
    );

    const result = await apiGet<{ a: string; b: string }>("/test", {
      a: "1",
      b: "2",
    });
    expect(result).toEqual({ a: "1", b: "2" });
  });

  it("throws on non-OK response", async () => {
    server.use(
      http.get("/fail", () => new HttpResponse(null, { status: 404 })),
    );

    await expect(apiGet("/fail", {})).rejects.toThrow();
  });

  it("passes AbortSignal to fetch", async () => {
    server.use(
      http.get("/slow", async () => {
        await new Promise((r) => setTimeout(r, 5000));
        return HttpResponse.json({});
      }),
    );

    const controller = new AbortController();
    controller.abort();

    await expect(
      apiGet("/slow", {}, controller.signal),
    ).rejects.toThrow();
  });
});
