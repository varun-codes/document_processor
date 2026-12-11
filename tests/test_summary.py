import json
import unittest

from src.summary import UNKNOWN_TYPE, ProcessingSummary, TypeBreakdown
from src.validator import Validator

from .helpers import REMOVE, make_raw


def summarise(records, source="test.json", duration=0.0):
    return ProcessingSummary.from_results(Validator().validate_all(records), source, duration)


class TypeBreakdownTests(unittest.TestCase):
    def test_to_dict(self):
        self.assertEqual(TypeBreakdown(3, 2, 1).to_dict(), {"total": 3, "valid": 2, "invalid": 1})


class FromResultsTests(unittest.TestCase):
    def test_empty(self):
        summary = summarise([])
        self.assertEqual(summary.total_records, 0)
        self.assertEqual(summary.success_rate, 0.0)
        self.assertEqual(summary.by_document_type, {})

    def test_counts(self):
        summary = summarise([
            make_raw(document_id="A"),
            make_raw(document_id="A"),                      # duplicate -> warning, still valid
            make_raw(document_id="B", document_type="X"),   # unknown type -> invalid
            make_raw(document_id="C", status=REMOVE),      # missing status -> invalid
            "not a record",                                 # -> invalid
        ])
        self.assertEqual(summary.total_records, 5)
        self.assertEqual(summary.valid_records, 2)
        self.assertEqual(summary.invalid_records, 3)
        self.assertEqual(summary.records_with_warnings, 1)
        self.assertAlmostEqual(summary.success_rate, 0.4)
        self.assertEqual(
            dict(summary.error_counts),
            {"UNKNOWN_DOCUMENT_TYPE": 1, "MISSING_FIELD": 1, "NOT_AN_OBJECT": 1},
        )
        self.assertEqual(dict(summary.warning_counts), {"DUPLICATE_ID": 1})
        self.assertEqual(len(summary.results), 5)

    def test_breakdowns(self):
        summary = summarise([
            make_raw(document_id="A"),
            make_raw(document_id="B", document_type="LOAN_APPLICATION", category="LENDING", status="PENDING"),
            make_raw(document_id="C", document_type="X"),
            42,
        ])
        by_type = {k: v.to_dict() for k, v in summary.by_document_type.items()}
        self.assertEqual(by_type, {
            "BANK_STATEMENT": {"total": 1, "valid": 1, "invalid": 0},
            "LOAN_APPLICATION": {"total": 1, "valid": 1, "invalid": 0},
            "X": {"total": 1, "valid": 0, "invalid": 1},
            UNKNOWN_TYPE: {"total": 1, "valid": 0, "invalid": 1},
        })
        by_category = {k: v.to_dict() for k, v in summary.by_document_category.items()}
        self.assertEqual(by_category, {
            "FINANCIAL": {"total": 2, "valid": 1, "invalid": 1},
            "LENDING": {"total": 1, "valid": 1, "invalid": 0},
            UNKNOWN_TYPE: {"total": 1, "valid": 0, "invalid": 1},
        })
        by_status = {k: v.to_dict() for k, v in summary.by_document_status.items()}
        self.assertEqual(by_status, {
            "PROCESSED": {"total": 2, "valid": 1, "invalid": 1},
            "PENDING": {"total": 1, "valid": 1, "invalid": 0},
            UNKNOWN_TYPE: {"total": 1, "valid": 0, "invalid": 1},
        })

    def test_keeps_source_and_duration(self):
        summary = summarise([], source="in.json", duration=1.5)
        self.assertEqual(summary.source, "in.json")
        self.assertEqual(summary.duration_seconds, 1.5)


class ToDictTests(unittest.TestCase):
    def setUp(self):
        self.summary = summarise(
            [make_raw(document_id="A"), make_raw(document_id="A"), make_raw(document_id="B", document_type="X")],
            duration=0.123456,
        )

    def test_fields(self):
        data = self.summary.to_dict()
        self.assertEqual(data["source"], "test.json")
        self.assertEqual(data["total_records"], 3)
        self.assertEqual(data["valid_records"], 2)
        self.assertEqual(data["invalid_records"], 1)
        self.assertEqual(data["records_with_warnings"], 1)
        self.assertEqual(data["success_rate"], 0.6667)
        self.assertEqual(data["duration_seconds"], 0.1235)
        self.assertEqual(data["error_counts"], {"UNKNOWN_DOCUMENT_TYPE": 1})
        self.assertEqual(data["warning_counts"], {"DUPLICATE_ID": 1})

    def test_breakdowns_are_included(self):
        data = self.summary.to_dict()
        self.assertEqual(data["by_document_type"], {
            "BANK_STATEMENT": {"total": 2, "valid": 2, "invalid": 0},
            "X": {"total": 1, "valid": 0, "invalid": 1},
        })
        self.assertEqual(data["by_document_category"], {"FINANCIAL": {"total": 3, "valid": 2, "invalid": 1}})
        self.assertEqual(data["by_document_status"], {"PROCESSED": {"total": 3, "valid": 2, "invalid": 1}})

    def test_records_only_include_flagged_results(self):
        records = self.summary.to_dict()["records"]
        self.assertEqual([r["index"] for r in records], [1, 2])

    def test_exclude_records(self):
        self.assertNotIn("records", self.summary.to_dict(include_records=False))

    def test_is_json_serialisable(self):
        json.dumps(self.summary.to_dict())


class ToTextTests(unittest.TestCase):
    def setUp(self):
        self.summary = summarise([
            make_raw(document_id="A"),
            make_raw(document_id="A"),
            make_raw(document_id="B", document_type="X"),
            "junk",
        ])

    def test_header_and_totals(self):
        text = self.summary.to_text()
        self.assertTrue(text.startswith("Document Processing Summary"))
        self.assertIn("Source:                 test.json", text)
        self.assertIn("Total records:          4", text)
        self.assertIn("Valid:                  2", text)
        self.assertIn("Invalid:                2", text)
        self.assertIn("Success rate:           50.0%", text)

    def test_sections(self):
        text = self.summary.to_text()
        for heading in ("By document type", "By document category", "By document status",
                        "Errors by code", "Warnings by code", "Record issues"):
            self.assertIn(heading, text)

    def test_breakdown_rows(self):
        text = self.summary.to_text()
        self.assertIn(f"{'BANK_STATEMENT':<24}{2:>8}{2:>8}{0:>9}", text)
        self.assertIn(f"{UNKNOWN_TYPE:<24}{1:>8}{0:>8}{1:>9}", text)

    def test_record_issue_lines(self):
        text = self.summary.to_text()
        self.assertIn("[WARN] #1 A", text)
        self.assertIn("[INVALID] #2 B", text)
        self.assertIn("[INVALID] #3 <no id>", text)
        self.assertIn("warning DUPLICATE_ID:", text)

    def test_hide_records(self):
        text = self.summary.to_text(show_records=False)
        self.assertNotIn("Record issues", text)
        self.assertIn("Errors by code", text)

    def test_clean_batch_omits_issue_sections(self):
        text = summarise([make_raw()]).to_text()
        self.assertNotIn("Errors by code", text)
        self.assertNotIn("Warnings by code", text)
        self.assertNotIn("Record issues", text)


if __name__ == "__main__":
    unittest.main()
