"""Tests for Steps 3 & 4 (Prompt Builder & Versioned Prompt Library >= 3 templates + Before/After)."""
import unittest
from src.prompt import PromptBuilder, PromptLibrary


class TestPromptLibrary(unittest.TestCase):
    def setUp(self) -> None:
        self.library = PromptLibrary()
        self.builder = PromptBuilder(self.library)

    def test_at_least_three_versioned_templates_exist(self) -> None:
        templates = self.library.list_templates()
        self.assertGreaterEqual(len(templates), 3)
        tasks = {t["task"] for t in templates}
        self.assertTrue({"debug", "review", "generate"}.issubset(tasks))
        for t in templates:
            self.assertIn("v1.0.0", t["versions"])
            self.assertIn("v2.0.0", t["versions"])

    def test_before_after_rct_and_delimiters(self) -> None:
        comp = self.builder.compare_before_after("generate", "Tính chiết khấu đơn hàng")
        before = comp["before"]
        after = comp["after"]
        self.assertEqual(before.version, "v1.0.0")
        self.assertEqual(after.version, "v2.0.0")
        self.assertEqual(before.role, "")
        self.assertNotEqual(after.role, "")
        self.assertIn("<spec_input>", after.rendered_prompt)
        self.assertIn("</spec_input>", after.rendered_prompt)
        self.assertGreater(after.estimated_tokens, before.estimated_tokens)


if __name__ == "__main__":
    unittest.main()
