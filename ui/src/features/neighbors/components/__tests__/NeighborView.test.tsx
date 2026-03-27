import { render, screen } from "@testing-library/react";
import { NeighborView } from "../NeighborView";

describe("NeighborView", () => {
  it("renders each neighbor as suffix (similarity) text", () => {
    const neighbors = [
      { code: 1, suffix: "the", similarity: 0.82 },
      { code: 2, suffix: "thy", similarity: 0.7123 },
    ];

    render(<NeighborView neighbors={neighbors} />);

    expect(screen.getByText("the (0.82)")).toBeInTheDocument();
    expect(screen.getByText("thy (0.71)")).toBeInTheDocument();
  });

  it("renders empty state when neighbors is empty", () => {
    const { container } = render(<NeighborView neighbors={[]} />);

    // No neighbor tags rendered
    expect(container.querySelectorAll("span")).toHaveLength(0);
  });

  it("swaps displayed neighbors when re-rendered with different data", () => {
    const first = [
      { code: 1, suffix: "the", similarity: 0.82 },
    ];
    const second = [
      { code: 3, suffix: "cat", similarity: 0.55 },
      { code: 4, suffix: "car", similarity: 0.41 },
    ];

    const { rerender } = render(<NeighborView neighbors={first} />);
    expect(screen.getByText("the (0.82)")).toBeInTheDocument();

    rerender(<NeighborView neighbors={second} />);
    expect(screen.queryByText("the (0.82)")).not.toBeInTheDocument();
    expect(screen.getByText("cat (0.55)")).toBeInTheDocument();
    expect(screen.getByText("car (0.41)")).toBeInTheDocument();
  });
});
