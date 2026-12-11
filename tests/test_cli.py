import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.cli import EXIT_INVALID_RECORDS, EXIT_LOAD_ERROR, EXIT_OK, build_parser, main

from .helpers import make_raw


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class BuildParserTests(unittest.TestCase):
    def test_defaults(self):
        args = build_parser().parse_args(["in.json"])
        self.assertEqual(args.input, Path("in.json"))
        self.assertEqual(args.format, "text")
        self.assertIsNone(args.output)
        self.assertFalse(args.no_records)

    def test_rejects_unknown_format(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build_parser().parse_args(["in.json", "--format", "xml"])


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.valid = self.dir / "valid.json"
        self.valid.write_text(json.dumps([make_raw()]), encoding="utf-8")
        self.invalid = self.dir / "invalid.json"
        self.invalid.write_text(json.dumps([make_raw(), make_raw(document_id="B", document_type="X")]),
                                encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_valid_exits_ok(self):
        code, out, _ = run([str(self.valid)])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Document Processing Summary", out)

    def test_invalid_records_exit_code(self):
        code, out, _ = run([str(self.invalid)])
        self.assertEqual(code, EXIT_INVALID_RECORDS)
        self.assertIn("[INVALID] #1 B", out)

    def test_load_error_exit_code(self):
        code, out, err = run([str(self.dir / "missing.json")])
        self.assertEqual(code, EXIT_LOAD_ERROR)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("error: File not found"))

    def test_json_format(self):
        code, out, _ = run([str(self.invalid), "--format", "json"])
        data = json.loads(out)
        self.assertEqual(code, EXIT_INVALID_RECORDS)
        self.assertEqual(data["total_records"], 2)
        self.assertEqual(data["invalid_records"], 1)
        self.assertEqual(len(data["records"]), 1)

    def test_json_no_records(self):
        _, out, _ = run([str(self.invalid), "--format", "json", "--no-records"])
        self.assertNotIn("records", json.loads(out))

    def test_text_no_records(self):
        _, out, _ = run([str(self.invalid), "--no-records"])
        self.assertNotIn("Record issues", out)

    def test_output_file(self):
        target = self.dir / "summary.json"
        code, out, err = run([str(self.valid), "--format", "json", "--output", str(target)])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(out, "")
        self.assertIn(f"Summary written to {target}", err)
        text = target.read_text(encoding="utf-8")
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text)["valid_records"], 1)


if __name__ == "__main__":
    unittest.main()
