"""Step 7: QA/QC Gate & Discount Business Use Case Test Oracle (Sessions 5 & 6)."""
from .discount_oracle import HOLIDAYS, calculate_discount, get_discount_test_cases
from .qa_gate import QAGate

__all__ = ["HOLIDAYS", "calculate_discount", "get_discount_test_cases", "QAGate"]
