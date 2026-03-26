# `/datasets` Endpoint — IMPLEMENTED

## Summary

A new `GET /datasets` endpoint that returns the list of loaded dataset/language
pairs. The UI needs this to populate archive and language selectors without
hardcoding values.

## Motivation

Every other endpoint requires `dataset` and `lang` parameters, but there is no
way to discover which pairs are available. The UI's `DatasetSelector` component
needs to populate its dropdowns dynamically.

## Current state

The `datasets` table already stores exactly the information needed:

```sql
CREATE TABLE IF NOT EXISTS datasets (
    id          INTEGER PRIMARY KEY,
    archive     TEXT NOT NULL,
    lang        TEXT NOT NULL,
    loaded_at   TEXT NOT NULL,
    UNIQUE(archive, lang)
);
```

No new tables or columns are required.

## Endpoint spec

### `GET /datasets`

No parameters. Returns all loaded dataset/language pairs.

**Response (200):**

```json
{
  "datasets": [
    {"archive": "en-he.txt", "lang": "en"},
    {"archive": "en-he.txt", "lang": "he"},
    {"archive": "en-ja.txt", "lang": "en"},
    {"archive": "en-ja.txt", "lang": "ja"}
  ]
}
```

Results are ordered by `(archive, lang)`.

**Errors:** None expected (empty list is a valid response).

## `app.py` changes

```python
@app.get("/datasets")
def datasets():
    rows = con.execute(
        "SELECT archive, lang FROM datasets ORDER BY archive, lang"
    ).fetchall()
    return jsonify({
        "datasets": [
            {"archive": r[0], "lang": r[1]}
            for r in rows
        ]
    })
```

## OpenAPI changes

```yaml
# New path
/datasets:
  get:
    operationId: datasets
    summary: List loaded datasets
    description: >
      Returns all loaded archive/language pairs. Use these values to
      populate the dataset and lang parameters for other endpoints.
    responses:
      "200":
        description: List of datasets
        content:
          application/json:
            schema:
              $ref: "#/components/schemas/DatasetList"

# New schemas
DatasetList:
  type: object
  required: [datasets]
  properties:
    datasets:
      type: array
      items:
        $ref: "#/components/schemas/DatasetEntry"

DatasetEntry:
  type: object
  required: [archive, lang]
  properties:
    archive:
      type: string
      description: Archive stem, e.g. "en-he.txt"
    lang:
      type: string
      description: Language code, e.g. "he"
```

## Test plan

### `tests/api/test_datasets.py`

No unit-level handler test needed — the query is trivial. Coverage via HTTP
tests only.

### `tests/server/test_app.py`

| Test                                   | Validates                                           |
|----------------------------------------|-----------------------------------------------------|
| `test_returns_200`                     | Endpoint exists and responds                        |
| `test_response_has_datasets_list`      | JSON has `datasets` key containing a list           |
| `test_entries_have_archive_and_lang`   | Each entry has `archive` (str) and `lang` (str)     |
| `test_loaded_dataset_appears`          | The fixture's `en-xx.txt`/`xx` pair is in the list  |
| `test_content_type_json`              | Response is `application/json`                       |

## Performance notes

Single unbounded `SELECT` on a table with O(10) rows. No index needed.
