import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SearchInput } from "../SearchInput";
import type { CommittedCode, BufferState } from "../../state/encode";

const committed: CommittedCode[] = [
  { code: 10, suffix: "the", offset: 0, length: 3, neighbors: [] },
  { code: 11, suffix: " cat", offset: 3, length: 4, neighbors: [] },
];

const buffer: BufferState = {
  text: " sa",
  code: 12,
  offset: 7,
  neighbors: [],
};

describe("SearchInput", () => {
  it("test_renders_committed_chips", () => {
    render(
      <SearchInput
        committed={committed}
        buffer={null}
        onInput={vi.fn()}
        onHoverCode={vi.fn()}
        onUnhover={vi.fn()}
      />,
    );

    const chips = screen.getAllByTestId("committed-chip");
    expect(chips).toHaveLength(2);
    expect(chips[0]).toHaveTextContent("the");
    expect(chips[1]).toHaveTextContent("cat");
  });

  it("test_buffer_is_editable", () => {
    render(
      <SearchInput
        committed={[]}
        buffer={buffer}
        onInput={vi.fn()}
        onHoverCode={vi.fn()}
        onUnhover={vi.fn()}
      />,
    );

    const input = screen.getByTestId<HTMLInputElement>("buffer-input");
    expect(input.value).toBe(" sa");
  });

  it("test_buffer_highlighted", () => {
    const { rerender } = render(
      <SearchInput
        committed={[]}
        buffer={buffer}
        onInput={vi.fn()}
        onHoverCode={vi.fn()}
        onUnhover={vi.fn()}
      />,
    );

    const input = screen.getByTestId<HTMLInputElement>("buffer-input");
    // Buffer present → highlight style applied
    expect(input.style.backgroundColor).toBe("rgb(255, 243, 205)");

    // No buffer → no highlight
    rerender(
      <SearchInput
        committed={[]}
        buffer={null}
        onInput={vi.fn()}
        onHoverCode={vi.fn()}
        onUnhover={vi.fn()}
      />,
    );
    expect(input.style.backgroundColor).toBe("");
  });

  it("test_hover_chip_sets_focused_code", async () => {
    const onHoverCode = vi.fn();
    const user = userEvent.setup();

    render(
      <SearchInput
        committed={committed}
        buffer={null}
        onInput={vi.fn()}
        onHoverCode={onHoverCode}
        onUnhover={vi.fn()}
      />,
    );

    const chips = screen.getAllByTestId("committed-chip");
    await user.hover(chips[0]);

    expect(onHoverCode).toHaveBeenCalledWith(10);
  });

  it("test_mouse_leave_reverts_focused_code", async () => {
    const onUnhover = vi.fn();
    const user = userEvent.setup();

    render(
      <SearchInput
        committed={committed}
        buffer={null}
        onInput={vi.fn()}
        onHoverCode={vi.fn()}
        onUnhover={onUnhover}
      />,
    );

    const chips = screen.getAllByTestId("committed-chip");
    await user.hover(chips[0]);
    await user.unhover(chips[0]);

    expect(onUnhover).toHaveBeenCalled();
  });

  it("test_keystroke_dispatches_to_reducer", async () => {
    const onInput = vi.fn();
    const user = userEvent.setup();

    render(
      <SearchInput
        committed={[]}
        buffer={{ text: "", code: 0, offset: 0, neighbors: [] }}
        onInput={onInput}
        onHoverCode={vi.fn()}
        onUnhover={vi.fn()}
      />,
    );

    const input = screen.getByTestId("buffer-input");
    await user.click(input);
    await user.keyboard("a");

    expect(onInput).toHaveBeenCalledWith("a");
  });
});
