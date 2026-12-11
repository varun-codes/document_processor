from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable

from .validator import ValidationContext, Validator
from .models import ValidationResult
from .summary import ProcessingSummary, UNKNOWN_TYPE


class ProcessorError(Exception):
    """Raised when a source cannot be read or is not in a supported shape."""
    pass

def load_records(path: str | Path) -> list[Any]:
    """Read a JSON file and return its list of processed records.

    Accepted shapes:
      * a top-level array:              [ {...}, {...} ]
      * an object with a "documents" key: {"documents": [ {...} ]}

    Individual entries are returned untouched (even if they are not objects)
    so the validator can report them per record instead of failing the batch.
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ProcessorError(f"File not found: {path}") from exc
    except OSError as exc:
        raise ProcessorError(f"Could not read {path}: {exc}") from exc

    return parse_records(text, source=str(path))

def parse_records(text: str, source: str = "<string>") -> list[Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProcessorError(
            f"Invalid JSON in {source} at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc

    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("documents"), list):
        return data["documents"]
    raise ProcessorError(
        f"{source}: expected a JSON array or an object with a 'documents' array"
    )


def process_records(
    records: Iterable[Any],
    source: str = "<memory>",
    validator: Validator | None = None,
    context: ValidationContext | None = None,
) -> ProcessingSummary:
    validator = validator or Validator()
    start = time.perf_counter()
    results = validator.validate_all(records, context)
    return ProcessingSummary.from_results(results, source, time.perf_counter() - start)


def process_file(
    path: str | Path,
    validator: Validator | None = None,
    context: ValidationContext | None = None,
) -> ProcessingSummary:
    return process_records(load_records(path), str(path), validator, context)