import unittest

from src.models import DocumentType, Severity, ValidationIssue
from src.validator import (
    BUSINESS_RULES,
    COMMON_RULES,
    STRUCTURAL_RULES,
    ValidationContext,
    Validator,
    check_document_type,
    check_duplicate_id,
    check_required_fields,
)

from .helpers import REMOVE, make_raw


def codes(issues):
    return [i.code for i in issues]


class CheckRequiredFieldsTests(unittest.TestCase):
    def setUp(self):
        self.ctx = ValidationContext()

    def test_valid_record_has_no_issues(self):
        self.assertEqual(list(check_required_fields(make_raw(), self.ctx)), [])

    def test_each_missing_field_is_reported(self):
        for name in ("document_id", "document_type", "category", "file_name", "status"):
            with self.subTest(field=name):
                issues = list(check_required_fields(make_raw(**{name: REMOVE}), self.ctx))
                self.assertEqual(codes(issues), ["MISSING_FIELD"])
                self.assertEqual(issues[0].field, name)
                self.assertIs(issues[0].severity, Severity.ERROR)

    def test_none_counts_as_missing(self):
        issues = list(check_required_fields(make_raw(status=None), self.ctx))
        self.assertEqual(codes(issues), ["MISSING_FIELD"])

    def test_non_string_empty_and_blank_values_are_invalid_type(self):
        for value in (123, "", "   ", ["a"], True):
            with self.subTest(value=value):
                issues = list(check_required_fields(make_raw(category=value), self.ctx))
                self.assertEqual(codes(issues), ["INVALID_TYPE"])
                self.assertEqual(issues[0].field, "category")

    def test_reports_every_bad_field(self):
        raw = {"document_id": 1}
        issues = list(check_required_fields(raw, self.ctx))
        self.assertEqual(
            codes(issues),
            ["INVALID_TYPE", "MISSING_FIELD", "MISSING_FIELD", "MISSING_FIELD", "MISSING_FIELD"],
        )


class CheckDuplicateIdTests(unittest.TestCase):
    def test_first_occurrence_is_recorded(self):
        ctx = ValidationContext()
        self.assertEqual(list(check_duplicate_id(make_raw(), ctx)), [])
        self.assertEqual(ctx.seen_document_ids, {"DOC001"})

    def test_repeat_is_a_warning(self):
        ctx = ValidationContext()
        list(check_duplicate_id(make_raw(), ctx))
        issues = list(check_duplicate_id(make_raw(), ctx))
        self.assertEqual(codes(issues), ["DUPLICATE_ID"])
        self.assertIs(issues[0].severity, Severity.WARNING)
        self.assertEqual(issues[0].field, "document_id")

    def test_missing_or_invalid_id_is_skipped(self):
        ctx = ValidationContext()
        for value in (REMOVE, None, "", "  ", 42):
            with self.subTest(value=value):
                self.assertEqual(list(check_duplicate_id(make_raw(document_id=value), ctx)), [])
        self.assertEqual(ctx.seen_document_ids, set())


class CheckDocumentTypeTests(unittest.TestCase):
    def setUp(self):
        self.ctx = ValidationContext()

    def test_every_known_type_passes(self):
        for doc_type in DocumentType.values():
            with self.subTest(doc_type=doc_type):
                self.assertEqual(list(check_document_type(make_raw(document_type=doc_type), self.ctx)), [])

    def test_unknown_type_is_an_error(self):
        issues = list(check_document_type(make_raw(document_type="PAYSLIP"), self.ctx))
        self.assertEqual(codes(issues), ["UNKNOWN_DOCUMENT_TYPE"])
        self.assertIs(issues[0].severity, Severity.ERROR)
        self.assertIn("PAYSLIP", issues[0].message)

    def test_type_is_case_sensitive(self):
        issues = list(check_document_type(make_raw(document_type="bank_statement"), self.ctx))
        self.assertEqual(codes(issues), ["UNKNOWN_DOCUMENT_TYPE"])

    def test_missing_or_non_string_type_is_left_to_required_fields(self):
        for value in (REMOVE, None, "", 7):
            with self.subTest(value=value):
                self.assertEqual(list(check_document_type(make_raw(document_type=value), self.ctx)), [])


