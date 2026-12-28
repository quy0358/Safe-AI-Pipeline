"""Discount Use Case — Official Reference Test Oracle (Slide 1 & Slide 5, Session 5)."""
from __future__ import annotations

import datetime
import math
from decimal import Decimal, ROUND_FLOOR
from typing import Any, List, Tuple

HOLIDAYS = ("01/01", "30/04", "01/05", "02/09")


def calculate_discount(order_value: Any, order_date: Any = "15/06") -> int:
    """
    Reference Oracle for the Discount Use Case:
      - < 1,000,000 VND       : 0%
      - 1,000,000 .. < 5tr    : 5%
      - 5,000,000 .. < 10tr   : 10%
      - >= 10,000,000         : 15%
      - Holiday (01/01, 30/04, 01/05, 02/09): +5% ONLY when order_value >= 1,000,000
      - Cap                   : max 18%
      - Rounding              : round down to VND integer (ROUND_FLOOR)
      - Negative value        : raise ValueError
    """
    if isinstance(order_value, bool) or not isinstance(order_value, (int, float, Decimal)):
        raise TypeError("order_value must be int, float, or Decimal (not bool)")
    if isinstance(order_value, float) and (math.isnan(order_value) or math.isinf(order_value)):
        raise ValueError("order_value must not be NaN or infinity")

    amount = Decimal(str(order_value))
    if amount < 0:
        raise ValueError("order_value cannot be negative")

    if isinstance(order_date, (datetime.date, datetime.datetime)):
        day_month = order_date.strftime("%d/%m")
    elif isinstance(order_date, str):
        day_month = order_date.strip()[:5]
    else:
        raise TypeError("order_date must be date/datetime or dd/mm string")

    if amount < Decimal("1000000"):
        pct = 0
    elif amount < Decimal("5000000"):
        pct = 5
    elif amount < Decimal("10000000"):
        pct = 10
    else:
        pct = 15

    if amount >= Decimal("1000000") and day_month in HOLIDAYS:
        pct += 5

    pct = min(pct, 18)
    discount = (amount * Decimal(pct)) / Decimal(100)
    return int(discount.to_integral_value(rounding=ROUND_FLOOR))


def get_discount_test_cases() -> List[Tuple[str, str, Any, Any, Tuple[str, Any]]]:
    """Full boundary & business-rule test matrix required by Slide 1 & Slide 5."""
    d_norm = datetime.date(2026, 6, 15)
    return [
        ("D01", "Giá trị âm (-1) phải báo ValueError", -1, d_norm, ("ERR", "ValueError")),
        ("D02", "Giá trị âm (-500,000) ngày lễ báo ValueError", -500_000, datetime.date(2026, 1, 1), ("ERR", "ValueError")),
        ("D03", "Đơn 0 đồng (0%)", 0, d_norm, ("OK", 0)),
        ("D04", "Mốc 999,999 ngày thường (0%)", 999_999, d_norm, ("OK", 0)),
        ("D05", "Mốc 999,999 ngày lễ 01/01 (vẫn 0%, không +5%)", 999_999, datetime.date(2026, 1, 1), ("OK", 0)),
        ("D06", "Mốc 1,000,000 ngày thường (5%)", 1_000_000, d_norm, ("OK", 50_000)),
        ("D07", "Mốc 1,000,000 ngày lễ 30/04 (5%+5%=10%)", 1_000_000, datetime.date(2026, 4, 30), ("OK", 100_000)),
        ("D08", "Làm tròn xuống 4,999,999 ngày thường (5% floor)", 4_999_999, d_norm, ("OK", 249_999)),
        ("D09", "Mốc 5,000,000 ngày thường (10%)", 5_000_000, d_norm, ("OK", 500_000)),
        ("D10", "Mốc 5,000,000 ngày lễ 01/05 (10%+5%=15%)", 5_000_000, datetime.date(2026, 5, 1), ("OK", 750_000)),
        ("D11", "Mốc 10,000,000 ngày thường (15%)", 10_000_000, d_norm, ("OK", 1_500_000)),
        ("D12", "Mốc 10,000,000 ngày lễ 02/09 (cap 18%, không phải 20%)", 10_000_000, datetime.date(2026, 9, 2), ("OK", 1_800_000)),
        ("D13", "Làm tròn xuống tại trần 18% với 10,000,001 ngày lễ", 10_000_001, datetime.date(2026, 9, 2), ("OK", 1_800_000)),
        ("D14", "Chuỗi ngày lễ '30/04' với đơn 2,000,000 (10%)", 2_000_000, "30/04", ("OK", 200_000)),
        # D15: các ca cũ không bắt được code quên ngày lễ 01/01
        ("D15", "Mốc 1,000,000 ngày lễ 01/01 (5%+5%=10%)", 1_000_000, datetime.date(2026, 1, 1), ("OK", 100_000)),
    ]
