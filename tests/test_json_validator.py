"""Tests for Step 6 (JSON Schema Validator — 4 mandatory errors + bounded retry -> Reject)."""
import json
import unittest
from pathlib import Path

from src.models import CodingRequest
from src.pipeline import SafeAIPipeline
from src.validator import JSONSchemaValidator


class TestJSONValidator(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.validator = JSONSchemaValidator()

    def test_catches_all_four_mandatory_error_types(self) -> None:
        cases = json.loads((self.root / "samples" / "invalid_json_cases.json").read_text(encoding="utf-8"))
        seen_types = set()
        for c in cases:
            res = self.validator.validate(c["raw_output"])
            self.assertFalse(res.valid, msg=f"{c['case_id']} unexpectedly validated!")
            detected = {e.error_type for e in res.errors}
            self.assertIn(
                c["expected_error_type"],
                detected,
                msg=f"{c['case_id']}: expected '{c['expected_error_type']}', got {detected}",
            )
            seen_types.add(c["expected_error_type"])
        self.assertEqual(seen_types, {"syntax", "missing_field", "enum", "length"})

    def test_accepts_valid_pure_json(self) -> None:
        valid_payload = json.dumps(
            {
                "task": "review",
                "summary": "Không phát hiện lỗ hổng bảo mật trên hàm đã kiểm tra.",
                "severity": "LOW",
                "findings": [{"error_type": "NONE", "reason": "Đầu vào đã được kiểm tra chặt chẽ."}],
                "code": "def ok(x):\n    return x",
                "confidence": 0.95,
            },
            ensure_ascii=False,
        )
        res = self.validator.validate(valid_payload)
        self.assertTrue(res.valid)
        self.assertEqual(len(res.errors), 0)

    def test_bounded_retry_exhaustion_results_in_reject(self) -> None:
        pipeline = SafeAIPipeline()
        rec = pipeline.run(
            CodingRequest(
                request_id="TEST-RETRY-REJECT",
                task="generate",
                user_input="Viết hàm calculate_discount.",
                models=["sim-flaky-json"],
                max_retries=2,
            ),
            log_audit=False,
        )
        out = rec.model_outcomes[0]
        self.assertEqual(out.attempts_used, 3)  # 1 initial + 2 retries
        self.assertEqual(out.retries_performed, 2)
        self.assertFalse(out.validation.valid)
        self.assertEqual(out.final_decision, "REJECT")
        self.assertEqual(rec.overall_decision, "REJECT")


if __name__ == "__main__":
    unittest.main()