class ValidatorTests(unittest.TestCase):
    def test_defaults_to_business_rules(self):
        self.assertEqual(Validator().rules, list(BUSINESS_RULES))

    def test_structural_rules_always_run_first(self):
        custom = lambda raw, ctx: []  # noqa: E731
        validator = Validator(rules=[custom])
        self.assertEqual(validator.all_rules, [*STRUCTURAL_RULES, custom])

    def test_rules_list_is_a_copy(self):
        validator = Validator()
        validator.add_rule(lambda raw, ctx: [])
        self.assertEqual(len(BUSINESS_RULES), 1)
        self.assertEqual(len(Validator().rules), 1)

    def test_structural_rules_are_not_duplicated(self):
        validator = Validator(rules=COMMON_RULES)
        validator.add_rule(check_required_fields)
        self.assertEqual(validator.rules, list(BUSINESS_RULES))
        result = validator.validate(make_raw(status=REMOVE), 0, ValidationContext())
        self.assertEqual(codes(result.issues), ["MISSING_FIELD"])

    def test_valid_record_builds_document_record(self):
        result = Validator().validate(make_raw(), 3, ValidationContext())
        self.assertTrue(result.is_valid)
        self.assertEqual(result.index, 3)
        self.assertEqual(result.issues, [])
        self.assertIsNotNone(result.record)
        self.assertIs(result.record.document_type, DocumentType.BANK_STATEMENT)

    def test_invalid_record_has_no_document_record(self):
        result = Validator().validate(make_raw(document_type="PAYSLIP"), 0, ValidationContext())
        self.assertFalse(result.is_valid)
        self.assertIsNone(result.record)
        self.assertEqual(result.document_type, "PAYSLIP")

    def test_non_dict_record(self):
        for raw in ("text", 5, None, ["a"]):
            with self.subTest(raw=raw):
                result = Validator().validate(raw, 1, ValidationContext())
                self.assertFalse(result.is_valid)
                self.assertEqual(codes(result.issues), ["NOT_AN_OBJECT"])
                self.assertIn(type(raw).__name__, result.issues[0].message)
                self.assertIsNone(result.document_id)
                self.assertIsNone(result.record)

    def test_non_string_metadata_is_recorded_as_none(self):
        raw = make_raw(document_id=1, document_type=2, category=3, status=4)
        result = Validator().validate(raw, 0, ValidationContext())
        self.assertIsNone(result.document_id)
        self.assertIsNone(result.document_type)
        self.assertIsNone(result.document_category)
        self.assertIsNone(result.document_status)

    def test_add_rule_runs_custom_rule(self):
        def no_tmp_files(raw, ctx):
            if raw.get("file_name", "").endswith(".tmp"):
                yield ValidationIssue("TMP_FILE", "temporary file", field="file_name")

        validator = Validator()
        validator.add_rule(no_tmp_files)
        result = validator.validate(make_raw(file_name="x.tmp"), 0, ValidationContext())
        self.assertEqual(codes(result.issues), ["TMP_FILE"])
        self.assertFalse(result.is_valid)

    def test_custom_rules_replace_business_defaults(self):
        validator = Validator(rules=[])
        results = validator.validate_all([make_raw(), make_raw()])
        self.assertEqual([r.issues for r in results], [[], []])  # no duplicate check
        self.assertTrue(all(r.record is not None for r in results))

    def test_empty_rules_still_enforce_required_fields(self):
        # Regression: used to raise KeyError in DocumentRecord.from_dict.
        result = Validator(rules=[]).validate({}, 0, ValidationContext())
        self.assertFalse(result.is_valid)
        self.assertIsNone(result.record)
        self.assertEqual(codes(result.issues), ["MISSING_FIELD"] * 5)

    def test_empty_rules_still_enforce_document_type(self):
        # Regression: used to raise ValueError in DocumentType(...).
        result = Validator(rules=[]).validate(make_raw(document_type="PAYSLIP"), 0, ValidationContext())
        self.assertFalse(result.is_valid)
        self.assertIsNone(result.record)
        self.assertEqual(codes(result.issues), ["UNKNOWN_DOCUMENT_TYPE"])

    def test_custom_rule_errors_block_record(self):
        def always_fail(raw, ctx):
            yield ValidationIssue("NOPE", "rejected")

        result = Validator(rules=[always_fail]).validate(make_raw(), 0, ValidationContext())
        self.assertEqual(codes(result.issues), ["NOPE"])
        self.assertIsNone(result.record)

    def test_validate_all_indexes_and_shares_context(self):
        records = [make_raw(), make_raw(), "bad"]
        results = Validator().validate_all(records)
        self.assertEqual([r.index for r in results], [0, 1, 2])
        self.assertTrue(results[0].is_valid)
        self.assertEqual(codes(results[1].issues), ["DUPLICATE_ID"])
        self.assertTrue(results[1].is_valid)
        self.assertFalse(results[2].is_valid)

    def test_validate_all_uses_given_context(self):
        ctx = ValidationContext(seen_document_ids={"DOC001"})
        results = Validator().validate_all([make_raw()], ctx)
        self.assertEqual(codes(results[0].issues), ["DUPLICATE_ID"])

    def test_validate_all_fresh_context_per_call(self):
        validator = Validator()
        validator.validate_all([make_raw()])
        results = validator.validate_all([make_raw()])
        self.assertEqual(results[0].issues, [])

    def test_validate_all_empty(self):
        self.assertEqual(Validator().validate_all([]), [])


if __name__ == "__main__":
    unittest.main()
