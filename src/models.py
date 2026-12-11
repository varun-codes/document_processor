"""Core domain models for document metadata processing."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class DocumentType(str, Enum):
    LOAN_APPLICATION = "LOAN_APPLICATION"
    BANK_STATEMENT = "BANK_STATEMENT"
    IDENTITY_DOCUMENT = "IDENTITY_DOCUMENT"
    SUPPORTING_EVIDENCE = "SUPPORTING_EVIDENCE"

    @classmethod
    def values(cls) -> list[str]:
        return [member.value for member in cls]


class Severity(str, Enum):
    ERROR = "error"      # record cannot be processed
    WARNING = "warning"  # record can be processed but needs attention


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    severity: Severity = Severity.ERROR
    field: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": self.severity.value,
            "field": self.field,
        }


@dataclass(frozen=True)
class DocumentRecord:
    """A document's metadata after it has passed validation."""

    document_id: str
    document_type: DocumentType
    category: str
    file_name: str
    status: str

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "DocumentRecord":
        """Build a record from a raw dict. Assumes the dict has been validated."""
        return cls(
            document_id=raw["document_id"],
            document_type=DocumentType(raw["document_type"]),
            category=raw["category"],
            file_name=raw["file_name"],
            status=raw["status"],
        )


@dataclass
class ValidationResult:
    """Outcome of validating one raw record."""

    index: int
    document_id: str | None
    document_type: str | None
    document_category: str | None
    document_status: str | None
    issues: list[ValidationIssue] = field(default_factory=list)
    record: DocumentRecord | None = None

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity is Severity.ERROR]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity is Severity.WARNING]

    @property
    def is_valid(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "document_id": self.document_id,
            "document_type": self.document_type,
            "document_category": self.document_category,
            "document_status": self.document_status,
            "is_valid": self.is_valid,
            "issues": [i.to_dict() for i in self.issues],
        }
