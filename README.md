# Safe AI Coding Assistant Pipeline

> **NTU Internship 12/2026** — Pipeline CLI & Web an toàn cho các tác vụ hỗ trợ lập trình (debug, review, generate), ứng dụng đầy đủ kiến thức **Session 1–9** với bài toán chuẩn **Discount Calculator Test Oracle**.  
> **Nhóm thực hiện**: Nguyễn Thành Quý & Võ Chí Thông
> **Mentor hướng dẫn**: Nguyễn Thị Hoàng Ngọc
---

## 1. Kiến trúc hệ thống & Ánh xạ Session 1–9

```text
CLI / Web Request (debug | review | generate)
   │
   ▼
[Step 1] Input Guard (S1)          ── Token & context budget check
   │
   ▼
[Step 2] Classify & Redact (S3-S4) ── SAFE / REDACTED / BLOCKED
   │                                  └─ BLOCKED => STOP PIPELINE ngay (không gọi LLM)
   ▼
[Step 3-4] Prompt Builder &        ── Role / Context / Task + XML Delimiters
           Versioned Library (S7-S8)  >= 3 templates (debug, review, generate; v1.0.0 vs v2.0.0)
   │
   ▼
[Step 5] Multi-Model Runner (S2)   ── So sánh >= 2 models (Offline benchmark + Live API .env)
   │
   ▼
[Step 6] JSON Schema Validator (S9)── Bắt 4 lỗi: syntax, missing_field, enum, length
   │                                  └─ Invalid JSON => retry giới hạn (max 2) => REJECT
   ▼
[Step 7] QA/QC Gate (S5-S6)        ── Chạy Discount Test Oracle + phân loại Syntax/Logic
   │                                  └─ Quyết định 100% runs: ACCEPT / FIX / REJECT
   ▼
[Step 8] Audit & Attribution (S3)  ── Ghi reports/audit_log.jsonl + tự sinh toàn bộ reports/
```

### Quy tắc nghiệp vụ Discount Use Case (Test Oracle)
| Giá trị đơn hàng (VND) | Chiết khấu cơ bản | Cộng ngày lễ (01/01, 30/04, 01/05, 02/09) | Giới hạn & Làm tròn |
|---|---|---|---|
| `< 1.000.000` | `0%` | `0%` (không cộng) | Làm tròn xuống đến đồng (`ROUND_FLOOR`) |
| `1.000.000` đến `< 5.000.000` | `5%` | `+5%` (`10%`) | Trần tối đa `18%` |
| `5.000.000` đến `< 10.000.000` | `10%` | `+5%` (`15%`) | Trần tối đa `18%` |
| `>= 10.000.000` | `15%` | `+5%` → chặn trần `18%` | Giá trị âm → `ValueError` |

---

## 2. Cấu trúc kho mã nguồn

```text
Safe-AI-Pipeline/
├─ src/
│  ├─ guard/        # Step 1 (S1): Input Guard (token/context validation)
│  ├─ redact/       # Step 2 (S3-S4): Classify SAFE/REDACTED/BLOCKED + Redactor
│  ├─ prompt/       # Steps 3-4 (S7-S8): R/C/T Builder + Versioned Prompt Library
│  ├─ runner/       # Step 5 (S2): Multi-Model Runner (>= 2 models, Hybrid Offline + Live API)
│  ├─ validator/    # Step 6 (S9): JSON Schema Validator (4 lỗi + bounded retry -> Reject)
│  ├─ qa/           # Step 7 (S5-S6): Discount Oracle (Decimal) + QA/QC Gate
│  ├─ audit/        # Step 8 (S3): JSONL Audit Logger + AI Attribution
│  ├─ models.py     # Shared dataclasses
│  ├─ pipeline.py   # 8-step Orchestrator + Automated Report Generator
│  ├─ cli.py        # 1-command CLI
│  └─ web.py        # Lightweight local Web UI (Python stdlib http.server)
├─ prompts/         # >= 3 versioned prompt templates (debug, review, generate; v1.0.0 & v2.0.0)
├─ schemas/         # coding_output.schema.json
├─ samples/         # 100% mock data: 10 mẫu S4 + 4 mẫu lỗi JSON
├─ docs/            # Step 0: User stories & Backlog
├─ tests/           # Automated test suite (unittest / pytest compatible)
├─ reports/         # Bằng chứng do pipeline tự sinh (KHÔNG viết tay)
├─ .env.example     # Mẫu biến môi trường cho chế độ --live (không chứa secret)
└─ README.md
```

---

## 3. Cài đặt & Chạy nhanh (`clone repo -> run code -> run tests`)

Dự án xây dựng bằng **Python 3.10+ thuần thư viện chuẩn (0 external dependencies)** để chạy ổn định ngay sau khi clone:

```bash
git clone https://github.com/quy0358/Safe-AI-Pipeline.git
cd Safe-AI-Pipeline
```

### A. Chạy toàn bộ pipeline End-to-End bằng 1 lệnh duy nhất (tự sinh `reports/`)
```bash
python -m src.cli run-all
```
Lệnh trên tự động thực thi:
- Đủ **10 mẫu Redaction S4** (`M01`–`M10`) và chứng minh `M09`/`M10` (`BLOCKED`) dừng pipeline trước khi gọi LLM.
- Đủ **4 lỗi JSON** (`syntax`, `missing_field`, `enum`, `length`) và kiểm chứng **bounded retry → REJECT**.
- Đối chứng **Prompt Before (`v1.0.0`) vs After (`v2.0.0`)** và so sánh **`sim-claude-strict` vs `sim-gpt-structured`** trên Discount Use Case.
- Sinh đầy đủ bằng chứng trong `reports/`: `redaction_report.*`, `json_validation_report.*`, `model_comparison_report.*`, `qa_report.*`, `demo_scenarios_report.*` và `audit_log.jsonl`.

