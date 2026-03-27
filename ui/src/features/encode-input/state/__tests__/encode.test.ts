import { describe, expect, it } from "vitest";
import {
  encodeReducer,
  type EncodeState,
} from "../encode";

function makeState(overrides: Partial<EncodeState> = {}): EncodeState {
  return {
    dataset: "en-xx.txt",
    lang: "xx",
    inputText: "th",
    committed: [],
    buffer: { text: "th", code: 10, offset: 0, neighbors: [] },
    continuations: [
      { code: 20, suffix: "the" },
      { code: 21, suffix: "that" },
    ],
    focusedCode: 10,
    ...overrides,
  };
}

describe("encodeReducer", () => {
  it("test_append_char_within_continuations", () => {
    const state = makeState();
    const next = encodeReducer(state, { type: "APPEND_CHAR", char: "e" });

    // Buffer extended, no commit
    expect(next.buffer).not.toBeNull();
    expect(next.buffer!.text).toBe("the");
    expect(next.committed).toEqual([]);
    expect(next.inputText).toBe("the");
    // Code updated to match the continuation with exact suffix match
    expect(next.buffer!.code).toBe(20);
    expect(next.focusedCode).toBe(20);
  });

  it("test_append_char_outside_continuations", () => {
    const state = makeState();
    // 'x' doesn't match any continuation prefix
    const next = encodeReducer(state, { type: "APPEND_CHAR", char: "x" });

    // Buffer committed, new buffer started
    expect(next.committed).toHaveLength(1);
    expect(next.committed[0]).toEqual({
      code: 10,
      suffix: "th",
      offset: 0,
      length: 2,
      neighbors: [],
    });
    expect(next.buffer).not.toBeNull();
    expect(next.buffer!.text).toBe("x");
    expect(next.buffer!.code).toBe(0);
    expect(next.buffer!.offset).toBe(2);
    expect(next.inputText).toBe("thx");
    expect(next.continuations).toEqual([]);
  });

  it("test_encode_response_merges", () => {
    const state = makeState({
      committed: [
        { code: 5, suffix: "a", offset: 0, length: 1, neighbors: [] },
      ],
    });
    const newBuffer = { text: "th", code: 11, offset: 1, neighbors: [{ code: 99, suffix: "ti", similarity: 0.8 }] };
    const newContinuations = [{ code: 30, suffix: "the" }];

    const next = encodeReducer(state, {
      type: "ENCODE_RESPONSE",
      buffer: newBuffer,
      continuations: newContinuations,
    });

    // committed unchanged
    expect(next.committed).toEqual(state.committed);
    // buffer and continuations replaced
    expect(next.buffer).toEqual(newBuffer);
    expect(next.continuations).toEqual(newContinuations);
    expect(next.focusedCode).toBe(11);
  });

  it("test_dataset_change_resets_all", () => {
    const state = makeState({
      committed: [
        { code: 5, suffix: "a", offset: 0, length: 1, neighbors: [] },
      ],
    });
    const newCommitted = [
      { code: 50, suffix: "th", offset: 0, length: 2, neighbors: [] },
    ];
    const newBuffer = { text: "e", code: 51, offset: 2, neighbors: [] };
    const newContinuations = [{ code: 60, suffix: "en" }];

    const next = encodeReducer(state, {
      type: "DATASET_CHANGE",
      dataset: "en-yy.txt",
      lang: "yy",
      committed: newCommitted,
      buffer: newBuffer,
      continuations: newContinuations,
      inputText: "the",
    });

    expect(next.dataset).toBe("en-yy.txt");
    expect(next.lang).toBe("yy");
    expect(next.committed).toEqual(newCommitted);
    expect(next.buffer).toEqual(newBuffer);
    expect(next.continuations).toEqual(newContinuations);
    expect(next.inputText).toBe("the");
    expect(next.focusedCode).toBe(51);
  });

  it("test_focused_code_defaults_to_buffer", () => {
    // focusedCode should track buffer.code when no hover is active
    const state = makeState({
      buffer: { text: "th", code: 10, offset: 0, neighbors: [] },
      focusedCode: 10,
    });

    // After ENCODE_RESPONSE, focusedCode updates to new buffer code
    const next = encodeReducer(state, {
      type: "ENCODE_RESPONSE",
      buffer: { text: "th", code: 42, offset: 0, neighbors: [] },
      continuations: [],
    });

    expect(next.focusedCode).toBe(42);
  });

  it("test_hover_overrides_focused_code", () => {
    const state = makeState({
      buffer: { text: "th", code: 10, offset: 0, neighbors: [] },
      focusedCode: 10,
    });

    // Hover sets focusedCode to hovered chip's code
    const hovered = encodeReducer(state, { type: "HOVER_CODE", code: 99 });
    expect(hovered.focusedCode).toBe(99);

    // Unhover reverts to buffer code
    const unhovered = encodeReducer(hovered, { type: "UNHOVER" });
    expect(unhovered.focusedCode).toBe(10);
  });
});
