# Ghi chú so sánh model (Track B)

`sim-claude-strict` và `sim-gpt-structured` là **mô phỏng viết cứng** trong
`src/runner/model_runner.py`, không phải Claude hay GPT thật. Kết quả của chúng chỉ
chứng minh pipeline xử lý đúng (retry, ACCEPT, FIX, REJECT), không đánh giá chất lượng model.
Muốn so sánh model thật phải chạy với `--live` và API key trong `.env`.
