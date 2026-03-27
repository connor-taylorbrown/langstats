# UI Test Suite Overview

## `src/lib/__tests__/api-client.test.ts`

| Test | Validates |
|------|-----------|
| `constructs URL with query params and returns parsed JSON` | apiGet builds URL, parses response |
| `throws on non-OK response` | apiGet rejects on 404 |
| `passes AbortSignal to fetch` | Aborted signal causes rejection |

## `src/features/neighbors/components/__tests__/NeighborView.test.tsx`

| Test | Validates |
|------|-----------|
| `renders each neighbor as suffix (similarity) text` | Each neighbor shows formatted tag |
| `renders empty state when neighbors is empty` | No spans rendered for empty array |
| `swaps displayed neighbors when re-rendered with different data` | Re-render with new props updates output |
