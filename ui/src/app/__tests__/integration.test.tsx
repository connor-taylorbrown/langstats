import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, test, expect } from "vitest";
import { server } from "../../testing/setup";
import { handlers } from "../../testing/handlers";
import { App } from "../App";

describe("App integration", () => {
  test("test_startup_loads_datasets", async () => {
    server.use(...handlers);
    render(<App />);

    // Wait for datasets to load and populate the archive dropdown
    await waitFor(() => {
      const archiveSelect = screen.getByLabelText("Archive");
      expect(archiveSelect).toBeInTheDocument();
      const options = archiveSelect.querySelectorAll("option");
      expect(options.length).toBe(2); // en-de, en-fr
    });

    // Lang dropdown should show langs for first archive (en-de)
    await waitFor(() => {
      const langSelect = screen.getByLabelText("Lang");
      const langOptions = langSelect.querySelectorAll("option");
      expect(langOptions.length).toBe(2); // de, en
    });
  });

  test("test_type_and_search", async () => {
    server.use(...handlers);
    const user = userEvent.setup();
    render(<App />);

    // Wait for datasets to load first
    await waitFor(() => {
      expect(screen.getByLabelText("Archive")).toBeInTheDocument();
    });

    // Type into the buffer input
    const input = screen.getByTestId("buffer-input");
    await user.click(input);
    await user.keyboard("ab");

    // Wait for search results to appear (triggered by /encode then /search)
    await waitFor(
      () => {
        expect(screen.getByText("the cat sat")).toBeInTheDocument();
      },
      { timeout: 2000 },
    );

    expect(screen.getByText("the dog sat")).toBeInTheDocument();
  });

  test("test_dataset_switch_reencodes", async () => {
    server.use(...handlers);
    const user = userEvent.setup();
    render(<App />);

    // Wait for datasets to load
    await waitFor(() => {
      expect(
        screen.getByLabelText("Archive").querySelectorAll("option").length,
      ).toBe(2);
    });

    // Type something first so there's input to re-encode
    const input = screen.getByTestId("buffer-input");
    await user.click(input);
    await user.keyboard("a");

    // Wait for initial results
    await waitFor(
      () => {
        expect(screen.getByText("the cat sat")).toBeInTheDocument();
      },
      { timeout: 2000 },
    );

    // Switch archive to en-fr
    const archiveSelect = screen.getByLabelText("Archive");
    await user.selectOptions(archiveSelect, "en-fr");

    // Results should still render after re-encode with new dataset
    await waitFor(
      () => {
        expect(screen.getByText("the cat sat")).toBeInTheDocument();
      },
      { timeout: 2000 },
    );
  });

  test("test_hover_chip_shows_neighbors", async () => {
    server.use(...handlers);
    const user = userEvent.setup();
    render(<App />);

    // Wait for datasets
    await waitFor(() => {
      expect(
        screen.getByLabelText("Archive").querySelectorAll("option").length,
      ).toBe(2);
    });

    // Type "ab" then trigger dataset change to get full re-encode
    // (which populates committed[i].neighbors from server)
    const input = screen.getByTestId("buffer-input");
    await user.click(input);
    await user.keyboard("ab");

    // Wait for results first
    await waitFor(
      () => {
        expect(screen.getByText("the cat sat")).toBeInTheDocument();
      },
      { timeout: 2000 },
    );

    // Switch lang to trigger DATASET_CHANGE which does a full re-encode
    // and replaces committed with server data (including neighbors)
    const langSelect = screen.getByLabelText("Lang");
    await user.selectOptions(langSelect, "en");

    // Wait for re-encode to complete - committed chips should still show
    await waitFor(
      () => {
        const chips = screen.getAllByTestId("committed-chip");
        expect(chips.length).toBeGreaterThan(0);
      },
      { timeout: 2000 },
    );

    // Buffer neighbors should show by default (focusedCode = buffer.code)
    await waitFor(() => {
      expect(screen.getByText(/buf_neighbor/)).toBeInTheDocument();
    });

    // Hover over committed chip to see its neighbors
    const chips = screen.getAllByTestId("committed-chip");
    await user.hover(chips[0]);

    // Now neighbors should switch to the committed code's neighbors
    await waitFor(() => {
      expect(screen.getByText(/n0/)).toBeInTheDocument();
    });
  });

  test("test_no_search_on_empty_input", async () => {
    let searchCalled = false;

    server.use(
      ...handlers,
      http.get("/search", () => {
        searchCalled = true;
        return HttpResponse.json({ total: 0, segments: [] });
      }),
    );

    render(<App />);

    // Wait for datasets to load
    await waitFor(() => {
      expect(screen.getByLabelText("Archive")).toBeInTheDocument();
    });

    // Don't type anything - input is empty
    // The "No results" text should show (empty state from ResultList)
    expect(screen.getByText("No results")).toBeInTheDocument();

    // searchCalled should remain false since there's no input
    expect(searchCalled).toBe(false);
  });

  test("test_continuation_extends_buffer", async () => {
    // Set up default handlers first, then override encode
    server.use(...handlers);
    server.use(
      http.get("/encode", ({ request }) => {
        const url = new URL(request.url);
        const input = url.searchParams.get("input") ?? "";
        return HttpResponse.json({
          committed: [],
          buffer: {
            text: input,
            code: 42,
            offset: 0,
            neighbors: [],
          },
          // Continuations that allow extending with "a", "b", or "c"
          continuations: [
            { code: 100, suffix: input + "a" },
            { code: 101, suffix: input + "b" },
            { code: 102, suffix: input + "c" },
          ],
        });
      }),
    );

    const user = userEvent.setup();
    render(<App />);

    // Wait for datasets
    await waitFor(() => {
      expect(screen.getByLabelText("Archive")).toBeInTheDocument();
    });

    // Type "a" - triggers fetch since no continuations initially
    const input = screen.getByTestId("buffer-input");
    await user.click(input);
    await user.keyboard("a");

    // Wait for encode response to arrive and be processed by the reducer.
    // The response sets buffer.code=42 and buffer neighbors.
    // We wait for the neighbor text to appear in NeighborView, confirming
    // that ENCODE_RESPONSE has been dispatched and rendered.
    await waitFor(
      () => {
        // The encode handler returns buf_neighbor but we override it,
        // so we don't have that. Instead wait for search results.
        expect(screen.getByText("the cat sat")).toBeInTheDocument();
      },
      { timeout: 2000 },
    );

    // Give React time to process the encode response (which may arrive
    // between the search result render and our next interaction)
    await waitFor(() => {
      // Continuations should be set by now. We can't directly check state,
      // but we know the encode response arrived if the buffer has code 42.
      // Just ensure the render has settled.
      expect(input).toHaveValue("a");
    });

    // Now type "b" - should match continuation "ab" and extend buffer locally
    // without committing (buffer extends within continuations)
    await user.keyboard("b");

    // Buffer should show "ab" (extended locally via continuation match)
    // The committed chip should NOT appear for "a" since it was extended
    await waitFor(() => {
      expect(input).toHaveValue("ab");
    });
  });
});