### B. Chạy 3 kịch bản Demo bắt buộc (`safe / redacted / blocked`)
```bash
python -m src.cli demo
```

### C. Chạy giao diện Web cục bộ (hỗ trợ cả Offline lẫn Live API)
```bash
python -m src.cli web --port 8000
# Mở trình duyệt tại http://127.0.0.1:8000
```
Trên giao diện Web, mặc định chạy **2 mô hình Offline** (không cần API key). Khi đã tạo `.env`, chỉ cần tích vào ô **`Live API (.env)`** để tự nạp 2 API thật và xem trực tiếp `Provider` cùng `Latency (ms)` trên từng thẻ kết quả.

### D. Chạy một yêu cầu tùy ý (Offline mặc định hoặc Live API miễn phí qua `.env`)
```bash
# Offline deterministic comparison (>= 2 models, không cần API key)
python -m src.cli run --task generate --input "Viết hàm calculate_discount đúng quy tắc bậc thang, holiday +5%, cap 18%, floor, báo lỗi số âm."

# Chế độ Live API với 2 nhà cung cấp miễn phí (copy .env.example -> .env trước; .env đã nằm trong .gitignore)
python -m src.cli run --task generate --input "Viết hàm calculate_discount đúng quy tắc bậc thang, ngày lễ 01/01 30/04 01/05 02/09 +5% cho đơn >=1tr, trần 18%, làm tròn xuống, số âm báo ValueError." --models gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b --live
```
Các tiền tố Live API được hỗ trợ sẵn trong `src/runner/model_runner.py`: `gemini:`, `groq:`, `openrouter:`, `openai:`, `anthropic:`.

### E. Chạy bộ kiểm thử tự động (Automated Test Suite — 17/17 PASS)
```bash
python -m unittest discover -s tests -v
```
Bộ kiểm thử gồm **17 bài test tự động** (bao phủ Input Guard, Redaction 10 mẫu S4, Prompt Library, 4 lỗi JSON + bounded retry, 15 ca biên Discount Oracle, End-to-End và test HTTP mock cho adapter `live-gemini` + `live-groq` nên chạy xanh 100% không cần API key).

---

## 4. Kiểm chứng đối chứng Live API (2 nhà cung cấp miễn phí)

Song song chế độ Offline tái lập mặc định, pipeline đã được chạy kiểm chứng trực tiếp trên **2 API miễn phí khác nhà cung cấp** cho bài toán chuẩn **Discount Test Oracle (15 ca biên)**:

| Mô hình Live API | Provider | Số lượt (Auto-Retry JSON) | Latency | JSON Valid | Discount Oracle | Quyết định |
|---|---|---|---|---|---|---|
| `gemini:gemini-3.5-flash-lite` | `live-gemini` | `2` (tự retry thành công lượt 2) | `6,245 ms` | `YES` | **15/15 PASS** | **ACCEPT** |
| `groq:openai/gpt-oss-120b` | `live-groq` | `1` (hợp lệ ngay lần đầu) | `2,487 ms` | `YES` | **15/15 PASS** | **ACCEPT** |

**Cải tiến phát hiện qua chạy API thật**:
- Lượt thử đầu phát hiện `prompts/generate.json` chưa nêu tường minh cấu trúc object `{"error_type", "reason"}` của mảng `findings` và kiểu tham số `order_date` hỗ trợ đồng thời `datetime.date` lẫn chuỗi `'dd/mm'` (khiến cả 2 mô hình đạt `10/15 FIX` do trượt 5 ca ngày lễ truyền `datetime.date`).
- Sau khi bổ sung rõ 2 ràng buộc này vào `prompts/*.json`, cả hai API thật đều đạt **`15/15 ACCEPT`**, đồng thời chứng minh vòng **bounded retry JSON** tự phục hồi thành công ngay trên phản hồi thực tế của Google Gemini.

---

## 5. AI Attribution

| Hạng mục | Chi tiết ghi nhận minh bạch |
|---|---|
| **Công cụ sử dụng** | Antigravity AI coding assistant (dùng để gợi ý cấu trúc mô đun, sinh bộ khung mã mẫu và hỗ trợ rà soát kịch bản kiểm thử); các mô hình đối chứng nội bộ (`sim-claude-strict`, `sim-gpt-structured`) và adapter Live API đã kiểm chứng với Google Gemini, Groq cùng hỗ trợ OpenRouter/OpenAI/Anthropic. |
| **Mục đích sử dụng** | Hỗ trợ phác thảo kiến trúc 8 bước pipeline, chuẩn hóa schema JSON, tăng tốc viết bộ test biên và tài liệu hướng dẫn. |
| **Phần người viết / kiểm duyệt & chỉnh sửa** | Nguyễn Thành Quý và Võ Chí Thông tự xây dựng yêu cầu bài toán từ tài liệu thực tập, tái sử dụng và chuẩn hóa bộ 10 mẫu mock S4, tự thiết kế và đối chiếu công thức Discount Oracle bằng `Decimal` + `ROUND_FLOOR`, rà soát quy tắc Redaction/Blocked, phân tích kết quả so sánh mô hình, tự kiểm thử trực tiếp 2 API miễn phí thật (Google Gemini & Groq) để siết đặc tả prompt, và chạy xác thực 100% bộ **17/17** unit/integration tests trên môi trường cục bộ. Toàn bộ dữ liệu trong kho là **100% mock data**, tuyệt đối không có thông tin mật hay khóa API thật. |
