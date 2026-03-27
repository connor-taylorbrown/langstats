import { http, HttpResponse } from "msw";

export const handlers = [
  http.get("/datasets", () => {
    return HttpResponse.json({
      datasets: [
        { archive: "en-de", lang: "de" },
        { archive: "en-de", lang: "en" },
        { archive: "en-fr", lang: "fr" },
      ],
    });
  }),

  http.get("/encode", ({ request }) => {
    const url = new URL(request.url);
    const input = url.searchParams.get("input") ?? "";

    // Simulate encoding: each char is a committed code, last char is buffer
    const committed = [];
    for (let i = 0; i < input.length - 1; i++) {
      committed.push({
        code: input.charCodeAt(i),
        suffix: input[i],
        offset: i,
        length: 1,
        neighbors: [
          { code: 900 + i, suffix: `n${i}`, similarity: 0.8 },
        ],
      });
    }

    const lastChar = input.length > 0 ? input[input.length - 1] : null;
    const buffer = lastChar
      ? {
          text: lastChar,
          code: lastChar.charCodeAt(0),
          offset: input.length - 1,
          neighbors: [
            { code: 999, suffix: "buf_neighbor", similarity: 0.75 },
          ],
        }
      : null;

    return HttpResponse.json({
      committed,
      buffer,
      continuations: [
        { code: 200, suffix: (lastChar ?? "") + "x" },
        { code: 201, suffix: (lastChar ?? "") + "y" },
      ],
    });
  }),

  http.get("/search", () => {
    return HttpResponse.json({
      total: 2,
      segments: [
        { segment_id: 1, line: 0, content: "the cat sat", score: 2.0 },
        { segment_id: 2, line: 1, content: "the dog sat", score: 1.8 },
      ],
    });
  }),
];
