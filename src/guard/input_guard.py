"""Step 1: Input Guard — Token estimation & context window budget validation (Session 1)."""
from __future__ import annotations

import math
import re
from src.models import GuardResult


class InputGuard:
    """Validates raw developer requests before redaction and LLM execution."""

    VALID_TASKS = ("debug", "review", "generate")

    def __init__(self, max_context_tokens: int = 4096, reserve_output_tokens: int = 1024) -> None:
        self.max_context_tokens = max_context_tokens
        self.reserve_output_tokens = reserve_output_tokens
        self.max_input_tokens = max_context_tokens - reserve_output_tokens

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Heuristic BPE-like token estimator for Vietnamese + code (approx. 1 token per 3.4 chars or word piece)."""
        if not text:
            return 0
        # Split into word/code pieces and punctuation to reflect code/Vietnamese tokenization overhead
        pieces = re.findall(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]", text)
        char_est = math.ceil(len(text) / 3.4)
        piece_est = math.ceil(len(pieces) * 1.15)
        return max(1, int((char_est + piece_est) / 2))

    def check(self, task: str, user_input: str) -> GuardResult:
        warnings = []
        if task not in self.VALID_TASKS:
            return GuardResult(
                passed=False,
                char_count=len(user_input or ""),
                estimated_tokens=0,
                max_context_tokens=self.max_context_tokens,
                utilization_pct=0.0,
                block_reason=f"Invalid task '{task}'. Allowed tasks: {', '.join(self.VALID_TASKS)}.",
            )

        cleaned = (user_input or "").strip()
        if not cleaned:
            return GuardResult(
                passed=False,
                char_count=0,
                estimated_tokens=0,
                max_context_tokens=self.max_context_tokens,
                utilization_pct=0.0,
                block_reason="Input is empty or whitespace-only.",
            )

        est_tokens = self.estimate_tokens(cleaned)
        utilization = round((est_tokens / self.max_context_tokens) * 100.0, 2)

        if est_tokens > self.max_input_tokens:
            return GuardResult(
                passed=False,
                char_count=len(cleaned),
                estimated_tokens=est_tokens,
                max_context_tokens=self.max_context_tokens,
                utilization_pct=utilization,
                block_reason=(
                    f"Input exceeds safe context budget: {est_tokens} tokens > "
                    f"{self.max_input_tokens} allowed (context window {self.max_context_tokens}, "
                    f"reserved output {self.reserve_output_tokens})."
                ),
            )

        if utilization >= 60.0:
            warnings.append(
                f"High context utilization ({utilization}%): risk of lost-in-the-middle degradation."
            )

        return GuardResult(
            passed=True,
            char_count=len(cleaned),
            estimated_tokens=est_tokens,
            max_context_tokens=self.max_context_tokens,
            utilization_pct=utilization,
            warnings=warnings,
            block_reason=None,
        )
