# UI Test Suite Overview

## `src/lib/__tests__/api-client.test.ts`

| Test | Validates |
|------|-----------|
| `constructs URL with query params and returns parsed JSON` | URL built with query params, JSON parsed |
| `throws on non-OK response` | Non-200 response throws |
| `passes AbortSignal to fetch` | AbortSignal forwarded to fetch |

## `src/features/dataset-select/hooks/__tests__/useDatasets.test.ts`

| Test | Validates |
|------|-----------|
| `test_fetches_on_mount` | GET /datasets called once on mount |
| `test_populates_datasets` | Response parsed into dataset list |
| `test_empty_response` | Empty datasets array handled without error |

## `src/features/dataset-select/components/__tests__/DatasetSelector.test.tsx`

| Test | Validates |
|------|-----------|
| `test_renders_archive_options` | Unique archive values in first dropdown |
| `test_filters_langs_by_archive` | Second dropdown shows only langs for selected archive |
| `test_change_archive_fires_callback` | Selecting archive triggers onChange |
| `test_change_lang_fires_callback` | Selecting lang triggers onChange |

## `src/features/neighbors/components/__tests__/NeighborView.test.tsx`

| Test | Validates |
|------|-----------|
| `renders each neighbor as suffix (similarity) text` | Each neighbor shows formatted tag |
| `renders empty state when neighbors is empty` | No spans rendered for empty array |
| `swaps displayed neighbors when re-rendered with different data` | Re-render with new props updates output |

## `src/features/search-results/hooks/__tests__/useSearch.test.ts`

| Test | Validates |
|------|-----------|
| `test_fires_on_code_change` | /search called when code array changes |
| `test_filters_unknown_codes` | Code 0 (unknown) excluded from query |
| `test_debounce_150ms` | Rapid code changes debounced, only last fires |
| `test_cancels_inflight` | New search cancels previous AbortController |
| `test_empty_codes_skips_fetch` | No /search call when code array is empty |
| `test_results_replaced` | New response replaces previous results entirely |

## `src/features/search-results/components/__tests__/ResultList.test.tsx`

| Test | Validates |
|------|-----------|
| `test_renders_rows` | Each segment renders as a row with content and score |
| `test_score_displayed` | Score value visible in row |
| `test_line_displayed` | Line number visible in row |
| `test_empty_results` | Empty state message when no segments |
