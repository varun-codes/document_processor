import unittest

from src.models import DocumentRecord, DocumentType, Severity, ValidationIssue, ValidationResult

from .helpers import make_raw


class DocumentTypeTests(unittest.TestCase):
    def test_values_lists_every_member(self):
        self.assertEqual(
            DocumentType.values(),
            ["LOAN_APPLICATION", "BANK_STATEMENT", "IDENTITY_DOCUMENT", "SUPPORTING_EVIDENCE"],
        )

    def test_is_a_str_enum(self):
        self.assertEqual(DocumentType.BANK_STATEMENT, "BANK_STATEMENT")


class ValidationIssueTests(unittest.TestCase):
    def test_defaults_to_error_without_field(self):
        issue = ValidationIssue("CODE", "msg")
        self.assertIs(issue.severity, Severity.ERROR)
        self.assertIsNone(issue.field)

    def test_to_dict_serialises_severity_value(self):
        issue = ValidationIssue("DUP", "dup id", Severity.WARNING, "document_id")
        self.assertEqual(
            issue.to_dict(),
            {"code": "DUP", "message": "dup id", "severity": "warning", "field": "document_id"},
        )

    def test_is_frozen(self):
        issue = ValidationIssue("CODE", "msg")
        with self.assertRaises(Exception):
            issue.code = "OTHER"  # type: ignore[misc]


class DocumentRecordTests(unittest.TestCase):
    def test_from_dict_converts_type_to_enum(self):
        record = DocumentRecord.from_dict(make_raw())
        self.assertEqual(record.document_id, "DOC001")
        self.assertIs(record.document_type, DocumentType.BANK_STATEMENT)
        self.assertEqual(record.category, "FINANCIAL")
        self.assertEqual(record.file_name, "statement_001.pdf")
        self.assertEqual(record.status, "PROCESSED")

    def test_from_dict_ignores_extra_keys(self):
        record = DocumentRecord.from_dict(make_raw(extra="ignored"))
        self.assertFalse(hasattr(record, "extra"))

    def test_from_dict_rejects_unknown_type(self):
        with self.assertRaises(ValueError):
            DocumentRecord.from_dict(make_raw(document_type="NOPE"))


def _result(*issues):
    return ValidationResult(
        index=0,
        document_id="DOC001",
        document_type="BANK_STATEMENT",
        document_category="FINANCIAL",
        document_status="PROCESSED",
        issues=list(issues),
    )


class ValidationResultTests(unittest.TestCase):
    def test_no_issues_is_valid(self):
        result = _result()
        self.assertTrue(result.is_valid)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.warnings, [])

    def test_warnings_only_is_still_valid(self):
        warning = ValidationIssue("W", "w", Severity.WARNING)
        result = _result(warning)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.warnings, [warning])

    def test_any_error_makes_it_invalid(self):
        error = ValidationIssue("E", "e")
        warning = ValidationIssue("W", "w", Severity.WARNING)
        result = _result(error, warning)
        self.assertFalse(result.is_valid)
        self.assertEqual(result.errors, [error])
        self.assertEqual(result.warnings, [warning])

    def test_to_dict(self):
        result = _result(ValidationIssue("E", "e", field="status"))
        self.assertEqual(
            result.to_dict(),
            {
                "index": 0,
                "document_id": "DOC001",
                "document_type": "BANK_STATEMENT",
                "document_category": "FINANCIAL",
                "document_status": "PROCESSED",
                "is_valid": False,
                "issues": [{"code": "E", "message": "e", "severity": "error", "field": "status"}],
            },
        )


if __name__ == "__main__":
    unittest.main()
