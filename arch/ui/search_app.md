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

```
ui/
  package.json
  tsconfig.json
  vite.config.ts
  index.html
  src/
    main.tsx                      ReactDOM entry
    App.tsx                       top-level layout, state coordination
    api.ts                        fetch wrappers for /encode, /search, /pair
    types.ts                      TypeScript types mirroring API response shapes
    components/
      SearchBar.tsx               archive/lang selectors + SearchInput
      SearchInput.tsx             input element with committed code chips
      NeighborView.tsx            horizontal neighbor tag list
      ResultList.tsx              scrollable result list
      ResultRow.tsx               single search result with highlight
    hooks/
      useEncode.ts                manages encode state, debounce, buffer-only sends
      useSearch.ts                drives /search from current code set
      useDatasets.ts              loads available datasets (future: /datasets endpoint)
    state/
      encode.ts                   committed + buffer + continuations reducer
```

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

### Continuation ordering and codebook issue

Continuations are currently returned in codebook order. The codebook assigns
codes via depth-first traversal of the suffix trie, so code order has no
relationship to trie visit count (frequency). For the UI, the most useful
continuations are the most frequent ones.

**Required backend change:** The codebook should assign codes in breadth-first
order, which naturally groups codes by depth and, within a level, can be ordered
by descending visit count. This makes `ORDER BY code` a reasonable proxy for
"most common first" without needing a separate sort column. This is a separate
change tracked outside this spec.

Until the codebook is reordered, the UI should sort continuations client-side by
suffix length (shorter = more common in practice), or the API should accept an
`order_by` parameter.

## Debounce strategy

- `/encode` calls debounce at ~50ms (fast enough for keystroke feel).
- `/search` calls debounce at ~150ms (avoids flooding during rapid typing).
- Both use `AbortController` to cancel in-flight requests when a new keystroke
  arrives.

## API surface used

| Endpoint  | When                              | Parameters                              |
|-----------|-----------------------------------|-----------------------------------------|
| `/encode` | Buffer changes or dataset changes | `dataset`, `lang`, `input` (buffer only or full text) |
| `/search` | Code set changes                  | `dataset`, `lang`, `codes`, `min_sim`, `limit` |
| `/pair`   | Future: click result row          | `dataset`, `line`                       |

## Dependencies

- React 19
- TypeScript
- Vite (build + dev server)
- No UI framework; plain CSS or CSS modules to start

## Future considerations

- `/pair` integration: click a result to see the translation pair inline.
- Continuation acceptance via keyboard (Tab/arrow keys).
- Search history / bookmarking (encode codes in URL hash).
- Similarity threshold slider in the UI.
- Codebook breadth-first ordering (see note above).
