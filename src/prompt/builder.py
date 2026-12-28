"""Step 3: Role / Context / Task Prompt Builder with XML Delimiters (Session 7)."""
from __future__ import annotations

from typing import Dict
from src.guard.input_guard import InputGuard
from src.models import PromptArtifact
from src.prompt.library import PromptLibrary


class PromptBuilder:
    """Renders versioned R/C/T prompt templates and appends retry feedback when needed."""

    def __init__(self, library: PromptLibrary | None = None) -> None:
        self.library = library or PromptLibrary()

    def build(self, task: str, sanitized_input: str, version: str = "v2.0.0") -> PromptArtifact:
        spec = self.library.get_version(task=task, version=version)
        rendered = (
            spec["template"]
            .replace("{{role}}", spec.get("role", ""))
            .replace("{{context}}", spec.get("context", ""))
            .replace("{{task_instruction}}", spec.get("task_instruction", ""))
            .replace("{{user_input}}", sanitized_input)
        )
        return PromptArtifact(
            task=task,
            template_id=spec["template_id"],
            version=version,
            role=spec.get("role", ""),
            context=spec.get("context", ""),
            task_instruction=spec.get("task_instruction", ""),
            rendered_prompt=rendered,
            estimated_tokens=InputGuard.estimate_tokens(rendered),
        )

    def build_retry_prompt(self, base_prompt: PromptArtifact, error_summary: str, attempt: int) -> str:
        return (
            f"{base_prompt.rendered_prompt}\n\n"
            f"<validation_feedback attempt=\"{attempt}\">\n"
            f"Lần trả lời trước vi phạm JSON Schema: {error_summary}\n"
            f"Hãy sửa lại và chỉ xuất duy nhất 1 đối tượng JSON hợp lệ, không bọc ```json.\n"
            f"</validation_feedback>"
        )

    def compare_before_after(self, task: str, sanitized_input: str) -> Dict[str, PromptArtifact]:
        return {
            "before": self.build(task, sanitized_input, version="v1.0.0"),
            "after": self.build(task, sanitized_input, version="v2.0.0"),
        }
