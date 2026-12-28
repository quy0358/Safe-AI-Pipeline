# Step 0: Requirements, User Stories & Project Backlog

**Dự án**: Safe AI Coding Assistant Pipeline (NTU Internship 12/2026)  
**Nhóm thực hiện**: Nguyễn Thành Quý & Võ Chí Thông  
**Mục tiêu**: Xây dựng pipeline CLI & Web an toàn, có kiểm chứng tự động cho 3 tác vụ coding (`debug`, `review`, `generate`), áp dụng trọn bộ kiến thức Session 1–9 với bài toán chuẩn **Discount Calculator Oracle**.

---

## 1. User Stories

| ID | Vai trò | Nhu cầu (User Story) | Tiêu chí nghiệm thu (Acceptance Criteria) |
|---|---|---|---|
| **US-01** | Developer | Tôi muốn gửi yêu cầu `debug`, `review`, `generate` qua CLI hoặc Web UI và được kiểm tra giới hạn token/context trước khi gọi AI. | Input Guard ước lượng token, chặn input rỗng hoặc vượt ngưỡng context window (S1). |
| **US-02** | Security Reviewer | Tôi muốn hệ thống tự động phân loại rủi ro (`SAFE` / `REDACTED` / `BLOCKED`), ẩn danh bí mật/PII trước khi gửi AI và dừng ngay nếu gặp dữ liệu cấm tuyệt đối. | Kiểm thử đạt đủ 10 mẫu mock S4; mẫu `BLOCKED` dừng pipeline ngay và không gọi LLM (S3, S4). |
| **US-03** | Prompt Engineer | Tôi muốn sử dụng bộ thư viện prompt có đánh phiên bản theo cấu trúc Role / Context / Task kèm XML delimiters và so sánh Before/After. | Có tối thiểu 3 mẫu versioned (`debug`, `review`, `generate`) và bằng chứng đối chứng Before/After (S7, S8). |
| **US-04** | Tech Lead | Tôi muốn chạy cùng một yêu cầu trên ít nhất 2 mô hình AI để so sánh chất lượng, độ tuân thủ định dạng và độ chính xác logic. | Model Runner so sánh `>= 2` mô hình và tự động xuất `reports/model_comparison_report.*` (S2). |
| **US-05** | Backend Engineer | Tôi muốn mọi đầu ra từ LLM đều là JSON hợp lệ theo Schema và tự động retry có giới hạn trước khi Reject nếu đầu ra lỗi. | Validator bắt đủ 4 lỗi (`syntax`, `missing_field`, `enum`, `length`), retry tối đa 2 lần rồi `REJECT` (S9). |
| **US-06** | QA/QC Engineer | Tôi muốn code do AI sinh ra cho bài toán Discount phải được thực thi thực tế trên bộ Test Oracle đầy đủ các ca biên, phân loại lỗi `Syntax`/`Logic` và ra quyết định `Accept / Fix / Reject`. | Phủ 100% mốc `999.999`, `1tr`, `5tr`, `10tr`, 4 ngày lễ, `cap 18%`, làm tròn xuống, số âm; 100% lượt chạy có QA decision (S5, S6). |
| **US-07** | Auditor / Mentor | Tôi muốn mọi lượt chạy pipeline đều sinh audit log kèm thông tin AI Attribution và toàn bộ báo cáo bằng chứng trong `reports/` do pipeline tự tạo. | 1 lệnh duy nhất sinh đủ 5 báo cáo trong `reports/` + `audit_log.jsonl` kèm Tool, model, purpose, phần người viết/sửa (S3). |

---

## 2. Backlog theo 3 Phase

- **Phase 1 (Input, Security & Prompt Foundation)**: US-01, US-02, US-03 — Milestone: `input -> redact -> standard prompt`.
- **Phase 2 (Prompt Library, Multi-Model Runner & JSON Validation)**: US-03, US-04, US-05 — Milestone: `end-to-end run + valid JSON + bounded retry`.
- **Phase 3 (QA/QC Gate, Audit/Attribution, Automated Tests & Demo)**: US-06, US-07 — Milestone: `README + automated test suite + pipeline-generated reports/ + 3-scenario demo`.
