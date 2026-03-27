import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DatasetSelector } from "../DatasetSelector";
import type { DatasetEntry } from "../../api/fetch-datasets";

const datasets: DatasetEntry[] = [
  { archive: "en-xx.txt", lang: "xx" },
  { archive: "en-xx.txt", lang: "yy" },
  { archive: "fr-zz.txt", lang: "zz" },
];

describe("DatasetSelector", () => {
  it("test_renders_archive_options", () => {
    render(
      <DatasetSelector
        datasets={datasets}
        archive="en-xx.txt"
        lang="xx"
        onArchiveChange={() => {}}
        onLangChange={() => {}}
      />,
    );

    const archiveSelect = screen.getByRole("combobox", { name: /archive/i });
    const options = Array.from(
      (archiveSelect as HTMLSelectElement).options,
    ).map((o) => o.value);
    expect(options).toEqual(["en-xx.txt", "fr-zz.txt"]);
  });

  it("test_filters_langs_by_archive", () => {
    render(
      <DatasetSelector
        datasets={datasets}
        archive="en-xx.txt"
        lang="xx"
        onArchiveChange={() => {}}
        onLangChange={() => {}}
      />,
    );

    const langSelect = screen.getByRole("combobox", { name: /lang/i });
    const options = Array.from(
      (langSelect as HTMLSelectElement).options,
    ).map((o) => o.value);
    expect(options).toEqual(["xx", "yy"]);
  });

  it("test_change_archive_fires_callback", async () => {
    const user = userEvent.setup();
    const onArchiveChange = vi.fn();

    render(
      <DatasetSelector
        datasets={datasets}
        archive="en-xx.txt"
        lang="xx"
        onArchiveChange={onArchiveChange}
        onLangChange={() => {}}
      />,
    );

    const archiveSelect = screen.getByRole("combobox", { name: /archive/i });
    await user.selectOptions(archiveSelect, "fr-zz.txt");
    expect(onArchiveChange).toHaveBeenCalledWith("fr-zz.txt");
  });

  it("test_change_lang_fires_callback", async () => {
    const user = userEvent.setup();
    const onLangChange = vi.fn();

    render(
      <DatasetSelector
        datasets={datasets}
        archive="en-xx.txt"
        lang="xx"
        onArchiveChange={() => {}}
        onLangChange={onLangChange}
      />,
    );

    const langSelect = screen.getByRole("combobox", { name: /lang/i });
    await user.selectOptions(langSelect, "yy");
    expect(onLangChange).toHaveBeenCalledWith("yy");
  });
});
