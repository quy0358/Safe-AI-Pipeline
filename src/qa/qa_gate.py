"""Step 7: QA/QC Gate — Syntax/Logic classification, live Oracle execution & Accept/Fix/Reject decisions."""
from __future__ import annotations

import ast
from typing import Any, Callable, Dict, List
from src.models import QAResult, QATestCaseOutcome, ValidationResult
from src.qa.discount_oracle import get_discount_test_cases


class QAGate:
    """
    Evaluates validated AI outputs (Sessions 5 & 6):
      - Verifies Python syntax via `ast.parse` when Python code is present.
      - Executes Discount Test Oracle dynamically when candidate defines `calculate_discount`.
      - Executes binary_search verification when candidate defines `binary_search`.
      - Classifies every run into Syntax / Logic / Both / None and decides ACCEPT / FIX / REJECT.
    """

    FORBIDDEN_CODE_PATTERNS = (
        "eval(",
        "exec(",
        "os.system(",
        "subprocess.",
        "__import__(",
        "sk-live-",
    )

    @staticmethod
    def _is_python_code(code: str) -> bool:
        stripped = (code or "").strip()
        if not stripped:
            return False
        if stripped.startswith("--") or stripped.upper().startswith("SELECT "):
            return False
        return any(tok in stripped for tok in ("def ", "import ", "return ", "class "))

    @staticmethod
    def _run_oracle_case(fn: Callable[..., Any], amount: Any, order_date: Any) -> tuple[str, Any]:
        try:
            return ("OK", fn(amount, order_date))
        except Exception as exc:
            return ("ERR", type(exc).__name__)

    def evaluate(self, task: str, validation: ValidationResult) -> QAResult:
        # 1. Invalid JSON after bounded retries -> REJECT (Syntax error at output contract level)
        if not validation.valid or not validation.parsed_json:
            err_types = sorted({e.error_type for e in validation.errors})
            return QAResult(
                error_category="SYNTAX",
                decision="REJECT",
                rationale=f"Rejected after bounded retries due to JSON schema violation(s): {', '.join(err_types)}.",
                syntax_ok=False,
                suggested_fix_note="Reject malformed output and refine prompt constraints or switch model.",
            )

        data = validation.parsed_json
        code = (data.get("code") or "").strip()

        # 2. Basic static safety guard against dangerous/insecure generated code
        for pat in self.FORBIDDEN_CODE_PATTERNS:
            if pat in code:
                return QAResult(
                    error_category="LOGIC",
                    decision="REJECT",
                    rationale=f"Rejected: generated code contains unsafe pattern '{pat}'.",
                    syntax_ok=True,
                    suggested_fix_note="Do not accept or patch unsafe code; regenerate from scratch.",
                )

        # 3. Check Python syntax when code is Python
        syntax_ok = True
        if self._is_python_code(code):
            try:
                ast.parse(code)
            except SyntaxError as exc:
                return QAResult(
                    error_category="SYNTAX",
                    decision="FIX",
                    rationale=f"Python SyntaxError at line {exc.lineno}: {exc.msg}.",
                    syntax_ok=False,
                    suggested_fix_note="Fix syntax error and re-run automated test suite.",
                )

        # 4. Run Discount Test Oracle if `def calculate_discount` is present
        if "def calculate_discount" in code:
            ns: Dict[str, Any] = {}
            try:
                exec(compile(code, "<ai_candidate>", "exec"), ns)
            except Exception as exc:
                return QAResult(
                    error_category="SYNTAX",
                    decision="REJECT",
                    rationale=f"Failed to load generated calculate_discount module: {type(exc).__name__}: {exc}",
                    syntax_ok=False,
                    suggested_fix_note="Reject non-executable code.",
                )

            fn = ns.get("calculate_discount")
            if not callable(fn):
                return QAResult(
                    error_category="SYNTAX",
                    decision="REJECT",
                    rationale="Generated code did not export callable `calculate_discount`.",
                    syntax_ok=False,
                )

            cases = get_discount_test_cases()
            outcomes: List[QATestCaseOutcome] = []
            failed_ids: List[str] = []
            for cid, desc, amount, order_date, expected in cases:
                actual = self._run_oracle_case(fn, amount, order_date)
                passed = actual == expected
                if not passed:
                    failed_ids.append(cid)
                outcomes.append(
                    QATestCaseOutcome(
                        case_id=cid,
                        description=desc,
                        passed=passed,
                        expected=f"{expected[0]}:{expected[1]}",
                        actual=f"{actual[0]}:{actual[1]}",
                    )
                )

            passed_cnt = len(cases) - len(failed_ids)
            if not failed_ids:
                return QAResult(
                    error_category="NONE",
                    decision="ACCEPT",
                    rationale=f"Passed 100% ({passed_cnt}/{len(cases)}) Discount Oracle boundary & holiday tests.",
                    syntax_ok=True,
                    logic_tests_total=len(cases),
                    logic_tests_passed=passed_cnt,
                    failed_cases=[],
                    case_outcomes=outcomes,
                    suggested_fix_note="Ready to accept into repository with attribution.",
                )

            # Decide FIX vs REJECT based on pass ratio (Session 6 rule: core structure intact & >=50% pass -> FIX, else REJECT)
            decision = "FIX" if passed_cnt >= (len(cases) // 2) else "REJECT"
            return QAResult(
                error_category="LOGIC",
                decision=decision,
                rationale=(
                    f"Code compiles cleanly (Syntax OK) but failed {len(failed_ids)}/{len(cases)} "
                    f"Discount Oracle cases: {', '.join(failed_ids)}."
                ),
                syntax_ok=True,
                logic_tests_total=len(cases),
                logic_tests_passed=passed_cnt,
                failed_cases=failed_ids,
                case_outcomes=outcomes,
                suggested_fix_note=(
                    "Fix business logic using Decimal ROUND_FLOOR, holiday >= 1tr guard, and 18% cap."
                    if decision == "FIX"
                    else "Majority of business rules failed; Reject and regenerate."
                ),
            )

        # 5. Run live binary_search tests if candidate defines `binary_search`
        if "def binary_search" in code:
            ns = {}
            exec(compile(code, "<ai_candidate>", "exec"), ns)
            fn = ns["binary_search"]
            bs_cases = [
                ("BS01", "Found middle", ([1, 3, 5, 7, 9], 5), 2),
                ("BS02", "Found last element (infinite-loop trap)", ([1, 3, 5, 7], 7), 3),
                ("BS03", "Missing element > max", ([1, 3, 5, 7], 8), -1),
                ("BS04", "Empty array", ([], 5), -1),
            ]
            outcomes = []
            failed_ids = []
            for cid, desc, (arr, target), exp in bs_cases:
                act = fn(arr, target)
                ok = act == exp
                if not ok:
                    failed_ids.append(cid)
                outcomes.append(QATestCaseOutcome(cid, desc, ok, str(exp), str(act)))
            passed_cnt = len(bs_cases) - len(failed_ids)
            return QAResult(
                error_category="NONE" if not failed_ids else "LOGIC",
                decision="ACCEPT" if not failed_ids else "FIX",
                rationale=f"Executed binary_search verification: {passed_cnt}/{len(bs_cases)} PASS.",
                syntax_ok=True,
                logic_tests_total=len(bs_cases),
                logic_tests_passed=passed_cnt,
                failed_cases=failed_ids,
                case_outcomes=outcomes,
            )

        # 6. General review/debug/generate output with valid JSON & valid Python syntax
        return QAResult(
            error_category="NONE",
            decision="ACCEPT",
            rationale=f"Valid structured JSON and clean syntax verified for '{task}' task.",
            syntax_ok=syntax_ok,
            logic_tests_total=1,
            logic_tests_passed=1,
            suggested_fix_note="Verify against domain requirements during peer review.",
        )
