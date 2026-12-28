"""Shared data contracts across all 8 steps of the Safe AI Coding Assistant Pipeline."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CodingRequest:
    request_id: str
    task: str  # "debug" | "review" | "generate"
    user_input: str
    prompt_version: str = "v2.0.0"
    models: List[str] = field(default_factory=lambda: ["sim-claude-strict", "sim-gpt-structured"])
    max_retries: int = 2
    live_mode: bool = False
    actor: str = "developer"
    human_notes: str = "Input prepared and reviewed by intern team (Nguyen Thanh Quy & Vo Chi Thong)."


@dataclass
class GuardResult:
    passed: bool
    char_count: int
    estimated_tokens: int
    max_context_tokens: int
    utilization_pct: float
    warnings: List[str] = field(default_factory=list)
    block_reason: Optional[str] = None


@dataclass
class RedactionFinding:
    category: str
    severity: str  # "MEDIUM" | "HIGH" | "CRITICAL"
    matched_preview: str
    placeholder: str


@dataclass
class RedactionResult:
    classification: str  # "SAFE" | "REDACTED" | "BLOCKED"
    should_stop: bool
    sanitized_text: str
    findings: List[RedactionFinding] = field(default_factory=list)
    reason: str = ""


@dataclass
class PromptArtifact:
    task: str
    template_id: str
    version: str
    role: str
    context: str
    task_instruction: str
    rendered_prompt: str
    estimated_tokens: int


@dataclass
class ModelResponse:
    model_name: str
    provider: str
    attempt: int
    raw_output: str
    latency_ms: float
    estimated_output_tokens: int
    live_call: bool = False


@dataclass
class ValidationErrorItem:
    error_type: str  # "syntax" | "missing_field" | "enum" | "length" | "type"
    field: str
    message: str


@dataclass
class ValidationResult:
    valid: bool
    parsed_json: Optional[Dict[str, Any]] = None
    errors: List[ValidationErrorItem] = field(default_factory=list)


@dataclass
class QATestCaseOutcome:
    case_id: str
    description: str
    passed: bool
    expected: str
    actual: str


@dataclass
class QAResult:
    error_category: str  # "NONE" | "SYNTAX" | "LOGIC" | "BOTH"
    decision: str  # "ACCEPT" | "FIX" | "REJECT"
    rationale: str
    syntax_ok: bool
    logic_tests_total: int = 0
    logic_tests_passed: int = 0
    failed_cases: List[str] = field(default_factory=list)
    case_outcomes: List[QATestCaseOutcome] = field(default_factory=list)
    suggested_fix_note: str = ""


@dataclass
class ModelRunOutcome:
    model_name: str
    provider: str
    attempts_used: int
    retries_performed: int
    validation: ValidationResult
    qa: QAResult
    final_decision: str  # "ACCEPT" | "FIX" | "REJECT"
    raw_output_final: str
    latency_ms_total: float
    validation_history: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class AttributionRecord:
    tool: str
    models_evaluated: List[str]
    prompt_version: str
    purpose: str
    human_authored_or_edited: str


@dataclass
class PipelineRunRecord:
    run_id: str
    timestamp_utc: str
    request_id: str
    task: str
    status: str  # "COMPLETED" | "BLOCKED" | "GUARD_FAILED"
    guard: GuardResult
    redaction: RedactionResult
    prompt: Optional[PromptArtifact]
    model_outcomes: List[ModelRunOutcome]
    overall_decision: str  # "ACCEPT" | "FIX" | "REJECT" | "BLOCKED"
    attribution: AttributionRecord

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
