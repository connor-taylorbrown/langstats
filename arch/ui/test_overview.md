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
