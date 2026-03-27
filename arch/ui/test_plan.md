# Search App Test Plan

Test strategy for the React search app described in `search_app.md`.

Tests are colocated with source files inside each feature's `__tests__/`
directories. Integration tests live in `app/`.

## By feature

### `features/dataset-select`

#### `hooks/__tests__/useDatasets.test.ts`

| Test | Validates |
|------|-----------|
| `test_fetches_on_mount` | GET /datasets called once on mount |
| `test_populates_datasets` | Response parsed into dataset list |
| `test_empty_response` | Empty datasets array handled without error |

#### `components/__tests__/DatasetSelector.test.tsx`

| Test | Validates |
|------|-----------|
| `test_renders_archive_options` | Unique archive values in first dropdown |
| `test_filters_langs_by_archive` | Second dropdown shows only langs for selected archive |
| `test_change_archive_fires_callback` | Selecting archive triggers onChange |
| `test_change_lang_fires_callback` | Selecting lang triggers onChange |

### `features/encode-input`

#### `state/__tests__/encode.test.ts`

| Test | Validates |
|------|-----------|
| `test_append_char_within_continuations` | Buffer extended, no commit |
| `test_append_char_outside_continuations` | Buffer committed, new buffer started |
| `test_encode_response_merges` | Server response updates buffer + continuations, committed unchanged |
| `test_dataset_change_resets_all` | All fields replaced on dataset/lang change |
| `test_focused_code_defaults_to_buffer` | focusedCode tracks buffer.code when no hover |
| `test_hover_overrides_focused_code` | Hover sets focusedCode to hovered chip's code |

#### `hooks/__tests__/useEncode.test.ts`

| Test | Validates |
|------|-----------|
| `test_initial_state_empty` | committed=[], buffer=null, continuations=[] |
| `test_keystroke_extends_buffer` | Character within continuations extends buffer locally without fetch |
| `test_keystroke_outside_continuations_commits` | Character not in continuations commits current buffer, starts new |
| `test_commit_triggers_fetch` | New buffer sends /encode with buffer text only |
| `test_fetch_replaces_buffer_and_continuations` | Server response overwrites buffer and continuations, committed unchanged |
| `test_dataset_change_reencodes_full_input` | Changing dataset/lang sends /encode with full inputText |
| `test_dataset_change_replaces_all_state` | committed, buffer, continuations all replaced after dataset change |
| `test_debounce_cancels_inflight` | Rapid keystrokes cancel previous fetch via AbortController |
| `test_empty_input` | Empty input produces empty committed, null buffer |

#### `components/__tests__/SearchInput.test.tsx`

| Test | Validates |
|------|-----------|
| `test_renders_committed_chips` | Each committed code renders as a styled span |
| `test_buffer_is_editable` | Buffer text appears in the editable tail |
| `test_buffer_highlighted` | Buffer region has highlight styling |
| `test_hover_chip_sets_focused_code` | mouseenter on chip fires focusedCode callback |
| `test_mouse_leave_reverts_focused_code` | mouseleave reverts focusedCode to buffer code |
| `test_keystroke_dispatches_to_reducer` | Typing a character dispatches input action |

### `features/search-results`

#### `hooks/__tests__/useSearch.test.ts`

| Test | Validates |
|------|-----------|
| `test_fires_on_code_change` | /search called when code array changes |
| `test_filters_unknown_codes` | Code 0 (unknown) excluded from query |
| `test_debounce_150ms` | Rapid code changes debounced, only last fires |
| `test_cancels_inflight` | New search cancels previous AbortController |
| `test_empty_codes_skips_fetch` | No /search call when code array is empty |
| `test_results_replaced` | New response replaces previous results entirely |

#### `components/__tests__/ResultList.test.tsx`

| Test | Validates |
|------|-----------|
| `test_renders_rows` | Each segment renders as a row with content and score |
| `test_score_displayed` | Score value visible in row |
| `test_line_displayed` | Line number visible in row |
| `test_empty_results` | Empty state message when no segments |

### `features/neighbors`

#### `components/__tests__/NeighborView.test.tsx`

| Test | Validates |
|------|-----------|
| `test_renders_neighbor_tags` | Each neighbor shows as "suffix (similarity)" |
| `test_empty_neighbors` | No neighbors renders empty/placeholder |
| `test_updates_on_focused_code_change` | Swapping focusedCode swaps displayed neighbors |

### `app/` integration tests

#### `app/__tests__/integration.test.tsx`

Mock the API at the network layer with MSW. Mount `<App />` and drive
end-to-end flows.

| Test | Validates |
|------|-----------|
| `test_startup_loads_datasets` | App mounts, fetches /datasets, populates selectors |
| `test_type_and_search` | Type text -> /encode called -> codes update -> /search called -> results render |
| `test_continuation_extends_buffer` | Click continuation -> buffer extends -> new continuations load |
| `test_dataset_switch_reencodes` | Change archive/lang -> full /encode -> results update |
| `test_hover_chip_shows_neighbors` | Hover committed chip -> NeighborView shows that code's neighbors |
| `test_no_search_on_empty_input` | Empty input does not trigger /search |

## Tools

| Tool | Purpose |
|------|---------|
| Vitest | Test runner, fast HMR-aware |
| React Testing Library | Component rendering + queries |
| MSW (Mock Service Worker) | Network-level API mocking for integration tests |
| `@testing-library/user-event` | Realistic user interaction simulation |

## What's NOT tested here

- **Flask API correctness** — covered by `server/tests/server/test_app.py` and
  `server/tests/api/` (Python pytest suite).
- **Visual styling** — no snapshot or visual regression tests in v1.
- **Performance** — debounce timing is tested structurally (cancel called),
  not with real timers.
- **Browser compatibility** — rely on Vite's build targeting.
