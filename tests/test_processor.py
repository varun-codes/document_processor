import json
import tempfile
import unittest
from pathlib import Path

from src.processor import ProcessorError, load_records, parse_records, process_file, process_records
from src.summary import ProcessingSummary
from src.validator import ValidationContext, Validator

from .helpers import make_raw

SAMPLE_FILE = Path(__file__).resolve().parent.parent / "sample_data" / "documents.json"


class ParseRecordsTests(unittest.TestCase):
    def test_top_level_array(self):
        self.assertEqual(parse_records('[{"a": 1}, 2]'), [{"a": 1}, 2])

    def test_documents_key(self):
        self.assertEqual(parse_records('{"documents": [{"a": 1}], "meta": {}}'), [{"a": 1}])

    def test_empty_array(self):
        self.assertEqual(parse_records("[]"), [])

    def test_invalid_json_reports_source_and_position(self):
        with self.assertRaises(ProcessorError) as cm:
            parse_records('[{"a": }]', source="bad.json")
        message = str(cm.exception)
        self.assertIn("Invalid JSON in bad.json", message)
        self.assertIn("line 1", message)
        self.assertIsInstance(cm.exception.__cause__, json.JSONDecodeError)

    def test_unsupported_shapes(self):
        for text in ('{"items": []}', '{"documents": {}}', '"string"', "42", "null"):
            with self.subTest(text=text):
                with self.assertRaises(ProcessorError) as cm:
                    parse_records(text, source="x.json")
                self.assertIn("x.json", str(cm.exception))


class LoadRecordsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_file(self):
        path = self.dir / "docs.json"
        path.write_text(json.dumps([make_raw()]), encoding="utf-8")
        self.assertEqual(load_records(path), [make_raw()])

    def test_accepts_str_path(self):
        path = self.dir / "docs.json"
        path.write_text("[]", encoding="utf-8")
        self.assertEqual(load_records(str(path)), [])

    def test_missing_file(self):
        with self.assertRaises(ProcessorError) as cm:
            load_records(self.dir / "nope.json")
        self.assertIn("File not found", str(cm.exception))

    def test_directory_is_an_os_error(self):
        with self.assertRaises(ProcessorError) as cm:
            load_records(self.dir)
        self.assertIn("Could not read", str(cm.exception))

    def test_invalid_json_names_file(self):
        path = self.dir / "broken.json"
        path.write_text("{", encoding="utf-8")
        with self.assertRaises(ProcessorError) as cm:
            load_records(path)
        self.assertIn(str(path), str(cm.exception))


class ProcessRecordsTests(unittest.TestCase):
    def test_returns_summary(self):
        summary = process_records([make_raw(), "bad"], source="mem")
        self.assertIsInstance(summary, ProcessingSummary)
        self.assertEqual(summary.source, "mem")
        self.assertEqual(summary.total_records, 2)
        self.assertEqual(summary.valid_records, 1)
        self.assertGreaterEqual(summary.duration_seconds, 0.0)

    def test_default_source(self):
        self.assertEqual(process_records([]).source, "<memory>")

    def test_uses_given_validator(self):
        summary = process_records(["bad"], validator=Validator(rules=[]))
        # NOT_AN_OBJECT is built into validate(), not a rule, so it still fires.
        self.assertEqual(summary.invalid_records, 1)
        summary = process_records([{}], validator=Validator(rules=[]))
        self.assertEqual(dict(summary.error_counts), {"MISSING_FIELD": 5})  # structural rules kept
        summary = process_records([make_raw(), make_raw()], validator=Validator(rules=[]))
        self.assertEqual(summary.valid_records, 2)
        self.assertEqual(dict(summary.warning_counts), {})  # duplicate rule not installed

    def test_uses_given_context(self):
        ctx = ValidationContext(seen_document_ids={"DOC001"})
        summary = process_records([make_raw()], context=ctx)
        self.assertEqual(dict(summary.warning_counts), {"DUPLICATE_ID": 1})


class ProcessFileTests(unittest.TestCase):
    def test_sample_data(self):
        summary = process_file(SAMPLE_FILE)
        self.assertEqual(summary.source, str(SAMPLE_FILE))
        self.assertEqual(summary.total_records, 3)
        self.assertEqual(summary.valid_records, 3)
        self.assertEqual(summary.invalid_records, 0)
        self.assertEqual(dict(summary.warning_counts), {"DUPLICATE_ID": 1})

    def test_missing_file_raises(self):
        with self.assertRaises(ProcessorError):
            process_file("/definitely/not/here.json")


if __name__ == "__main__":
    unittest.main()
