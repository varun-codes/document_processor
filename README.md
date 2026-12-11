# Document Processor

A small Python command-line tool. It reads a JSON file of document metadata records, checks each record against a set of validation rules, and prints a summary: totals, a breakdown by document type, category and status, issue counts by code, and per-record details.

- **Language:** Python 3.11 or later.
- **Dependencies:** none. The code and the tests use only the standard library, so `requirements.txt` is empty on purpose.
- **Tests:** 82 unit tests written with `unittest`. They all pass.

---

## Quick start for evaluators

Run every command from the repository root.

```bash
# 1. Run the full test suite (expected: "Ran 82 tests ... OK")
python3 -m unittest discover -s tests -t .

# 2. Run the tool on the sample data (expected: exit code 0)
python3 -m src sample_data/documents.json

# 3. Same, as JSON
python3 -m src sample_data/documents.json --format json
```

The tests also run under pytest if it is installed (`python3 -m pytest tests`), but pytest is not required.

---

## Project layout

```
document_processor/
├── README.md
├── requirements.txt          # empty: no third-party dependencies
├── sample_data/
│   └── documents.json        # 3 sample records, one with a duplicate ID
├── src/                      # the package (run as `python3 -m src`)
│   ├── __init__.py           # public API re-exports, __version__ = "0.1.0"
│   ├── __main__.py           # entry point for `python3 -m src`
│   ├── cli.py                # argument parsing, output, exit codes
│   ├── models.py             # DocumentType, Severity, ValidationIssue, DocumentRecord, ValidationResult
│   ├── processor.py          # loading/parsing JSON, running the validator, timing
│   ├── summary.py            # ProcessingSummary: aggregation + text/JSON rendering
│   └── validator.py          # rule-based Validator and the built-in rules
└── tests/
    ├── helpers.py            # make_raw() fixture builder and REMOVE sentinel
    ├── test_models.py
    ├── test_validator.py
    ├── test_summary.py
    ├── test_processor.py
    └── test_cli.py
```

---

## How it works

Data flows through these steps:

```
JSON file ──load_records──▶ list of raw entries ──Validator.validate_all──▶ list[ValidationResult]
                                                                                   │
                                     stdout / file ◀──to_text / to_dict── ProcessingSummary.from_results
```

1. **Load** (`processor.load_records` / `parse_records`). The input can be either of two shapes:
   - a top-level array: `[ {...}, {...} ]`
   - an object with a `documents` array: `{"documents": [ {...} ]}`

   Any other shape, invalid JSON, or an unreadable file raises `ProcessorError`. Each entry is passed on unchanged, even one that is not an object, so a bad entry is reported for that record alone and does not fail the whole batch.

2. **Validate** (`validator.Validator`). A rule is any callable `(raw_record: dict, ctx: ValidationContext) -> Iterable[ValidationIssue]`. Rules come in two groups:
   - **Structural rules** (`STRUCTURAL_RULES`: `check_required_fields`, `check_document_type`) enforce the data contract that `DocumentRecord` depends on. They always run first and can't be removed or replaced.
   - **Business rules** (`Validator.rules`, which defaults to `BUSINESS_RULES`: `check_duplicate_id`) can be configured. Passing `rules=` replaces them, and `add_rule()` adds to them.

   Every rule runs on every record, and all issues are collected rather than stopping at the first one. A `ValidationContext` holds state shared across one batch, such as the document IDs already seen. If a record has no **errors**, a typed `DocumentRecord` is built from it.

3. **Summarise** (`summary.ProcessingSummary`). The results are added up into totals, a success rate, breakdowns by type, category and status, and counts of error and warning codes. The summary can be rendered as aligned text or as a JSON-serialisable dict.

### Record format

```json
{
  "document_id":   "DOC001",
  "document_type": "BANK_STATEMENT",
  "category":      "FINANCIAL",
  "file_name":     "statement_001.pdf",
  "status":        "PROCESSED"
}
```

All five fields are required and must be non-empty strings. Extra keys are ignored.

### Validation rules

