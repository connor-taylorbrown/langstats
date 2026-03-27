# UI Test Suite Overview

## `src/lib/__tests__/api-client.test.ts`

Tests for the base fetch helper (`apiGet`).

- **3 tests** covering successful fetch, error handling, query parameter construction.

## `src/features/encode-input/`

### `state/__tests__/encode.test.ts`

Pure reducer tests for `encodeReducer`.

- **test_append_char_within_continuations** — buffer extended, no commit
- **test_append_char_outside_continuations** — buffer committed, new buffer started
- **test_encode_response_merges** — server response updates buffer + continuations, committed unchanged
- **test_dataset_change_resets_all** — all fields replaced on dataset/lang change
- **test_focused_code_defaults_to_buffer** — focusedCode tracks buffer.code when no hover
- **test_hover_overrides_focused_code** — hover sets focusedCode to hovered chip's code

### `hooks/__tests__/useEncode.test.ts`

Hook tests using `renderHook`, MSW, and fake timers.

- **test_initial_state_empty** — committed=[], buffer=null, continuations=[]
- **test_keystroke_extends_buffer** — character within continuations extends buffer locally without fetch
- **test_keystroke_outside_continuations_commits** — character not in continuations commits current buffer
- **test_commit_triggers_fetch** — new buffer sends /encode with buffer text only
- **test_fetch_replaces_buffer_and_continuations** — server response overwrites buffer and continuations
- **test_dataset_change_reencodes_full_input** — changing dataset/lang sends /encode with full inputText
- **test_dataset_change_replaces_all_state** — committed, buffer, continuations all replaced after dataset change
- **test_debounce_cancels_inflight** — rapid keystrokes cancel previous fetch via debounce
- **test_empty_input** — empty input produces empty committed, null buffer

### `components/__tests__/SearchInput.test.tsx`

Component tests using React Testing Library and user-event.

- **test_renders_committed_chips** — each committed code renders as a styled span
- **test_buffer_is_editable** — buffer text appears in the editable tail
- **test_buffer_highlighted** — buffer region has highlight styling
- **test_hover_chip_sets_focused_code** — mouseenter on chip fires focusedCode callback
- **test_mouse_leave_reverts_focused_code** — mouseleave reverts focusedCode to buffer code
- **test_keystroke_dispatches_to_reducer** — typing a character dispatches input action
