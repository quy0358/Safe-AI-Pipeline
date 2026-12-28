"""Step 5: Multi-Model Runner — Reproducible Offline Benchmark Models + Optional Live API Adapters."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict
from src.guard.input_guard import InputGuard
from src.models import ModelResponse


def load_dotenv(env_path: Path | None = None, override: bool = False) -> Dict[str, str]:
    """Lightweight .env loader without external dependencies."""
    path = env_path or (Path(__file__).resolve().parents[2] / ".env")
    loaded: Dict[str, str] = {}
    if not path.exists():
        return loaded
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if not k:
            continue
        if k.endswith("_API_KEY") and not _is_real_key(v):
            continue
        if override or k not in os.environ:
            os.environ[k] = v
            loaded[k] = v
    return loaded


def _is_real_key(value: str) -> bool:
    v = (value or "").strip()
    if not v or len(v) < 10:
        return False
    upper = v.upper()
    return not (upper.startswith("YOUR_") or upper.startswith("DAN_KEY_") or "REPLACE_ME" in upper)


# --- Reference code snippets emitted by offline benchmark profiles ---
PERFECT_DISCOUNT_CODE = """from datetime import date, datetime
from decimal import Decimal, ROUND_FLOOR
import math

HOLIDAYS = ("01/01", "30/04", "01/05", "02/09")

def calculate_discount(order_value, order_date="15/06") -> int:
    if isinstance(order_value, bool) or not isinstance(order_value, (int, float, Decimal)):
        raise TypeError("order_value must be numeric")
    if isinstance(order_value, float) and (math.isnan(order_value) or math.isinf(order_value)):
        raise ValueError("order_value cannot be NaN or infinity")
    amount = Decimal(str(order_value))
    if amount < 0:
        raise ValueError("order_value cannot be negative")
    if isinstance(order_date, (date, datetime)):
        day_month = order_date.strftime("%d/%m")
    elif isinstance(order_date, str):
        day_month = order_date.strip()[:5]
    else:
        raise TypeError("order_date must be date or dd/mm string")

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
"""

# Realistic AI logic-bug code (like Session 5): forgets 18% cap on >=10tr holiday (gives 20%) & applies +5% on <1tr holiday
BUGGY_LOGIC_DISCOUNT_CODE = """from datetime import date, datetime

HOLIDAYS = ("01/01", "30/04", "01/05", "02/09")

def calculate_discount(order_value, order_date="15/06") -> int:
    if order_value < 0:
        raise ValueError("Negative order value")
    day_month = order_date.strftime("%d/%m") if isinstance(order_date, (date, datetime)) else str(order_date)[:5]
    if order_value < 1_000_000:
        rate = 0.0
    elif order_value < 5_000_000:
        rate = 0.05
    elif order_value < 10_000_000:
        rate = 0.10
    else:
        rate = 0.15
    if day_month in HOLIDAYS:
        rate += 0.05  # BUG 1: adds 5% even when < 1tr; BUG 2: missing 18% cap (reaches 20%)
    return int(order_value * rate)
"""

FIXED_BINARY_SEARCH_CODE = """def binary_search(arr, target):
    l, r = 0, len(arr) - 1
    while l <= r:
        mid = (l + r) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            l = mid + 1
        else:
            r = mid - 1
    return -1
"""

FIXED_API_CLIENT_CODE = """import json
import os
import urllib.request

