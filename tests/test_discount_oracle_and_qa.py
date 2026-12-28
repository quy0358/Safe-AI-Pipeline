"""Tests for Step 7 (Discount Test Oracle boundaries + QA/QC Gate Syntax/Logic & Accept/Fix/Reject)."""
import datetime
import unittest
from decimal import Decimal

from src.models import ValidationResult
from src.qa import QAGate, calculate_discount, get_discount_test_cases
from src.runner.model_runner import BUGGY_LOGIC_DISCOUNT_CODE, PERFECT_DISCOUNT_CODE


class TestDiscountOracleAndQAGate(unittest.TestCase):
    def setUp(self) -> None:
        self.qa = QAGate()

    def test_discount_oracle_all_mandatory_boundaries(self) -> None:
        # Explicit boundary assertions required by Slide 1 & Slide 5
        self.assertEqual(calculate_discount(999_999, "15/06"), 0)
        self.assertEqual(calculate_discount(999_999, "01/01"), 0)  # Holiday does NOT apply < 1tr
        self.assertEqual(calculate_discount(1_000_000, "15/06"), 50_000)
        self.assertEqual(calculate_discount(1_000_000, "30/04"), 100_000)
        self.assertEqual(calculate_discount(4_999_999, "15/06"), 249_999)  # Round down (floor)
        self.assertEqual(calculate_discount(5_000_000, "15/06"), 500_000)
        self.assertEqual(calculate_discount(5_000_000, "01/05"), 750_000)
        self.assertEqual(calculate_discount(10_000_000, "15/06"), 1_500_000)
        self.assertEqual(calculate_discount(10_000_000, "02/09"), 1_800_000)  # Cap 18%
        self.assertEqual(calculate_discount(10_000_001, datetime.date(2026, 9, 2)), 1_800_000)
        self.assertEqual(calculate_discount(Decimal("10000000"), "01/01"), 1_800_000)

        with self.assertRaises(ValueError):
            calculate_discount(-1, "15/06")
        with self.assertRaises(ValueError):
            calculate_discount(-100_000, "01/01")
        with self.assertRaises(TypeError):
            calculate_discount(True, "15/06")
        with self.assertRaises(ValueError):
            calculate_discount(float("nan"), "15/06")

    def test_oracle_matches_full_case_matrix(self) -> None:
        for cid, _, amt, dt, expected in get_discount_test_cases():
            if expected[0] == "OK":
                self.assertEqual(calculate_discount(amt, dt), expected[1], msg=cid)
            else:
                with self.assertRaises(ValueError, msg=cid):
                    calculate_discount(amt, dt)

    def test_qa_gate_accepts_perfect_code(self) -> None:
        val = ValidationResult(valid=True, parsed_json={"code": PERFECT_DISCOUNT_CODE})
        res = self.qa.evaluate("generate", val)
        self.assertEqual(res.error_category, "NONE")
        self.assertEqual(res.decision, "ACCEPT")
        self.assertEqual(res.logic_tests_passed, res.logic_tests_total)

    def test_qa_gate_catches_logic_bug_and_marks_fix(self) -> None:
        val = ValidationResult(valid=True, parsed_json={"code": BUGGY_LOGIC_DISCOUNT_CODE})
        res = self.qa.evaluate("generate", val)
        self.assertTrue(res.syntax_ok)
        self.assertEqual(res.error_category, "LOGIC")
        self.assertEqual(res.decision, "FIX")
        # Must catch <1tr holiday bug (D05) and 18% cap bug (D12, D13)
        self.assertIn("D05", res.failed_cases)
        self.assertIn("D12", res.failed_cases)
        self.assertIn("D13", res.failed_cases)

    def test_qa_gate_catches_python_syntax_error(self) -> None:
        val = ValidationResult(valid=True, parsed_json={"code": "def broken(x\n    return x"})
        res = self.qa.evaluate("debug", val)
        self.assertFalse(res.syntax_ok)
        self.assertEqual(res.error_category, "SYNTAX")
        self.assertEqual(res.decision, "FIX")

    def test_qa_gate_catches_each_missing_holiday(self) -> None:
        # Xóa lần lượt từng ngày lễ khỏi code đúng: QA Gate không được ACCEPT
        full = 'HOLIDAYS = ("01/01", "30/04", "01/05", "02/09")'
        for day in ("01/01", "30/04", "01/05", "02/09"):
            days = tuple(d for d in ("01/01", "30/04", "01/05", "02/09") if d != day)
            code = PERFECT_DISCOUNT_CODE.replace(full, f"HOLIDAYS = {days!r}")
            self.assertNotEqual(code, PERFECT_DISCOUNT_CODE)
            res = self.qa.evaluate("generate", ValidationResult(valid=True, parsed_json={"code": code}))
            self.assertEqual(res.decision, "FIX", msg=day)


if __name__ == "__main__":
    unittest.main()