| Code | Severity | Raised when |
|---|---|---|
| `NOT_AN_OBJECT` | error | The entry is not a JSON object (for example a string, number, `null` or array). The rules do not run for it. |
| `MISSING_FIELD` | error | A required field is absent or `null`. |
| `INVALID_TYPE` | error | A required field is present but is not a non-empty string. Whitespace-only text counts as empty. |
| `UNKNOWN_DOCUMENT_TYPE` | error | `document_type` is a non-empty string but not one of `LOAN_APPLICATION`, `BANK_STATEMENT`, `IDENTITY_DOCUMENT`, `SUPPORTING_EVIDENCE`. The match is case-sensitive. |
| `DUPLICATE_ID` | warning | The `document_id` was already seen earlier in the same batch. The first occurrence is not flagged. |

- **Errors vs warnings:** an **error** makes a record invalid. A **warning** marks it for attention but leaves it valid.
- **Structural checks can't be bypassed:** even `Validator(rules=[])` still reports missing fields and unknown types. A malformed record is therefore always reported as invalid and never reaches `DocumentRecord.from_dict`.
- **No duplicate reports:** each rule skips values that another rule already reports. For example, an empty `document_type` produces only `INVALID_TYPE`, not `UNKNOWN_DOCUMENT_TYPE` as well.

### Extending the rules

```python
from src import Validator, ValidationIssue, process_file

def no_tmp_files(raw, ctx):
    if raw.get("file_name", "").endswith(".tmp"):
        yield ValidationIssue("TMP_FILE", "temporary file", field="file_name")

validator = Validator()          # structural rules + default business rules
validator.add_rule(no_tmp_files)
summary = process_file("sample_data/documents.json", validator=validator)
```

`Validator(rules=[no_tmp_files])` would instead replace the default business rules, so the duplicate-ID check would be dropped. The structural checks would still run. Passing a structural rule to `rules=` or `add_rule()` is ignored, so it never runs twice.

### Summary grouping

- Records are grouped by the raw `document_type`, `category` and `status` strings. An unrecognised type such as `"PAYSLIP"` gets its own row.
- If one of those fields is missing or is not a string, the record is grouped under `unknown`.
- `success_rate` is `valid / total`, and it is `0.0` for an empty batch.

---

## Command-line usage

```
python3 -m src INPUT [--format {text,json}] [--output FILE] [--no-records]
```

| Option | Effect |
|---|---|
| `--format text` (default) | Prints an aligned, human-readable report. |
| `--format json` | Prints the summary as JSON. |
| `--output FILE` | Writes the summary to `FILE` instead of stdout and prints a confirmation to stderr. |
| `--no-records` | Leaves out the per-record issue details (the `records` key in JSON, the "Record issues" section in text). |

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Every record is valid (warnings are allowed). |
| `1` | At least one record is invalid. |
| `2` | The input could not be loaded: missing file, unreadable file, invalid JSON or an unsupported shape. The message is printed to stderr as `error: ...`. |

### Example output (sample data)

`sample_data/documents.json` holds 3 records. `DOC001` appears twice, so the second copy gets a `DUPLICATE_ID` warning. All 3 records are still valid, so the exit code is `0`.

```
Document Processing Summary
============================================================
Source:                 sample_data/documents.json
Total records:          3
Valid:                  3
Invalid:                0
With warnings:          1
Success rate:           100.0%
Duration:               0.0 ms

By document type
------------------------------------------------------------
type                       total   valid  invalid
BANK_STATEMENT                 2       2        0
LOAN_APPLICATION               1       1        0

By document category
------------------------------------------------------------
category                   total   valid  invalid
FINANCIAL                      2       2        0
LENDING                        1       1        0

By document status
------------------------------------------------------------
status                     total   valid  invalid
PENDING                        1       1        0
PROCESSED                      2       2        0

Warnings by code
------------------------------------------------------------
DUPLICATE_ID                             1

Record issues
------------------------------------------------------------
[WARN] #2 DOC001
    warning DUPLICATE_ID: document_id 'DOC001' appears more than once
```

