# UI Test Suite Overview

## `src/lib/__tests__/api-client.test.ts`

| Test | Validates |
|------|-----------|
| constructs URL with query params and returns parsed JSON | apiGet builds URL and parses response |
| throws on non-OK response | apiGet rejects on HTTP error |
| passes AbortSignal to fetch | AbortSignal forwarded to fetch |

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
