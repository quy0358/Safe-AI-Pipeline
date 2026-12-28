"""Step 8: Audit logging (JSONL) and standardized AI Attribution (Session 3)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import List
from src.models import AttributionRecord, PipelineRunRecord


def build_attribution(
    models_evaluated: List[str],
    prompt_version: str,
    task: str,
    human_authored_or_edited: str,
    live_mode: bool = False,
) -> AttributionRecord:
    tool_label = (
        "Safe AI Coding Assistant Pipeline (Live API Runner)"
        if live_mode
        else "Safe AI Coding Assistant Pipeline (Hybrid Multi-Model Benchmark Runner)"
    )
    return AttributionRecord(
        tool=tool_label,
        models_evaluated=models_evaluated,
        prompt_version=prompt_version,
        purpose=f"Execute '{task}' coding task under Guard -> Redact -> R/C/T Prompt -> JSON Schema -> QA/QC Gate.",
        human_authored_or_edited=human_authored_or_edited,
    )


class AuditLogger:
    """Appends immutable JSONL records for every pipeline run (including BLOCKED & REJECTED runs)."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def reset(self) -> None:
        if self.log_path.exists():
            self.log_path.unlink()

    def write(self, record: PipelineRunRecord) -> None:
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")

    def read_all(self) -> List[dict]:
        if not self.log_path.exists():
            return []
        entries = []
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                entries.append(json.loads(line))
        return entries