With `--format json`, the output has these top-level keys: `source`, `total_records`, `valid_records`, `invalid_records`, `records_with_warnings`, `success_rate` (rounded to 4 decimal places), `duration_seconds`, `error_counts`, `warning_counts`, `by_document_type`, `by_document_category`, `by_document_status` (each mapping a name to `{"total", "valid", "invalid"}`), and `records`. `records` lists only the records that have at least one issue.

---

## Tests

```bash
python3 -m unittest discover -s tests -t .        # all tests
python3 -m unittest tests.test_validator -v       # one module, verbose
```

The tests are standard-library `unittest` with no mocking frameworks. The file-system tests use `tempfile.TemporaryDirectory`, so they leave nothing behind. The CLI tests call `cli.main(argv)` directly and capture stdout and stderr, so they don't start a subprocess.

### What each test module covers

| Module | Tests | Covers |
|---|---|---|
| `test_models.py` | 12 | `DocumentType.values()`; `ValidationIssue` defaults, `to_dict`, immutability; `DocumentRecord.from_dict` (enum conversion, extra keys ignored, unknown type raises); `ValidationResult` errors/warnings/`is_valid` (warnings alone stay valid) and `to_dict`. |
| `test_validator.py` | 29 | Each built-in rule on its own: every missing field, `null`, wrong types, empty and whitespace-only strings, several bad fields at once; duplicate IDs (first occurrence recorded, repeat is a warning, invalid IDs skipped); every known type passes, unknown and wrong-case types fail, no double reporting. `Validator`: default business rules, structural rules always run first and are never duplicated, rules list copied rather than shared, regression tests showing `Validator(rules=[])` still reports missing fields and unknown types instead of crashing, a custom rule's error blocks the `DocumentRecord`, `DocumentRecord` built only when valid, entries that are not objects, non-string metadata stored as `None`, custom rules added or replacing the business defaults, `validate_all` indexing, shared vs fresh context, empty input. |
| `test_summary.py` | 16 | Empty batch; totals, success rate and error/warning code counts over a mixed batch; type/category/status breakdowns including the `unknown` group; `to_dict` field values and rounding, type/category/status breakdowns in the JSON, `records` limited to flagged records, `include_records=False`, JSON-serialisable; `to_text` header, sections, row formatting, `[WARN]`/`[INVALID]`/`<no id>` labels, `show_records=False`, and issue sections left out for a clean batch. |
| `test_processor.py` | 16 | `parse_records`: array, `documents` object, empty array, invalid JSON (message has source and line, original exception chained), unsupported shapes. `load_records`: `Path` and `str` paths, missing file, directory given as the input (an `OSError`), invalid JSON names the file. `process_records`: summary returned, default source, custom validator and context honoured (structural checks kept with a custom validator). `process_file`: end-to-end run on `sample_data/documents.json`, missing file raises. |
| `test_cli.py` | 9 | Parser defaults, invalid `--format` rejected; exit codes 0/1/2; text and JSON output; `--no-records` in both formats; `--output` writes the file with a trailing newline and prints a confirmation to stderr. |

`tests/helpers.make_raw(**overrides)` returns a valid record. To change a field, pass a new value, e.g. `make_raw(status=None)`. To remove a field, pass the `REMOVE` sentinel, e.g. `make_raw(status=REMOVE)`.

---

## Known limitations

These are known issues in the current code. The tests deliberately don't lock any of them in.

Fixed so far: custom rule sets used to bypass the structural checks and crash in `DocumentRecord.from_dict` (`KeyError` for a missing field, `ValueError` for an unknown type). Regression tests in `test_validator.py` now cover this. The out-of-date docstrings in `validator.py` and `cli.py` have also been corrected.

1. **Unused fields and imports.** `ValidationContext.now` is set but no rule uses it yet. `processor.py` imports `ValidationResult` and `UNKNOWN_TYPE`, and `validator.py` defines `_is_number` and `_parse_date`, but none of these are used. They look like groundwork for date and amount rules.
2. **The `unknown` label is shared.** Records with a missing type, category or status are grouped under the literal key `unknown`. A record whose real category is `"unknown"` would be counted in the same row.
