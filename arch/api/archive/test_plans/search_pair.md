## Test plan

### /search

| # | Case | Setup | Assert |
|---|------|-------|--------|
| 1 | **Response includes line** | Load a corpus, search for a code known to match | Each result object has an integer `line` field |
| 2 | **Line values are correct** | Load corpus with known content; search for a code unique to a specific line | Returned `line` matches the expected global position of that content |
| 3 | **AND semantics preserved** | Search with two codes that co-occur in one segment but not another | Only the co-occurring segment is returned |
| 4 | **Pagination** | Search producing >1 result with `limit=1` | First page returns 1 result; `offset=1` returns the next; `total` reflects the full count |
| 5 | **No matches** | Search for a code that exists in the codebook but has no postings | `total` is 0, `segments` is empty |
| 6 | **Missing required params** | Omit `dataset`, `lang`, or `codes` | 400 with descriptive error |
| 7 | **Unknown dataset/lang** | Valid params but non-existent dataset | 404 |

### /pair

| # | Case | Setup | Assert |
|---|------|-------|--------|
| 1 | **Both languages returned** | Load both languages from an archive; request a line with content in both | Response has keys for both language codes; each contains non-empty `segments` |
| 2 | **Segments are correctly ordered** | Line with multiple segments (e.g. comma-separated clauses) | Segments appear in `segment_id` order; concatenating `open_punc + content + close_punc` reconstructs the original line |
| 3 | **Encoding is valid** | Request a pair | Every code in each segment's `codes` is either `UNKNOWN_CODE` or present in that language's codebook |
| 4 | **Encoding is correct** | Load a small corpus where codebook and encoding are manually verifiable | `codes` match `encode_segment(content, codebook)` for each segment |
| 5 | **Punctuation round-trip** | Line with opening and closing punctuation (e.g. `\u201cHello!\u201d`) | `open_punc` and `close_punc` are non-empty and correct |
| 6 | **Single language loaded** | Load only one language from an archive; request a pair | Response contains only that language's key |
| 7 | **Non-existent line** | Request a line beyond the corpus | Response has language keys but each with empty `segments` |
| 8 | **Unknown archive** | Request with a dataset that has no loaded languages | 404 |
| 9 | **Missing required params** | Omit `dataset` or `line` | 400 with descriptive error |
| 10 | **Asymmetric segmentation** | Two languages where the same line produces different segment counts | Both languages returned correctly; segment counts differ |
