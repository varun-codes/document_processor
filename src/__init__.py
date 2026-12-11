"""Document metadata validation and processing summaries."""

from .models import DocumentRecord, DocumentType, Severity, ValidationIssue, ValidationResult
from .processor import ProcessorError, load_records, parse_records, process_file, process_records
from .summary import ProcessingSummary
from .validator import ValidationContext, Validator

__all__ = [
    "DocumentRecord",
    "DocumentType",
    "ProcessorError",
    "ProcessingSummary",
    "Severity",
    "ValidationContext",
    "ValidationIssue",
    "ValidationResult",
    "Validator",
    "load_records",
    "parse_records",
    "process_file",
    "process_records",
]

__version__ = "0.1.0"
