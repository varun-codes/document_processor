"""Aggregating validation results into a processing summary."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

from .models import ValidationResult

UNKNOWN_TYPE = "unknown"


@dataclass
class TypeBreakdown:
    total: int = 0
    valid: int = 0
    invalid: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "total": self.total,
            "valid": self.valid,
            "invalid": self.invalid,
        }


@dataclass
class ProcessingSummary:
    source: str
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    records_with_warnings: int = 0
    by_document_type: dict[str, TypeBreakdown] = field(default_factory=dict)
    by_document_category: dict[str, TypeBreakdown] = field(default_factory=dict)
    by_document_status: dict[str, TypeBreakdown] = field(default_factory=dict)
    error_counts: Counter = field(default_factory=Counter)
    warning_counts: Counter = field(default_factory=Counter)
    duration_seconds: float = 0.0
    results: list[ValidationResult] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        return self.valid_records / self.total_records if self.total_records else 0.0

    @classmethod
    def from_results(
        cls, results: Iterable[ValidationResult], source: str, duration_seconds: float = 0.0
    ) -> "ProcessingSummary":
        summary = cls(source=source, duration_seconds=duration_seconds)
        for result in results:
            summary.results.append(result)
            summary.total_records += 1

            type_key = result.document_type or UNKNOWN_TYPE
            breakdown = summary.by_document_type.setdefault(type_key, TypeBreakdown())
            breakdown.total += 1

            result_category = result.document_category or UNKNOWN_TYPE
            category_breakdown = summary.by_document_category.setdefault(result_category, TypeBreakdown())
            category_breakdown.total += 1

            status_key = result.document_status or UNKNOWN_TYPE
            status_breakdown = summary.by_document_status.setdefault(status_key, TypeBreakdown())
            status_breakdown.total += 1

            if result.is_valid:
                summary.valid_records += 1
                breakdown.valid += 1
                category_breakdown.valid += 1
                status_breakdown.valid += 1
                
            else:
                summary.invalid_records += 1
                breakdown.invalid += 1
                category_breakdown.invalid += 1
                status_breakdown.invalid += 1

            if result.warnings:
                summary.records_with_warnings += 1
            summary.error_counts.update(i.code for i in result.errors)
            summary.warning_counts.update(i.code for i in result.warnings)
        return summary

    def to_dict(self, include_records: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {
            "source": self.source,
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "records_with_warnings": self.records_with_warnings,
            "success_rate": round(self.success_rate, 4),
            "duration_seconds": round(self.duration_seconds, 4),
            "error_counts": dict(self.error_counts.most_common()),
            "warning_counts": dict(self.warning_counts.most_common()),
            "by_document_type": {k: v.to_dict() for k, v in self.by_document_type.items()},
            "by_document_category": {k: v.to_dict() for k, v in self.by_document_category.items()},
            "by_document_status": {k: v.to_dict() for k, v in self.by_document_status.items()},
        }
        if include_records:
            data["records"] = [r.to_dict() for r in self.results if r.issues]
        return data

    def to_text(self, show_records: bool = True) -> str:
        lines = [
            "Document Processing Summary",
            "=" * 60,
            f"Source:                 {self.source}",
            f"Total records:          {self.total_records}",
            f"Valid:                  {self.valid_records}",
            f"Invalid:                {self.invalid_records}",
            f"With warnings:          {self.records_with_warnings}",
            f"Success rate:           {self.success_rate:.1%}",
            f"Duration:               {self.duration_seconds * 1000:.1f} ms",
            "",
            "By document type",
            "-" * 60,
            f"{'type':<24}{'total':>8}{'valid':>8}{'invalid':>9}",
        ]
        for name, b in sorted(self.by_document_type.items()):
            lines.append(f"{name:<24}{b.total:>8}{b.valid:>8}{b.invalid:>9}")

        lines.extend([
            "",
            "By document category",
            "-" * 60,
            f"{'category':<24}{'total':>8}{'valid':>8}{'invalid':>9}",
        ])
        for name, b in sorted(self.by_document_category.items()):
            lines.append(f"{name:<24}{b.total:>8}{b.valid:>8}{b.invalid:>9}")

        lines.extend([
            "",
            "By document status",
            "-" * 60,
            f"{'status':<24}{'total':>8}{'valid':>8}{'invalid':>9}",
        ])
        for name, b in sorted(self.by_document_status.items()):
            lines.append(f"{name:<24}{b.total:>8}{b.valid:>8}{b.invalid:>9}")

        for title, counts in (("Errors", self.error_counts), ("Warnings", self.warning_counts)):
            if counts:
                lines += ["", f"{title} by code", "-" * 60]
                lines += [f"{code:<36}{count:>6}" for code, count in counts.most_common()]

        if show_records:
            flagged = [r for r in self.results if r.issues]
            if flagged:
                lines += ["", "Record issues", "-" * 60]
                for r in flagged:
                    status = "INVALID" if not r.is_valid else "WARN"
                    label = r.document_id or "<no id>"
                    lines.append(f"[{status}] #{r.index} {label}")
                    for issue in r.issues:
                        lines.append(f"    {issue.severity.value:<8}{issue.code}: {issue.message}")
        return "\n".join(lines)
