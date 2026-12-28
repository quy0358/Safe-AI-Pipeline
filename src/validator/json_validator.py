"""Step 6: Structured Output Validator — Catches syntax, missing_field, enum, and length errors (Session 9)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List
from src.models import ValidationErrorItem, ValidationResult


class JSONSchemaValidator:
    """
    Zero-dependency strict validator backed by `schemas/coding_output.schema.json`.
    Explicitly detects all 4 mandatory error categories from Acceptance Criteria:
      1. syntax        : Broken JSON, conversational preamble, or markdown ```json fences.
      2. missing_field : Missing required top-level or nested keys.
      3. enum          : Disallowed values outside enum sets (`task`, `severity`, `error_type`).
      4. length        : Exceeding maxLength/minLength or maxWords limits (`summary`, `reason`).
    """

    def __init__(self, schema_path: Path | None = None) -> None:
        self.schema_path = (
            Path(schema_path)
            if schema_path
            else Path(__file__).resolve().parents[2] / "schemas" / "coding_output.schema.json"
        )
        self.schema: Dict[str, Any] = json.loads(self.schema_path.read_text(encoding="utf-8"))

    @staticmethod
    def _word_count(text: str) -> int:
        return len(text.strip().split())

    def validate(self, raw_output: str) -> ValidationResult:
        errors: List[ValidationErrorItem] = []
        text = (raw_output or "").strip()

        # 1. Syntax check (pure JSON required: must start with '{' and end with '}', no markdown fences)
        if not text:
            errors.append(ValidationErrorItem("syntax", "$", "Empty response; expected pure JSON object."))
            return ValidationResult(valid=False, parsed_json=None, errors=errors)

        if "```" in text or not (text.startswith("{") and text.endswith("}")):
            errors.append(
                ValidationErrorItem(
                    "syntax",
                    "$",
                    "Output contains markdown fences or non-JSON preamble/suffix; expected pure JSON.",
                )
            )
            return ValidationResult(valid=False, parsed_json=None, errors=errors)

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            errors.append(ValidationErrorItem("syntax", "$", f"Invalid JSON syntax: {exc.msg} (pos {exc.pos})."))
            return ValidationResult(valid=False, parsed_json=None, errors=errors)

        if not isinstance(data, dict):
            errors.append(ValidationErrorItem("syntax", "$", "Top-level JSON value must be an object."))
            return ValidationResult(valid=False, parsed_json=None, errors=errors)

        # 2. Required top-level fields check (missing_field)
        props = self.schema["properties"]
        for req_key in self.schema["required"]:
            if req_key not in data or data[req_key] is None:
                errors.append(
                    ValidationErrorItem("missing_field", req_key, f"Missing required field '{req_key}'.")
                )

        # 3. Enum checks (`task`, `severity`)
        if "task" in data and data["task"] is not None:
            allowed_tasks = props["task"]["enum"]
            if data["task"] not in allowed_tasks:
                errors.append(
                    ValidationErrorItem(
                        "enum", "task", f"Value '{data['task']}' not in allowed enum {allowed_tasks}."
                    )
                )

        if "severity" in data and data["severity"] is not None:
            allowed_sev = props["severity"]["enum"]
            if data["severity"] not in allowed_sev:
                errors.append(
                    ValidationErrorItem(
                        "enum", "severity", f"Value '{data['severity']}' not in allowed enum {allowed_sev}."
                    )
                )

        # 4. Length checks (`summary`)
        if "summary" in data and data["summary"] is not None:
            summary = data["summary"]
            if not isinstance(summary, str):
                errors.append(ValidationErrorItem("type", "summary", "Field 'summary' must be a string."))
            else:
                min_len = props["summary"]["minLength"]
                max_len = props["summary"]["maxLength"]
                max_words = props["summary"]["maxWords"]
                wc = self._word_count(summary)
                if len(summary.strip()) < min_len:
                    errors.append(
                        ValidationErrorItem("length", "summary", f"Summary too short (<{min_len} chars).")
                    )
                if len(summary) > max_len or wc > max_words:
                    errors.append(
                        ValidationErrorItem(
                            "length",
                            "summary",
                            f"Summary exceeds limit: {len(summary)} chars / {wc} words (max {max_len} chars, {max_words} words).",
                        )
                    )

        # 5. Nested `findings` array validation (missing_field, enum, length)
        if "findings" in data and data["findings"] is not None:
            findings = data["findings"]
            item_schema = props["findings"]["items"]
            allowed_err_types = item_schema["properties"]["error_type"]["enum"]
            reason_schema = item_schema["properties"]["reason"]
            if not isinstance(findings, list):
                errors.append(ValidationErrorItem("type", "findings", "Field 'findings' must be a list."))
            elif len(findings) < props["findings"]["minItems"]:
                errors.append(
                    ValidationErrorItem("length", "findings", "Field 'findings' must have at least 1 item.")
                )
            else:
                for idx, item in enumerate(findings):
                    if not isinstance(item, dict):
                        errors.append(
                            ValidationErrorItem("type", f"findings[{idx}]", "Each finding must be an object.")
                        )
                        continue
                    for req_sub in item_schema["required"]:
                        if req_sub not in item or item[req_sub] is None:
                            errors.append(
                                ValidationErrorItem(
                                    "missing_field",
                                    f"findings[{idx}].{req_sub}",
                                    f"Missing required nested field '{req_sub}'.",
                                )
                            )
                    if "error_type" in item and item["error_type"] is not None:
                        if item["error_type"] not in allowed_err_types:
                            errors.append(
                                ValidationErrorItem(
                                    "enum",
                                    f"findings[{idx}].error_type",
                                    f"Value '{item['error_type']}' not in allowed enum {allowed_err_types}.",
                                )
                            )
                    if "reason" in item and item["reason"] is not None:
                        reason = item["reason"]
                        if not isinstance(reason, str):
                            errors.append(
                                ValidationErrorItem("type", f"findings[{idx}].reason", "Reason must be a string.")
                            )
                        else:
                            rwc = self._word_count(reason)
                            if len(reason.strip()) < reason_schema["minLength"]:
                                errors.append(
                                    ValidationErrorItem(
                                        "length", f"findings[{idx}].reason", "Reason is too short."
                                    )
                                )
                            if len(reason) > reason_schema["maxLength"] or rwc > reason_schema["maxWords"]:
                                errors.append(
                                    ValidationErrorItem(
                                        "length",
                                        f"findings[{idx}].reason",
                                        f"Reason exceeds limit: {rwc} words / {len(reason)} chars (max {reason_schema['maxWords']} words).",
                                    )
                                )

        # 6. Type & range checks (`code`, `confidence`)
        if "code" in data and data["code"] is not None and not isinstance(data["code"], str):
            errors.append(ValidationErrorItem("type", "code", "Field 'code' must be a string."))

        if "confidence" in data and data["confidence"] is not None:
            conf = data["confidence"]
            if isinstance(conf, bool) or not isinstance(conf, (int, float)):
                errors.append(ValidationErrorItem("type", "confidence", "Field 'confidence' must be a number."))
            elif not (0.0 <= float(conf) <= 1.0):
                errors.append(
                    ValidationErrorItem("enum", "confidence", f"Confidence {conf} outside [0.0, 1.0].")
                )

        return ValidationResult(valid=(len(errors) == 0), parsed_json=data if not errors else None, errors=errors)
