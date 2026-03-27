import { render, screen } from "@testing-library/react";
import { ResultList } from "../ResultList";
import type { SearchResult } from "../../api/fetch-search";

const sampleResults: SearchResult = {
  total: 2,
  segments: [
    { segment_id: 1, line: 5, content: "the cat sat", score: 1.5 },
    { segment_id: 2, line: 12, content: "the dog ran", score: 0.9 },
  ],
};

describe("ResultList", () => {
  it("test_renders_rows", () => {
    render(<ResultList results={sampleResults} loading={false} />);
    expect(screen.getByText("the cat sat")).toBeInTheDocument();
    expect(screen.getByText("the dog ran")).toBeInTheDocument();
  });

  it("test_score_displayed", () => {
    render(<ResultList results={sampleResults} loading={false} />);
    expect(screen.getByText("1.5")).toBeInTheDocument();
    expect(screen.getByText("0.9")).toBeInTheDocument();
  });

  it("test_line_displayed", () => {
    render(<ResultList results={sampleResults} loading={false} />);
    expect(screen.getByText("5")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
  });

  it("test_empty_results", () => {
    render(<ResultList results={{ total: 0, segments: [] }} loading={false} />);
    expect(screen.getByText(/no results/i)).toBeInTheDocument();
  });
});
