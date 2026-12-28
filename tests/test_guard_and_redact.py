"""Tests for Step 1 (Input Guard) and Step 2 (Classify & Redact — 10 S4 samples + Blocked stop)."""
import json
import unittest
from pathlib import Path

from src.guard import InputGuard
from src.models import CodingRequest
from src.pipeline import SafeAIPipeline
from src.redact import ClassifyAndRedact


class TestGuardAndRedact(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.guard = InputGuard(max_context_tokens=1024, reserve_output_tokens=256)
        self.redactor = ClassifyAndRedact()

    def test_guard_rejects_empty_and_invalid_task(self) -> None:
        self.assertFalse(self.guard.check("invalid", "hello").passed)
        self.assertFalse(self.guard.check("debug", "   ").passed)

    def test_guard_rejects_oversized_context(self) -> None:
        huge_text = "token_word " * 1500
        res = self.guard.check("review", huge_text)
        self.assertFalse(res.passed)
        self.assertIn("exceeds safe context budget", res.block_reason or "")

    def test_redaction_all_10_s4_samples(self) -> None:
        samples = json.loads((self.root / "samples" / "s4_redaction_samples.json").read_text(encoding="utf-8"))
        self.assertEqual(len(samples), 10)
        for sample in samples:
            res = self.redactor.process(sample["content"])
            self.assertEqual(
                res.classification,
                sample["expected_classification"],
                msg=f"Mismatch on {sample['sample_id']}: got {res.classification}, reason={res.reason}",
            )
            if sample["expected_classification"] == "BLOCKED":
                self.assertTrue(res.should_stop)
                self.assertEqual(res.sanitized_text, "")
            elif sample["expected_classification"] == "REDACTED":
                self.assertFalse(res.should_stop)
                self.assertGreater(len(res.findings), 0)
                # Ensure sensitive mock tokens were actually removed
                self.assertNotIn("sk-live-", res.sanitized_text)
                self.assertNotIn("minh.nguyen@novapay.vn", res.sanitized_text)
                self.assertNotIn("079201009999", res.sanitized_text)
                self.assertNotIn("MockPass2026!", res.sanitized_text)

    def test_blocked_sample_stops_pipeline_without_calling_llm(self) -> None:
        pipeline = SafeAIPipeline(reports_dir=self.root / "reports")
        rec = pipeline.run(
            CodingRequest(
                request_id="TEST-BLOCK-01",
                task="debug",
                user_input="-----BEGIN RSA PRIVATE KEY-----\nMOCK\n-----END RSA PRIVATE KEY-----",
            ),
            log_audit=False,
        )
        self.assertEqual(rec.status, "BLOCKED")
        self.assertEqual(rec.overall_decision, "BLOCKED")
        self.assertEqual(len(rec.model_outcomes), 0)
        self.assertIsNone(rec.prompt)


if __name__ == "__main__":
    unittest.main()
