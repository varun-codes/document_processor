"""Shared fixtures for the test suite."""

from __future__ import annotations

from typing import Any

# Sentinel: pass as a field value to make_raw to delete that field.
REMOVE = object()


def make_raw(**overrides: Any) -> dict[str, Any]:
    """Return a valid raw document record, with fields overridden or removed.

    Pass ``REMOVE`` as a value to delete that field entirely.
    """
    raw: dict[str, Any] = {
        "document_id": "DOC001",
        "document_type": "BANK_STATEMENT",
        "category": "FINANCIAL",
        "file_name": "statement_001.pdf",
        "status": "PROCESSED",
    }
    for key, value in overrides.items():
        if value is REMOVE:
            raw.pop(key, None)
        else:
            raw[key] = value
    return raw

