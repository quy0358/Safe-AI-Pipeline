"""End-to-End 8-Step Safe AI Coding Assistant Pipeline Orchestrator & Report Generator."""
from __future__ import annotations

import datetime
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List

from src.audit import AuditLogger, build_attribution
from src.guard import InputGuard
from src.models import CodingRequest, ModelRunOutcome, PipelineRunRecord, QAResult, ValidationResult
from src.prompt import PromptBuilder, PromptLibrary
from src.qa import QAGate
from src.redact import ClassifyAndRedact
from src.runner import ModelRunner
from src.validator import JSONSchemaValidator


class SafeAIPipeline:
    """
    Coordinates all 8 pipeline steps:
      1. Input Guard (Token / Context validation)
      2. Classify & Redact (SAFE / REDACTED / BLOCKED -> stop immediately if BLOCKED)
      3. Prompt Builder (Role / Context / Task + XML Delimiters)
      4. Prompt Library (>= 3 versioned templates)
      5. Model Runner (Compare >= 2 models)
      6. Structured Output Validator (syntax, missing_field, enum, length + bounded retry -> Reject)
      7. QA/QC Gate (Discount Test Oracle + Syntax/Logic + Accept/Fix/Reject)
      8. Audit & AI Attribution (JSONL log + pipeline-generated reports)
    """

    def __init__(self, root_dir: Path | None = None, reports_dir: Path | None = None) -> None:
        self.root_dir = Path(root_dir) if root_dir else Path(__file__).resolve().parents[1]
        self.reports_dir = Path(reports_dir) if reports_dir else (self.root_dir / "reports")
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        self.guard = InputGuard()
        self.redactor = ClassifyAndRedact()
        self.prompt_library = PromptLibrary(self.root_dir / "prompts")
        self.prompt_builder = PromptBuilder(self.prompt_library)
        self.runner = ModelRunner()
        self.validator = JSONSchemaValidator(self.root_dir / "schemas" / "coding_output.schema.json")
        self.qa_gate = QAGate()
        self.audit_logger = AuditLogger(self.reports_dir / "audit_log.jsonl")

    @staticmethod
    def _utc_now() -> str:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def _aggregate_decision(outcomes: List[ModelRunOutcome]) -> str:
        decisions = {o.final_decision for o in outcomes}
        if "ACCEPT" in decisions:
            return "ACCEPT"
        if "FIX" in decisions:
            return "FIX"
        return "REJECT"

    def run(self, request: CodingRequest, log_audit: bool = True) -> PipelineRunRecord:
        run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
        ts = self._utc_now()
        attribution = build_attribution(
            models_evaluated=list(request.models),
            prompt_version=request.prompt_version,
            task=request.task,
            human_authored_or_edited=request.human_notes,
            live_mode=request.live_mode,
        )

        # Step 1: Input Guard
        guard_res = self.guard.check(request.task, request.user_input)
        if not guard_res.passed:
            dummy_redact = self.redactor.process("")
            record = PipelineRunRecord(
                run_id=run_id,
                timestamp_utc=ts,
                request_id=request.request_id,
                task=request.task,
                status="GUARD_FAILED",
                guard=guard_res,
                redaction=dummy_redact,
                prompt=None,
                model_outcomes=[],
                overall_decision="REJECT",
                attribution=attribution,
            )
            if log_audit:
                self.audit_logger.write(record)
            return record

        # Step 2: Classify & Redact (BLOCKED MUST STOP PIPELINE IMMEDIATELY)
        redact_res = self.redactor.process(request.user_input)
        if redact_res.should_stop:
            record = PipelineRunRecord(
                run_id=run_id,
                timestamp_utc=ts,
                request_id=request.request_id,
                task=request.task,
                status="BLOCKED",
                guard=guard_res,
                redaction=redact_res,
                prompt=None,
                model_outcomes=[],
                overall_decision="BLOCKED",
                attribution=attribution,
            )
            if log_audit:
                self.audit_logger.write(record)
            return record

        # Steps 3 & 4: Prompt Builder & Versioned Library
        prompt_artifact = self.prompt_builder.build(
            task=request.task,
            sanitized_input=redact_res.sanitized_text,
            version=request.prompt_version,
        )

        # Steps 5, 6, 7: Run across >= 2 models with bounded retry on invalid JSON + QA/QC Gate
        model_outcomes: List[ModelRunOutcome] = []
        max_attempts = max(1, 1 + request.max_retries)

        for model_name in request.models:
            prompt_to_send = prompt_artifact.rendered_prompt
            total_latency = 0.0
            validation_history: List[Dict[str, Any]] = []
            last_validation = ValidationResult(valid=False, parsed_json=None, errors=[])
            last_raw = ""
            provider = "unknown"
            attempts_used = 0

            for attempt in range(1, max_attempts + 1):
                attempts_used = attempt
                resp = self.runner.run(
                    model_name=model_name,
                    task=request.task,
                    prompt_text=prompt_to_send,
                    attempt=attempt,
                    prompt_version=request.prompt_version,
                    live_mode=request.live_mode,
                )
                provider = resp.provider
                last_raw = resp.raw_output
                total_latency += resp.latency_ms

                val = self.validator.validate(resp.raw_output)
                last_validation = val
                validation_history.append(
                    {
                        "attempt": attempt,
                        "valid": val.valid,
                        "error_types": [e.error_type for e in val.errors],
                        "error_messages": [e.message for e in val.errors],
                    }
                )
                if val.valid:
                    break

                if attempt < max_attempts:
                    err_summary = "; ".join(f"[{e.error_type}] {e.field}: {e.message}" for e in val.errors)
                    prompt_to_send = self.prompt_builder.build_retry_prompt(
                        prompt_artifact, err_summary, attempt + 1
                    )

            qa_res: QAResult = self.qa_gate.evaluate(request.task, last_validation)
            model_outcomes.append(
                ModelRunOutcome(
                    model_name=model_name,
                    provider=provider,
                    attempts_used=attempts_used,
                    retries_performed=attempts_used - 1,
                    validation=last_validation,
                    qa=qa_res,
                    final_decision=qa_res.decision,
                    raw_output_final=last_raw,
                    latency_ms_total=round(total_latency, 2),
                    validation_history=validation_history,
                )
            )

        record = PipelineRunRecord(
            run_id=run_id,
            timestamp_utc=ts,
            request_id=request.request_id,
            task=request.task,
            status="COMPLETED",
            guard=guard_res,
            redaction=redact_res,
            prompt=prompt_artifact,
            model_outcomes=model_outcomes,
            overall_decision=self._aggregate_decision(model_outcomes),
            attribution=attribution,
        )
        if log_audit:
            self.audit_logger.write(record)
        return record

    def _write_report(self, stem: str, payload: Any, markdown: str) -> None:
        (self.reports_dir / f"{stem}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (self.reports_dir / f"{stem}.md").write_text(markdown, encoding="utf-8")

    def run_full_benchmark(self, reset_audit: bool = True) -> Dict[str, Any]:
        """
        Single-command End-to-End Execution generating ALL mandatory evidence reports in `reports/`:
          1. 10 S4 Redaction samples (SAFE / REDACTED / BLOCKED -> stop pipeline)
          2. 4 Mandatory JSON Schema error checks + bounded retry -> Reject verification
          3. Prompt Before (v1.0.0) vs After (v2.0.0) + Multi-Model Comparison (Discount, Debug, Review)
          4. QA/QC Gate full log (100% runs: Syntax/Logic + Accept/Fix/Reject)
          5. 3 Demo Scenarios (safe / redacted / blocked)
        """
        if reset_audit:
            self.audit_logger.reset()

        # 1. Run all 10 S4 Redaction samples through the full pipeline
        s4_path = self.root_dir / "samples" / "s4_redaction_samples.json"
        s4_samples = json.loads(s4_path.read_text(encoding="utf-8"))
        redaction_rows = []
        all_records: List[PipelineRunRecord] = []

        for sample in s4_samples:
            req = CodingRequest(
                request_id=sample["sample_id"],
                task=sample["task"],
                user_input=sample["content"],
                prompt_version="v2.0.0",
                models=["sim-claude-strict", "sim-gpt-structured"],
                max_retries=2,
            )
            rec = self.run(req, log_audit=True)
            all_records.append(rec)
            redaction_rows.append(
                {
                    "sample_id": sample["sample_id"],
                    "task": sample["task"],
                    "expected": sample["expected_classification"],
                    "actual": rec.redaction.classification,
                    "match": rec.redaction.classification == sample["expected_classification"],
                    "pipeline_stopped": rec.status == "BLOCKED",
                    "models_called": len(rec.model_outcomes),
                    "findings_count": len(rec.redaction.findings),
                    "categories": sorted({f.category for f in rec.redaction.findings}),
                    "overall_decision": rec.overall_decision,
                }
            )

        redaction_md_lines = [
            "# Redaction & Safety Report (Generated by Safe AI Pipeline)",
            "",
            "| Sample | Task | Expected | Actual | Match | Stopped (Blocked) | Models Called | Sensitive Categories | Overall Decision |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for row in redaction_rows:
            cats = ", ".join(row["categories"]) if row["categories"] else "None"
            redaction_md_lines.append(
                f"| {row['sample_id']} | {row['task']} | {row['expected']} | {row['actual']} | "
                f"{'PASS' if row['match'] else 'FAIL'} | {row['pipeline_stopped']} | {row['models_called']} | "
                f"{cats} | {row['overall_decision']} |"
            )
        self._write_report("redaction_report", redaction_rows, "\n".join(redaction_md_lines) + "\n")

        # 2. JSON Schema Validator — 4 mandatory error cases + bounded retry exhaustion -> REJECT
        invalid_cases = json.loads(
            (self.root_dir / "samples" / "invalid_json_cases.json").read_text(encoding="utf-8")
        )
        json_rows = []
        for c in invalid_cases:
            vr = self.validator.validate(c["raw_output"])
            detected = sorted({e.error_type for e in vr.errors})
            json_rows.append(
                {
                    "case_id": c["case_id"],
                    "expected_error": c["expected_error_type"],
                    "detected_errors": detected,
                    "caught_expected": c["expected_error_type"] in detected and not vr.valid,
                    "messages": [e.message for e in vr.errors],
                }
            )

        # Also run live bounded-retry exhaustion test using `sim-flaky-json`
        retry_exhaust_rec = self.run(
            CodingRequest(
                request_id="RETRY-EXHAUST-01",
                task="generate",
                user_input=s4_samples[2]["content"],
                prompt_version="v2.0.0",
                models=["sim-flaky-json"],
                max_retries=2,
            ),
            log_audit=True,
        )
        all_records.append(retry_exhaust_rec)
        flaky_outcome = retry_exhaust_rec.model_outcomes[0]

        json_report_payload = {
            "four_error_cases": json_rows,
            "bounded_retry_exhaustion": {
                "model": flaky_outcome.model_name,
                "attempts_used": flaky_outcome.attempts_used,
                "retries_performed": flaky_outcome.retries_performed,
                "final_decision": flaky_outcome.final_decision,
                "qa_error_category": flaky_outcome.qa.error_category,
            },
        }
        json_md_lines = [
            "# JSON Structured Output Validation Report (Generated by Safe AI Pipeline)",
            "",
            "## 1. Kiểm chứng 4 loại lỗi JSON bắt buộc",
            "",
            "| Case ID | Expected Error | Detected Errors | Caught? | Details |",
            "|---|---|---|---|---|",
        ]
        for row in json_rows:
            json_md_lines.append(
                f"| {row['case_id']} | `{row['expected_error']}` | `{', '.join(row['detected_errors'])}` | "
                f"{'PASS' if row['caught_expected'] else 'FAIL'} | {row['messages'][0]} |"
            )
        json_md_lines += [
            "",
            "## 2. Kiểm chứng Bounded Retry → REJECT",
            f"- Model: `{flaky_outcome.model_name}`",
            f"- Attempts used: `{flaky_outcome.attempts_used}` (retries: `{flaky_outcome.retries_performed}`)",
            f"- Final decision: **`{flaky_outcome.final_decision}`** (`{flaky_outcome.qa.rationale}`)",
        ]
        self._write_report("json_validation_report", json_report_payload, "\n".join(json_md_lines) + "\n")

        # 3. Prompt Before (v1.0.0) vs After (v2.0.0) + Multi-Model Comparison Report
        before_rec = self.run(
            CodingRequest(
                request_id="PROMPT-BEFORE-01",
                task="generate",
                user_input=s4_samples[2]["content"],
                prompt_version="v1.0.0",
                models=["sim-weak-before"],
                max_retries=1,
            ),
            log_audit=True,
        )
        all_records.append(before_rec)

        comparison_rows = []
        for rec in all_records:
            if rec.status != "COMPLETED":
                continue
            for out in rec.model_outcomes:
                comparison_rows.append(
                    {
                        "request_id": rec.request_id,
                        "task": rec.task,
                        "prompt_version": rec.prompt.version if rec.prompt else "-",
                        "model": out.model_name,
                        "provider": out.provider,
                        "attempts": out.attempts_used,
                        "json_valid": out.validation.valid,
                        "qa_error_category": out.qa.error_category,
                        "oracle_score": f"{out.qa.logic_tests_passed}/{out.qa.logic_tests_total}",
                        "decision": out.final_decision,
                        "latency_ms": out.latency_ms_total,
                    }
                )

        comp_md_lines = [
            "# Model Comparison & Prompt Before/After Report (Generated by Safe AI Pipeline)",
            "",
            "| Request | Task | Prompt Ver | Model | Attempts | JSON Valid | Error Type | Tests Passed | Decision |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for row in comparison_rows:
            comp_md_lines.append(
                f"| {row['request_id']} | {row['task']} | {row['prompt_version']} | `{row['model']}` | "
                f"{row['attempts']} | {'YES' if row['json_valid'] else 'NO'} | {row['qa_error_category']} | "
                f"{row['oracle_score']} | **{row['decision']}** |"
            )
        self._write_report("model_comparison_report", comparison_rows, "\n".join(comp_md_lines) + "\n")

        # 4. QA/QC Gate Report (100% runs: Syntax/Logic + Accept/Fix/Reject + Discount Oracle detail)
        qa_rows = []
        discount_detail = {}
        for rec in all_records:
            if rec.status == "BLOCKED":
                qa_rows.append(
                    {
                        "run_id": rec.run_id,
                        "request_id": rec.request_id,
                        "task": rec.task,
                        "model": "NONE (BLOCKED_BEFORE_LLM)",
                        "error_category": "SECURITY_BLOCKED",
                        "decision": "BLOCKED",
                        "rationale": rec.redaction.reason,
                    }
                )
                continue
            for out in rec.model_outcomes:
                qa_rows.append(
                    {
                        "run_id": rec.run_id,
                        "request_id": rec.request_id,
                        "task": rec.task,
                        "model": out.model_name,
                        "error_category": out.qa.error_category,
                        "decision": out.qa.decision,
                        "rationale": out.qa.rationale,
                    }
                )
                if rec.request_id == "M03" and out.qa.case_outcomes:
                    discount_detail[out.model_name] = [
                        {
                            "case_id": c.case_id,
                            "description": c.description,
                            "passed": c.passed,
                            "expected": c.expected,
                            "actual": c.actual,
                        }
                        for c in out.qa.case_outcomes
                    ]

        qa_summary = {
            "total_evaluated_runs": len(qa_rows),
            "decision_counts": {
                d: sum(1 for x in qa_rows if x["decision"] == d)
                for d in ("ACCEPT", "FIX", "REJECT", "BLOCKED")
            },
            "runs": qa_rows,
            "discount_oracle_m03_breakdown": discount_detail,
        }
        qa_md_lines = [
            "# QA/QC Gate Report (Generated by Safe AI Pipeline)",
            "",
            f"- Total evaluated entries: **{qa_summary['total_evaluated_runs']}**",
            f"- Decisions: `{qa_summary['decision_counts']}`",
            "",
            "## 1. QA/QC Decision Log (100% runs)",
            "",
            "| Request | Task | Model | Error Category | Decision | Rationale |",
            "|---|---|---|---|---|---|",
        ]
        for row in qa_rows:
            qa_md_lines.append(
                f"| {row['request_id']} | {row['task']} | `{row['model']}` | {row['error_category']} | "
                f"**{row['decision']}** | {row['rationale']} |"
            )
        oracle_case_count = len(next(iter(discount_detail.values()), []))
        qa_md_lines += ["", f"## 2. Discount Oracle Detailed Breakdown (M03 — {oracle_case_count} Boundary Cases)"]
        for model_name, cases in discount_detail.items():
            passed = sum(1 for c in cases if c["passed"])
            qa_md_lines += [
                "",
                f"### Model: `{model_name}` ({passed}/{len(cases)} PASS)",
                "",
                "| Case | Description | Expected | Actual | Status |",
                "|---|---|---|---|---|",
            ]
            for c in cases:
                qa_md_lines.append(
                    f"| {c['case_id']} | {c['description']} | `{c['expected']}` | `{c['actual']}` | "
                    f"{'PASS' if c['passed'] else 'FAIL'} |"
                )
        self._write_report("qa_report", qa_summary, "\n".join(qa_md_lines) + "\n")

        # 5. Demo Scenarios Report (safe / redacted / blocked)
        demo_map = {
            "safe": next(r for r in all_records if r.request_id == "M03"),
            "redacted": next(r for r in all_records if r.request_id == "M04"),
            "blocked": next(r for r in all_records if r.request_id == "M09"),
        }
        demo_payload = {
            name: {
                "request_id": rec.request_id,
                "task": rec.task,
                "status": rec.status,
                "classification": rec.redaction.classification,
                "sanitized_preview": rec.redaction.sanitized_text[:180],
                "models_called": len(rec.model_outcomes),
                "model_decisions": {o.model_name: o.final_decision for o in rec.model_outcomes},
                "overall_decision": rec.overall_decision,
            }
            for name, rec in demo_map.items()
        }
        demo_md = [
            "# 3 Mandatory Demo Scenarios Evidence (Generated by Safe AI Pipeline)",
            "",
            "| Scenario | Sample | Classification | Pipeline Status | Models Called | Model Decisions | Overall |",
            "|---|---|---|---|---|---|---|",
        ]
        for name, info in demo_payload.items():
            demo_md.append(
                f"| **{name.upper()}** | {info['request_id']} | {info['classification']} | {info['status']} | "
                f"{info['models_called']} | `{info['model_decisions']}` | **{info['overall_decision']}** |"
            )
        self._write_report("demo_scenarios_report", demo_payload, "\n".join(demo_md) + "\n")

        return {
            "redaction_passed": all(r["match"] for r in redaction_rows),
            "json_4_errors_caught": all(r["caught_expected"] for r in json_rows),
            "retry_exhaust_rejected": flaky_outcome.final_decision == "REJECT",
            "audit_entries_count": len(self.audit_logger.read_all()),
            "reports_dir": str(self.reports_dir),
            "demo_summary": demo_payload,
            "qa_decisions": qa_summary["decision_counts"],
        }