def fetch_orders(url: str, timeout_sec: float = 5.0) -> dict:
    token = os.environ.get("API_BEARER_TOKEN", "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"HTTP error {resp.status}")
        return json.loads(resp.read().decode("utf-8"))
"""

FIXED_SQL_REVIEW_CODE = """-- Create index on (customer_email_lower, created_at DESC) and avoid leading wildcard
SELECT id, customer_id, total_amount, created_at
FROM orders
WHERE customer_email = $1 OR customer_phone = $2
ORDER BY created_at DESC
LIMIT 100;
"""

FIXED_PAYMENT_LOG_PARSER = """import json

def should_retry_payment(raw_json: str) -> dict:
    payload = json.loads(raw_json)
    code = str(payload.get("error_code", ""))
    retryable = bool(payload.get("retryable", False)) and code.startswith("ERR_5")
    return {"error_code": code, "should_retry": retryable}
"""


class ModelRunner:
    """
    Executes prompts across >= 2 models for side-by-side comparison.
    Supported offline deterministic models (default, 0 dependencies, 0 API keys required):
      - `sim-claude-strict`   : High schema compliance + accurate Decimal Discount logic (ACCEPT).
      - `sim-gpt-structured`  : Realistic behavior — emits ```json fence on attempt 1 (triggers
                                bounded retry recovery on attempt 2) and shows subtle Discount logic
                                defect (triggers QA/QC FIX decision) for genuine benchmark contrast.
      - `sim-flaky-json`      : Always returns malformed JSON (tests bounded retry -> REJECT gate).
      - `sim-weak-before`     : Simulates verbose prose response when fed a v1.0.0 Weak Prompt.
    Supported live API prefixes (when `live_mode=True` and `.env` is configured):
      - `gemini:<model>`      (Google Gemini REST API - Free tier supported)
      - `groq:<model>`        (Groq OpenAI-compatible API - Free tier supported)
      - `openrouter:<model>`  (OpenRouter OpenAI-compatible API - :free models supported)
      - `openai:<model>`      (OpenAI / custom OPENAI_BASE_URL / Ollama)
      - `anthropic:<model>`   (Anthropic Messages API)
    """

    def __init__(self) -> None:
        load_dotenv()

    def configured_live_models(self) -> list[str]:
        """Return list of live model specs configured in local .env (falls back to OS env)."""
        env_file_vars = load_dotenv(override=True)
        source = env_file_vars if any(k.endswith("_API_KEY") for k in env_file_vars) else os.environ
        ready: list[str] = []
        if _is_real_key(source.get("GEMINI_API_KEY", "")):
            ready.append(f"gemini:{source.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')}")
        if _is_real_key(source.get("GROQ_API_KEY", "")):
            ready.append(f"groq:{source.get('GROQ_MODEL', 'openai/gpt-oss-120b')}")
        if _is_real_key(source.get("OPENROUTER_API_KEY", "")):
            ready.append(f"openrouter:{source.get('OPENROUTER_MODEL', 'openrouter/free')}")
        if _is_real_key(source.get("OPENAI_API_KEY", "")):
            ready.append(f"openai:{source.get('OPENAI_MODEL', 'gpt-4o-mini')}")
        if _is_real_key(source.get("ANTHROPIC_API_KEY", "")):
            ready.append(f"anthropic:{source.get('ANTHROPIC_MODEL', 'claude-3-5-sonnet-latest')}")
        return ready

    def run(
        self,
        model_name: str,
        task: str,
        prompt_text: str,
        attempt: int = 1,
        prompt_version: str = "v2.0.0",
        live_mode: bool = False,
    ) -> ModelResponse:
        t0 = time.perf_counter()
        if live_mode and ":" in model_name:
            load_dotenv(override=True)
            provider, raw_text = self._call_live_api(model_name, prompt_text)
            live_flag = True
        else:
            provider, raw_text = self._simulate_model(model_name, task, prompt_text, attempt, prompt_version)
            live_flag = False
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return ModelResponse(
            model_name=model_name,
            provider=provider,
            attempt=attempt,
            raw_output=raw_text,
            latency_ms=elapsed_ms,
            estimated_output_tokens=InputGuard.estimate_tokens(raw_text),
            live_call=live_flag,
        )

    def _simulate_model(
        self, model_name: str, task: str, prompt_text: str, attempt: int, prompt_version: str
    ) -> tuple[str, str]:
        # Inspect user payload inside XML input tags (avoid false matches from prompt template header)
        payload_part = prompt_text
        for tag in ("<spec_input>", "<code_input>", "<review_target>"):
            if tag in prompt_text:
                payload_part = prompt_text.split(tag, 1)[1]
                break
        lower_payload = payload_part.lower()
        is_payment_log = "err_504_gateway" in lower_payload
        is_discount = (not is_payment_log) and any(
            k in lower_payload for k in ("discount", "chiết khấu", "18%", "calculate_discount")
        )
        is_binary_search = "binary_search" in lower_payload
        is_sql = "select *" in lower_payload or "postgresql" in lower_payload
        is_api_hang = "urllib" in lower_payload or "requests" in lower_payload or "<api_key_redacted>" in lower_payload

        # Weak prompt (v1.0.0) naturally produces unstructured conversational text
        if prompt_version == "v1.0.0" or model_name == "sim-weak-before":
            prose = (
                "Chào bạn! Dưới đây là câu trả lời tham khảo cho yêu cầu của bạn.\n"
                "```python\n"
                "def draft_solution(x):\n    return x\n"
                "```\n"
                "Bạn có thể chỉnh sửa thêm tùy theo dự án nhé!"
            )
            return ("offline-simulator", prose)

        # Dedicated model for verifying bounded retry -> REJECT gate
        if model_name == "sim-flaky-json":
            return ("offline-simulator", "```json\n{\"task\": \"generate\", \"summary\": \"Broken output\"\n```")

        # Model A: sim-claude-strict — clean JSON first try & exact Decimal business logic
        if model_name == "sim-claude-strict":
            if task == "generate" and is_discount:
                payload = {
                    "task": "generate",
                    "summary": "Sinh hàm calculate_discount dùng Decimal, chặn số âm và trần 18%.",
                    "severity": "LOW",
                    "findings": [
                        {"error_type": "NONE", "reason": "Áp dụng Decimal ROUND_FLOOR chính xác mọi ca biên và ngày lễ."}
                    ],
                    "code": PERFECT_DISCOUNT_CODE.strip(),
                    "confidence": 0.96,
                }
            elif task == "generate" and is_payment_log:
                payload = {
                    "task": "generate",
                    "summary": "Sinh hàm kiểm tra log lỗi thanh toán và cờ retry an toàn.",
                    "severity": "LOW",
                    "findings": [
                        {"error_type": "NONE", "reason": "Tách trường error_code và retryable từ JSON đã ẩn danh PII."}
                    ],
                    "code": FIXED_PAYMENT_LOG_PARSER.strip(),
                    "confidence": 0.93,
                }
            elif task == "debug" and is_binary_search:
                payload = {
                    "task": "debug",
                    "summary": "Sửa lỗi vòng lặp vô hạn bằng cách cập nhật l = mid + 1.",
                    "severity": "HIGH",
                    "findings": [
                        {"error_type": "LOGIC", "reason": "Gán l = mid gây kẹt vòng lặp vô hạn khi còn 2 phần tử."}
                    ],
                    "code": FIXED_BINARY_SEARCH_CODE.strip(),
                    "confidence": 0.97,
                }
            elif task == "debug" and is_api_hang:
                payload = {
                    "task": "debug",
                    "summary": "Bổ sung timeout 5 giây, đọc khóa từ biến môi trường và kiểm tra HTTP.",
                    "severity": "HIGH",
                    "findings": [
                        {"error_type": "SECURITY", "reason": "Không dán cứng khóa bí mật, chuyển sang đọc biến môi trường."},
                        {"error_type": "LOGIC", "reason": "Thiếu tham số timeout khiến kết nối treo vô thời hạn."},
                    ],
                    "code": FIXED_API_CLIENT_CODE.strip(),
                    "confidence": 0.94,
                }
            elif task == "review" and is_sql:
                payload = {
                    "task": "review",
                    "summary": "Tối ưu truy vấn tránh Full Table Scan và thay bằng truy vấn tham số hóa.",
                    "severity": "HIGH",
                    "findings": [
                        {"error_type": "LOGIC", "reason": "Hàm LOWER và LIKE đầu % vô hiệu hóa chỉ mục B-Tree."},
                        {"error_type": "SECURITY", "reason": "Dùng placeholder tham số hóa và bỏ SELECT * tránh lộ cột thừa."},
                    ],
                    "code": FIXED_SQL_REVIEW_CODE.strip(),
                    "confidence": 0.92,
                }
            else:
                payload = {
                    "task": task,
                    "summary": f"Hoàn tất xử lý tác vụ {task} đúng cấu trúc JSON trên dữ liệu an toàn.",
                    "severity": "LOW",
                    "findings": [
                        {"error_type": "NONE", "reason": "Không phát hiện lỗ hổng nghiêm trọng trên đầu vào đã chuẩn hóa."}
                    ],
                    "code": "def verified_helper(value: int) -> int:\n    return max(0, int(value))",
                    "confidence": 0.91,
                }
            return ("offline-sim-anthropic", json.dumps(payload, ensure_ascii=False))

        # Model B: sim-gpt-structured — realistic contrast:
        #   - On attempt 1 for generate/discount, wraps JSON in ```json fence -> validator catches syntax
        #     error and triggers retry -> attempt 2 emits pure JSON with subtle Discount logic bugs
        #     (missing 18% cap & holiday <1tr bug) -> QA Gate catches LOGIC errors and marks FIX!
        if model_name == "sim-gpt-structured":
            if task == "generate" and is_discount:
                payload = {
                    "task": "generate",
                    "summary": "Sinh hàm calculate_discount tính chiết khấu theo bậc và ngày lễ.",
                    "severity": "MEDIUM",
                    "findings": [
                        {"error_type": "NONE", "reason": "Cài đặt các mốc 0%, 5%, 10%, 15% và cộng thưởng ngày lễ."}
                    ],
                    "code": BUGGY_LOGIC_DISCOUNT_CODE.strip(),
                    "confidence": 0.84,
                }
                raw_json = json.dumps(payload, ensure_ascii=False)
                if attempt == 1:
                    # Demonstrate real-world ```json wrapper caught by Step 6 & auto-retried!
                    return ("offline-sim-openai", f"```json\n{raw_json}\n```")
                return ("offline-sim-openai", raw_json)

            if task == "debug" and is_binary_search:
                payload = {
                    "task": "debug",
                    "summary": "Cập nhật l = mid + 1 để thoát vòng lặp vô hạn trong binary_search.",
                    "severity": "HIGH",
                    "findings": [
                        {"error_type": "LOGIC", "reason": "Thiếu +1 ở nhánh phải khiến phạm vi tìm kiếm không thu hẹp."}
                    ],
                    "code": FIXED_BINARY_SEARCH_CODE.strip(),
                    "confidence": 0.90,
                }
                return ("offline-sim-openai", json.dumps(payload, ensure_ascii=False))

            payload = {
                "task": task,
                "summary": f"Đã phân tích tác vụ {task} và trả về đề xuất theo chuẩn JSON.",
                "severity": "MEDIUM",
                "findings": [
                    {"error_type": "LOGIC", "reason": "Cần kiểm thử thêm các giá trị biên trước khi đưa lên Production."}
                ],
                "code": FIXED_API_CLIENT_CODE.strip() if is_api_hang else "def helper_v2(x: int) -> int:\n    return x",
                "confidence": 0.85,
            }
            return ("offline-sim-openai", json.dumps(payload, ensure_ascii=False))

        # Generic fallback simulator
        payload = {
            "task": task,
            "summary": f"Đầu ra mô phỏng cho mô hình {model_name} trên tác vụ {task}.",
            "severity": "LOW",
            "findings": [{"error_type": "NONE", "reason": "Kiểm tra cấu trúc cơ bản hợp lệ."}],
            "code": "def placeholder_ok():\n    return True",
            "confidence": 0.80,
        }
        return ("offline-simulator", json.dumps(payload, ensure_ascii=False))

    def _post_json(self, url: str, headers: Dict[str, str], body_dict: Dict[str, object], provider: str) -> Dict[str, object]:
        req_headers = {"User-Agent": "Safe-AI-Pipeline/1.0", "Content-Type": "application/json"}
        req_headers.update(headers)
        req = urllib.request.Request(
            url,
            data=json.dumps(body_dict).encode("utf-8"),
            headers=req_headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                detail = str(exc.reason)
            raise RuntimeError(f"Live API '{provider}' failed with HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Live API '{provider}' network error: {exc.reason}") from exc

    def _call_live_api(self, model_spec: str, prompt_text: str) -> tuple[str, str]:
        provider, model_id = model_spec.split(":", 1)
        provider = provider.lower().strip()
        model_id = model_id.strip()

        if provider in ("openai", "groq", "openrouter"):
            if provider == "groq":
                api_key = os.environ.get("GROQ_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
                base_url = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
                extra_headers: Dict[str, str] = {}
            elif provider == "openrouter":
                api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
                base_url = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
                extra_headers = {
                    "HTTP-Referer": "https://github.com/quy0358/Safe-AI-Pipeline",
                    "X-Title": "Safe AI Coding Assistant Pipeline",
                }
            else:
                api_key = os.environ.get("OPENAI_API_KEY", "")
                base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
                extra_headers = {}

            if not _is_real_key(api_key):
                raise RuntimeError(
                    f"Missing valid API key for '{provider}' in .env (set {provider.upper()}_API_KEY)."
                )
            headers = {"Authorization": f"Bearer {api_key}", **extra_headers}
            data = self._post_json(
                f"{base_url}/chat/completions",
                headers,
                {
                    "model": model_id,
                    "temperature": 0,
                    "messages": [{"role": "user", "content": prompt_text}],
                },
                provider,
            )
            return (f"live-{provider}", data["choices"][0]["message"]["content"])

        if provider == "anthropic":
            api_key = os.environ.get("ANTHROPIC_API_KEY", "")
            base_url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1").rstrip("/")
            if not _is_real_key(api_key):
                raise RuntimeError("Missing valid ANTHROPIC_API_KEY in .env for live Anthropic call.")
            data = self._post_json(
                f"{base_url}/messages",
                {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                {
                    "model": model_id,
                    "max_tokens": 1200,
                    "temperature": 0,
                    "messages": [{"role": "user", "content": prompt_text}],
                },
                provider,
            )
            return ("live-anthropic", data["content"][0]["text"])

        if provider == "gemini":
            api_key = os.environ.get("GEMINI_API_KEY", "")
            if not _is_real_key(api_key):
                raise RuntimeError("Missing valid GEMINI_API_KEY in .env for live Gemini call.")
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_id}:generateContent?key={api_key}"
            )
            data = self._post_json(
                url,
                {},
                {
                    "contents": [{"parts": [{"text": prompt_text}]}],
                    "generationConfig": {"temperature": 0},
                },
                provider,
            )
            return ("live-gemini", data["candidates"][0]["content"]["parts"][0]["text"])

        raise ValueError(
            f"Unsupported live provider '{provider}'. Use gemini:, groq:, openrouter:, openai:, or anthropic:."
        )
