"""Step 2: Classify & Redact — Risk classification (SAFE / REDACTED / BLOCKED) & placeholder redaction."""
from __future__ import annotations

import re
from typing import List, Tuple
from src.models import RedactionFinding, RedactionResult


class ClassifyAndRedact:
    """
    Classifies incoming prompts into three policy tiers (Session 3 & 4):
      - BLOCKED  : Strictly prohibited material (private keys, confidential architecture/IP,
                   bulk customer PII dumps, production root credentials) -> STOP PIPELINE.
      - REDACTED : Contains redactable secrets/PII/internal endpoints -> replace with placeholders.
      - SAFE     : Clean technical question or mock algorithm with zero sensitive data.
    """

    BLOCK_PATTERNS: List[Tuple[str, re.Pattern]] = [
        ("PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", re.IGNORECASE)),
        (
            "CONFIDENTIAL_IP",
            re.compile(
                r"\b(CONFIDENTIAL|TOP SECRET|STRICTLY INTERNAL|TÀI LIỆU MẬT|BÍ MẬT KINH DOANH|SỞ HỮU TRÍ TUỆ NỘI BỘ)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "BULK_CUSTOMER_DATA",
            re.compile(r"\b(CUSTOMER_EXPORT|PRODUCTION_DUMP|KHACH_HANG_VIP_FULL|ALL_USERS_CSV)\b", re.IGNORECASE),
        ),
        (
            "PROD_ROOT_SECRET",
            re.compile(r"\b(ROOT_MASTER_KEY|PROD_MASTER_SECRET|VAULT_ROOT_TOKEN)\s*[:=]\s*\S+", re.IGNORECASE),
        ),
    ]

    REDACT_RULES: List[Tuple[str, str, re.Pattern, str]] = [
        # (category, severity, regex, replacement)
        (
            "API_KEY",
            "HIGH",
            re.compile(r"\b(sk-(?:live|proj|test)-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{12,}|ghp_[A-Za-z0-9]{12,})\b"),
            "<API_KEY_REDACTED>",
        ),
        (
            "BEARER_TOKEN",
            "HIGH",
            re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/=]{12,}", re.IGNORECASE),
            r"\1<BEARER_TOKEN_REDACTED>",
        ),
        (
            "DB_DSN_CREDENTIALS",
            "HIGH",
            re.compile(r"(postgres(?:ql)?|mysql|mongodb)://([^:\s]+):([^@\s]+)@([^\s/:]+)", re.IGNORECASE),
            r"\1://<DB_USER>:<DB_PASS>@<DB_HOST>",
        ),
        (
            "ENV_SECRET",
            "HIGH",
            re.compile(
                r"\b(JWT_SECRET|DB_PASS|DB_PASSWORD|API_SECRET|CLIENT_SECRET|SMTP_PASSWORD|SECRET_KEY)\s*([:=])\s*['\"]?([^\s'\"#]+)['\"]?",
                re.IGNORECASE,
            ),
            r"\1\2<REDACTED_SECRET>",
        ),
        (
            "INTERNAL_IP",
            "MEDIUM",
            re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})\b"),
            "<INTERNAL_IP>",
        ),
        (
            "INTERNAL_HOST",
            "MEDIUM",
            re.compile(r"\b[a-zA-Z0-9\-]+\.(?:internal|corp|local)\b", re.IGNORECASE),
            "<INTERNAL_HOST>",
        ),
        (
            "PII_EMAIL",
            "MEDIUM",
            re.compile(r"\b[A-Za-z0-9._%+\-]+@(?!example\.com\b|example\.test\b|test\.local\b)[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
            "user_demo@example.com",
        ),
        (
            "PII_PHONE_VN",
            "MEDIUM",
            re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{2}[\s.\-]?\d{3}[\s.\-]?\d{3}(?!\d)"),
            "0900-000-000",
        ),
        (
            "PII_CCCD",
            "HIGH",
            re.compile(r'("cccd"\s*:\s*")\d{12}(")|(?:\bCCCD\s*[:=]\s*)(\d{12})\b', re.IGNORECASE),
            "<ID_NUMBER_REDACTED>",
        ),
        (
            "PII_FULL_NAME_JSON",
            "MEDIUM",
            re.compile(r'("full_name"\s*:\s*")([^"<][^"]*)(")'),
            r'\1<FULL_NAME_REDACTED>\3',
        ),
    ]

    @staticmethod
    def _mask_preview(raw_match: str) -> str:
        if len(raw_match) <= 8:
            return raw_match[:2] + "***"
        return raw_match[:4] + "..." + raw_match[-3:]

    def process(self, text: str) -> RedactionResult:
        findings: List[RedactionFinding] = []

        # 1. Check hard-block criteria first
        for category, pattern in self.BLOCK_PATTERNS:
            for match in pattern.finditer(text):
                findings.append(
                    RedactionFinding(
                        category=category,
                        severity="CRITICAL",
                        matched_preview=self._mask_preview(match.group(0)),
                        placeholder="BLOCKED_DO_NOT_SEND",
                    )
                )

        if findings:
            cats = sorted({f.category for f in findings})
            return RedactionResult(
                classification="BLOCKED",
                should_stop=True,
                sanitized_text="",
                findings=findings,
                reason=f"Pipeline stopped due to prohibited confidential/secret data: {', '.join(cats)}.",
            )

        # 2. Apply reversible placeholder redaction
        sanitized = text
        for category, severity, pattern, replacement in self.REDACT_RULES:
            matches = list(pattern.finditer(sanitized))
            if not matches:
                continue
            for m in matches:
                findings.append(
                    RedactionFinding(
                        category=category,
                        severity=severity,
                        matched_preview=self._mask_preview(m.group(0)),
                        placeholder=replacement if not replacement.startswith("\\") else f"<{category}_REDACTED>",
                    )
                )
            if category == "PII_CCCD":
                sanitized = re.sub(
                    r'("cccd"\s*:\s*")\d{12}(")',
                    r'\1<ID_NUMBER_REDACTED>\2',
                    sanitized,
                )
                sanitized = re.sub(
                    r'(\bCCCD\s*[:=]\s*)\d{12}\b',
                    r'\1<ID_NUMBER_REDACTED>',
                    sanitized,
                    flags=re.IGNORECASE,
                )
            else:
                sanitized = pattern.sub(replacement, sanitized)

        if findings:
            cats = sorted({f.category for f in findings})
            return RedactionResult(
                classification="REDACTED",
                should_stop=False,
                sanitized_text=sanitized,
                findings=findings,
                reason=f"Sanitized {len(findings)} sensitive item(s) across: {', '.join(cats)}.",
            )

        return RedactionResult(
            classification="SAFE",
            should_stop=False,
            sanitized_text=text,
            findings=[],
            reason="No sensitive data detected; safe to forward to prompt builder.",
        )
