"""Rule-based validation of raw document metadata records.

A rule is any callable taking ``(raw_record, context)`` and returning an
iterable of ``ValidationIssue``. Rules come in two groups:

* Structural rules (``STRUCTURAL_RULES``) enforce the data contract that
  ``DocumentRecord`` relies on: required fields and a known document type.
  They always run first and cannot be removed, so custom rules can never let
  a malformed record through to ``DocumentRecord.from_dict``.
* Business rules (``Validator.rules``, ``BUSINESS_RULES`` by default) are
  configurable. New checks can be added without touching existing ones:

    validator = Validator()
    validator.add_rule(my_rule)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Callable, Iterable

from .models import (
    DocumentRecord,
    DocumentType,
    Severity,
    ValidationIssue,
    ValidationResult,
)


@dataclass
class ValidationContext:
    """Configuration plus state shared across a batch of records."""

    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    seen_document_ids: set[str] = field(default_factory=set)


Rule = Callable[[dict[str, Any], ValidationContext], Iterable[ValidationIssue]]


def _error(code: str, message: str, field_name: str | None = None) -> ValidationIssue:
    return ValidationIssue(code, message, Severity.ERROR, field_name)


def _warning(code: str, message: str, field_name: str | None = None) -> ValidationIssue:
    return ValidationIssue(code, message, Severity.WARNING, field_name)


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Built-in rules (apply to every record)
# --------------------------------------------------------------------------

REQUIRED_STRING_FIELDS = ("document_id", "document_type", "category", "file_name", "status")


def check_required_fields(raw: dict[str, Any], ctx: ValidationContext) -> Iterable[ValidationIssue]:
    for name in REQUIRED_STRING_FIELDS:
        if name not in raw or raw[name] is None:
            yield _error("MISSING_FIELD", f"'{name}' is required", name)
        elif not _is_non_empty_str(raw[name]):
            yield _error("INVALID_TYPE", f"'{name}' must be a non-empty string", name)


def check_duplicate_id(raw: dict[str, Any], ctx: ValidationContext) -> Iterable[ValidationIssue]:
    doc_id = raw.get("document_id")
    if not _is_non_empty_str(doc_id):
        return
    if doc_id in ctx.seen_document_ids:
        yield _warning("DUPLICATE_ID", f"document_id '{doc_id}' appears more than once", "document_id")
    else:
        ctx.seen_document_ids.add(doc_id)


def check_document_type(raw: dict[str, Any], ctx: ValidationContext) -> Iterable[ValidationIssue]:
    value = raw.get("document_type")
    if _is_non_empty_str(value) and value not in DocumentType.values():
        yield _error(
            "UNKNOWN_DOCUMENT_TYPE",
            f"'{value}' is not one of {', '.join(DocumentType.values())}",
            "document_type",
        )


# Always run, before any business rule; together they guarantee that a record
# with no errors can be turned into a DocumentRecord.
STRUCTURAL_RULES: tuple[Rule, ...] = (
    check_required_fields,
    check_document_type,
)

# Default, replaceable rules.
BUSINESS_RULES: tuple[Rule, ...] = (
    check_duplicate_id,
)

# Every built-in rule. Kept for backward compatibility: passing it as ``rules``
# is equivalent to the default, since structural rules are never run twice.
COMMON_RULES: tuple[Rule, ...] = STRUCTURAL_RULES + BUSINESS_RULES


class Validator:
    """Runs the mandatory structural rules, then the configurable business rules."""

    def __init__(
        self,
        rules: Iterable[Rule] = BUSINESS_RULES,
    ) -> None:
        self.rules: list[Rule] = []
        for rule in rules:
            self.add_rule(rule)

    def add_rule(self, rule: Rule) -> None:
        """Add a business rule. Structural rules already run and are ignored here."""
        if rule not in STRUCTURAL_RULES:
            self.rules.append(rule)

    @property
    def all_rules(self) -> list[Rule]:
        """The rules in the order they run: structural first, then business."""
        return [*STRUCTURAL_RULES, *self.rules]


    def validate(self, raw: Any, index: int, ctx: ValidationContext) -> ValidationResult:
        if not isinstance(raw, dict):
            return ValidationResult(
                index=index,
                document_id=None,
                document_type=None,
                document_category=None,
                document_status=None,
                issues=[_error("NOT_AN_OBJECT", f"record must be a JSON object, got {type(raw).__name__}")],
            )
        
        doc_id = raw.get("document_id") if isinstance(raw.get("document_id"), str) else None
        doc_type = raw.get("document_type") if isinstance(raw.get("document_type"), str) else None
        doc_category = raw.get("category") if isinstance(raw.get("category"), str) else None
        doc_status = raw.get("status") if isinstance(raw.get("status"), str) else None
        result = ValidationResult(index=index, document_id=doc_id, document_type=doc_type, document_category=doc_category, document_status=doc_status)

        for rule in self.all_rules:
            result.issues.extend(rule(raw, ctx))

        if result.is_valid:
            result.record = DocumentRecord.from_dict(raw)
        return result

    def validate_all(self, records: Iterable[Any], ctx: ValidationContext | None = None) -> list[ValidationResult]:
        ctx = ctx or ValidationContext()
        return [self.validate(raw, i, ctx) for i, raw in enumerate(records)]
