# Search App UI

## Summary

A React app providing incremental search over language corpora. The user types
into a search bar; each keystroke drives `/encode` (buffer only) and `/search`
(committed + buffer codes), producing a live result list with similarity
scoring. Neighbors for the active buffer (or any hovered committed code) are
displayed between the search bar and results.

## Layout

Vertical stack, top to bottom:

```
+-------------------------------------------------------+
| SearchBar                                             |
|  [archive v] [lang v]  [  search input             ] |
+-------------------------------------------------------+
| NeighborView                                          |
|  the(0.82)  thy(0.71)  th(0.65)  ...                 |
+-------------------------------------------------------+
| ResultList                                            |
|  1.  the cat sat on the mat       score 2.0  line 0  |
|  2.  the dog sat on the log       score 1.8  line 1  |
|  ...                                                  |
+-------------------------------------------------------+
```

## Component tree

```
App
 +-- SearchBar
 |    +-- DatasetSelector        archive + lang dropdowns
 |    +-- SearchInput             text input, renders committed chips + raw buffer
 +-- NeighborView                 shows neighbors for focused code
 +-- ResultList
      +-- ResultRow (per segment)
```

## File structure

Follows [Bulletproof React](https://github.com/alan2207/bulletproof-react/blob/master/docs/project-structure.md)
feature architecture. See `ui/CLAUDE.md` for rules.

```
ui/
  package.json
  tsconfig.json
  eslint.config.js
  vite.config.ts
  index.html
  src/
    app/
      App.tsx                     top-level layout, state coordination
      App.css                     layout styling
      main.tsx                    ReactDOM entry
    lib/
      api-client.ts               base fetch helper (base URL, error handling, AbortSignal)
    testing/
      handlers.ts                 MSW request handlers
      setup.ts                    vitest setup (MSW server)
    features/
      dataset-select/
        api/
          fetch-datasets.ts       GET /datasets fetch wrapper
        hooks/
          useDatasets.ts           fetches dataset list on mount
          __tests__/
            useDatasets.test.ts
        components/
          DatasetSelector.tsx      archive + lang dropdowns
          __tests__/
            DatasetSelector.test.tsx
      encode-input/
        api/
          fetch-encode.ts          GET /encode fetch wrapper
        hooks/
          useEncode.ts             manages encode state, debounce, buffer-only sends
          __tests__/
            useEncode.test.ts
        state/
          encode.ts                committed + buffer + continuations reducer
          __tests__/
            encode.test.ts
        components/
          SearchInput.tsx          input element with committed code chips
          __tests__/
            SearchInput.test.tsx
      search-results/
        api/
          fetch-search.ts          GET /search fetch wrapper
        hooks/
          useSearch.ts             drives /search from current code set
          __tests__/
            useSearch.test.ts
        components/
          ResultList.tsx           scrollable result list
          ResultRow.tsx            single search result with highlight
          __tests__/
            ResultList.test.tsx
      neighbors/
        components/
          NeighborView.tsx         horizontal neighbor tag list
          __tests__/
            NeighborView.test.tsx
```

`SearchBar` lives in `app/SearchBar.tsx` (not `components/`), because it
imports from features — ESLint's `import-x/no-restricted-paths` prevents
`src/components/` from importing `src/features/`.

### Feature boundaries

- **No cross-feature imports.** Each feature owns its API calls, hooks, state,
  and components. Features are composed at the `app/` level.
- **Unidirectional flow:** `lib/` and `components/` -> `features/` -> `app/`.
- **Types colocated** with the module that defines them — no central `types.ts`.
  Types may be duplicated across features (e.g. `NeighborEntry` in both
  `encode-input` and `neighbors`) — this is intentional.
- **No barrel files** — import directly from source files.
- ESLint enforces all of the above (see `eslint.config.js`).

## State model

All encoding state is held in a single reducer:

```typescript
interface EncodeState {
  dataset: string;            // e.g. "en-xx.txt"
  lang: string;               // e.g. "xx"
  inputText: string;          // raw user input
  committed: CommittedCode[]; // from /encode
  buffer: BufferState | null; // from /encode
  continuations: Continuation[];
  focusedCode: number | null; // code whose neighbors to show (buffer or hovered)
}
```

### Key invariant

`committed` and `buffer` are tracked locally. When the user types a character:

1. Append character to `inputText`.
2. Check if buffer + character appears in `continuations`.
   - **Yes:** extend buffer locally (update `buffer.text`, look up new code from
     continuations if exact match).
   - **No:** commit current buffer, start new buffer with the character.
3. Send only the **new buffer text** to `/encode` (with `input=<buffer.text>`).
   The server returns fresh `continuations` and `buffer.code` for just that
   fragment.
4. Merge the server response: replace local `buffer` and `continuations`, keep
   `committed` unchanged.

This means most keystrokes that extend the buffer within known continuations can
skip the network round-trip entirely. The call is only needed when:
- Buffer commits (new buffer starts, need fresh continuations).
- Continuations are exhausted (character not in any continuation suffix).
- Dataset/lang changes (full re-encode of the entire input).

### On dataset/lang change

When the user changes archive or language:

1. Take current `inputText` verbatim.
2. Call `/encode` with the full `inputText` against the new dataset/lang.
3. Replace `committed`, `buffer`, `continuations` entirely.
4. Re-drive `/search` with the new code set.

## Search flow

`useSearch` watches the code array `[...committed.map(c => c.code), buffer?.code]`
(filtering unknowns). On every change:

1. Call `/search?dataset=...&lang=...&codes=<joined>&min_sim=<threshold>`.
2. Replace `ResultList` contents.

The `min_sim` threshold can be exposed as a slider or left at a sensible default
(e.g. 0.5) for fuzzy matching.

## SearchInput rendering

The input is a hybrid: committed codes render as inline chips (styled spans),
and the raw buffer is the editable tail.

```
[ the |  cat | sa ]
  ^       ^     ^-- buffer (editable, highlighted)
  |       +-------- committed chip (hoverable)
  +---------------- committed chip (hoverable)
```

- **Buffer highlight:** identified by `buffer.offset` (character position in
  `inputText`), not by text content. The buffer is always a suffix of the input.
- **Hover on committed chip:** sets `focusedCode` to that chip's code, which
  swaps NeighborView to show that code's neighbors.
- **Mouse leaves chip / no hover:** `focusedCode` reverts to `buffer.code`.

## NeighborView

Displays neighbors for `focusedCode`. Source of neighbor data:

- **Buffer neighbors:** returned directly from `/encode` response.
- **Committed code neighbors:** also in the `/encode` response
  (`committed[i].neighbors`). Cached locally; no extra fetch needed.

Each neighbor renders as a tag: `suffix (similarity)`. Clicking a neighbor could
insert it as a search term (future enhancement).

## ResultRow highlight

Each `ResultRow` receives the current buffer text and its offset. The row
highlights the buffer's suffix within the segment content. Because the buffer is
a suffix encoding (not a word), highlighting matches by offset in the codebook,
not by string search in the content. The `score` field is displayed alongside.

Clicking a row could navigate to `/pair?dataset=...&line=<line>` to show the
full translation pair (future enhancement).

## Continuations dropdown

Below the input, show the top 3-5 continuations (from the `continuations`
array). Each shows the suffix extension. Clicking or pressing Tab/Down accepts
the continuation: extends `buffer.text` to the continuation's suffix, updates
`buffer.code`, and re-fetches continuations for the extended buffer.

### Continuation ordering

The codebook assigns codes in BFS order by descending visit count (see
`arch/api/codebook_bfs.md`). Lower codes correspond to shorter, more frequent
suffixes. Once the continuations query orders by code (a follow-up to the BFS
change), the first 3-5 entries from the server are the most useful ones — no
client-side reordering needed. The UI simply slices `continuations[0:5]`.

## Debounce strategy

- `/encode` calls debounce at ~50ms (fast enough for keystroke feel).
- `/search` calls debounce at ~150ms (avoids flooding during rapid typing).
- Both use `AbortController` to cancel in-flight requests when a new keystroke
  arrives.

## API surface used

| Endpoint    | When                              | Parameters                              |
|-------------|-----------------------------------|-----------------------------------------|
| `/datasets` | App startup                      | none                                    |
| `/encode`   | Buffer changes or dataset changes | `dataset`, `lang`, `input` (buffer only or full text) |
| `/search`   | Code set changes                  | `dataset`, `lang`, `codes`, `min_sim`, `limit` |
| `/pair`     | Future: click result row          | `dataset`, `line`                       |

## Infrastructure

### `vite.config.ts`

Required for React plugin (`@vitejs/plugin-react`) and vitest environment
config (`test.environment: 'jsdom'`, `test.setupFiles`, `test.globals: true`).
Dev server proxies API requests to the Flask backend.

### `index.html`

Standard Vite SPA entry at `ui/index.html`. References `src/app/main.tsx` as
the module entry point.

### `api-client.ts`

`apiGet<T>(path, params, signal?)` — constructs URL with query params, calls
`fetch`, checks `response.ok`, parses JSON. All feature API wrappers import
from this. Uses relative paths (`/datasets`, not `http://localhost:5000/...`) —
Vite dev server proxies to Flask.

### `testing/setup.ts`

Creates MSW `setupServer()` with no default handlers. Imports
`@testing-library/jest-dom/vitest` for DOM matchers. Registers
`beforeAll`/`afterEach`/`afterAll` lifecycle hooks. Feature tests add
per-test handlers via `server.use()`.

### `testing/handlers.ts`

Centralized MSW handlers for integration tests only. Created after all
features land. Not needed during feature development — feature tests use
`server.use()` per-test to avoid file conflicts between parallel agents.

## Dependencies

- React 19
- TypeScript
- Vite (build + dev server)
- No UI framework; plain CSS or CSS modules to start

## DatasetSelector

`useDatasets` calls `GET /datasets` on mount and populates two dropdowns:
archive and language. The archive dropdown lists unique `archive` values; the
language dropdown filters to languages available for the selected archive.
Changing either triggers the dataset/lang change flow (full re-encode).

## Future considerations

- `/pair` integration: click a result to see the translation pair inline.
- Continuation acceptance via keyboard (Tab/arrow keys).
- Search history / bookmarking (encode codes in URL hash).
- Similarity threshold slider in the UI.
- ~~Continuations query `ORDER BY code`~~ — delivered in codebook-bfs (see `arch/api/continuations_order.md`).
