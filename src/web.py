"""Lightweight Zero-Dependency Web UI for Safe AI Coding Assistant Pipeline."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from src.models import CodingRequest
from src.pipeline import SafeAIPipeline

PIPELINE = SafeAIPipeline()

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Safe AI Coding Assistant Pipeline</title>
  <style>
    :root { --navy:#1b365d; --blue:#2c5e8a; --bg:#0f172a; --card:#1e293b; --text:#e2e8f0; --muted:#94a3b8; --ok:#22c55e; --warn:#f59e0b; --err:#ef4444; }
    * { box-sizing: border-box; font-family: 'Segoe UI', system-ui, sans-serif; }
    body { margin:0; background:var(--bg); color:var(--text); }
    header { background:linear-gradient(135deg, var(--navy), var(--blue)); padding:18px 28px; border-bottom:1px solid #334155; }
    header h1 { margin:0; font-size:20px; }
    header p { margin:4px 0 0; color:#cbd5e1; font-size:13px; }
    main { max-width:1100px; margin:20px auto; padding:0 16px 40px; display:grid; gap:16px; }
    .card { background:var(--card); border:1px solid #334155; border-radius:10px; padding:16px; }
    .row { display:flex; gap:12px; flex-wrap:wrap; align-items:center; margin-bottom:12px; }
    select, input, textarea { background:#0f172a; color:var(--text); border:1px solid #475569; border-radius:6px; padding:8px 10px; font-size:13px; }
    textarea { width:100%; min-height:130px; font-family: Consolas, monospace; }
    button { background:#2563eb; color:#fff; border:none; border-radius:6px; padding:9px 14px; font-weight:600; cursor:pointer; font-size:13px; }
    button.secondary { background:#334155; }
    button.preset { background:#0f766e; font-size:12px; padding:6px 10px; }
    button.preset.warn { background:#b45309; }
    button.preset.danger { background:#b91c1c; }
    .badge { display:inline-block; padding:3px 9px; border-radius:999px; font-size:12px; font-weight:700; }
    .ACCEPT, .SAFE { background:#14532d; color:#86efac; }
    .FIX, .REDACTED { background:#78350f; color:#fde68a; }
    .REJECT, .BLOCKED { background:#7f1d1d; color:#fca5a5; }
    pre { background:#020617; border:1px solid #334155; border-radius:6px; padding:12px; overflow:auto; font-size:12px; white-space:pre-wrap; }
    .grid2 { display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:12px; }
  </style>
</head>
<body>
  <header>
    <h1>Safe AI Coding Assistant Pipeline</h1>
    <p>NTU Internship 12/2026 · Guard → Classify &amp; Redact → R/C/T Prompt → Multi-Model → JSON Schema → QA/QC Gate → Audit</p>
  </header>
  <main>
    <section class="card">
      <div class="row">
        <label>Tác vụ:
          <select id="task">
            <option value="generate">generate (Discount Oracle)</option>
            <option value="debug">debug</option>
            <option value="review">review</option>
          </select>
        </label>
        <label>Prompt version:
          <select id="version">
            <option value="v2.0.0">v2.0.0 (R/C/T + JSON)</option>
            <option value="v1.0.0">v1.0.0 (Weak Before)</option>
          </select>
        </label>
        <label>Models:
          <input id="models" value="sim-claude-strict,sim-gpt-structured" size="38" />
        </label>
        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px">
          <input type="checkbox" id="liveMode" onchange="toggleLiveMode()" />
          <span>Live API (.env)</span>
        </label>
        <span id="liveHint" style="font-size:12px;color:var(--muted)"></span>
      </div>
      <div class="row">
        <span style="font-size:12px;color:var(--muted)">Demo nhanh 3 kịch bản:</span>
        <button class="preset" onclick="loadPreset('safe')">1. SAFE (Discount Oracle)</button>
        <button class="preset warn" onclick="loadPreset('redacted')">2. REDACTED (API Key + PII)</button>
        <button class="preset danger" onclick="loadPreset('blocked')">3. BLOCKED (Confidential)</button>
      </div>
      <textarea id="userInput" placeholder="Nhập yêu cầu coding hoặc chọn 1 trong 3 kịch bản demo..."></textarea>
      <div class="row" style="margin-top:12px;margin-bottom:0">
        <button onclick="runPipeline()">Chạy Pipeline</button>
        <button class="secondary" onclick="runAll()">Chạy Full Benchmark &amp; Sinh reports/</button>
      </div>
    </section>
    <section class="card" id="resultBox" style="display:none">
      <div id="summaryHeader"></div>
      <div class="grid2" id="modelsGrid" style="margin-top:12px"></div>
      <h3 style="margin:14px 0 6px;font-size:14px">Chi tiết Audit Record (JSON)</h3>
      <pre id="rawJson"></pre>
    </section>
  </main>
  <script>
    const PRESETS = {
      safe: { task: 'generate', text: 'Viết hàm Python calculate_discount(order_value, order_date) tính chiết khấu bậc thang: <1tr 0%, 1-<5tr 5%, 5-<10tr 10%, >=10tr 15%; ngày lễ 01/01, 30/04, 01/05, 02/09 cộng 5% cho đơn >=1tr; trần tối đa 18%; làm tròn xuống đến đồng; báo ValueError nếu số âm.' },
      redacted: { task: 'debug', text: "Sửa đoạn code gọi API bị treo:\nAPI_KEY = 'sk-live-mock998877665544'\nheaders = {'Authorization': 'Bearer eyJhbGciOiJIUzI1NiJ9.mocktokenpayload123'}\nemail = 'minh.nguyen@novapay.vn'" },
      blocked: { task: 'review', text: 'CONFIDENTIAL - TÀI LIỆU MẬT: Review kiến trúc lõi chống gian lận cùng ROOT_MASTER_KEY=mk_mock_root_0001.' }
    };
    let LIVE_DEFAULTS = ['gemini:gemini-3.5-flash-lite', 'groq:openai/gpt-oss-120b'];
    async function loadConfig() {
      try {
        const res = await fetch('/api/config');
        const cfg = await res.json();
        if (cfg.live_models && cfg.live_models.length) {
          LIVE_DEFAULTS = cfg.live_models;
          document.getElementById('liveHint').textContent = `(.env sẵn sàng: ${cfg.live_models.length} API)`;
          document.getElementById('liveHint').style.color = '#86efac';
        } else {
          document.getElementById('liveHint').textContent = '(chưa cấu hình key trong .env)';
        }
      } catch (e) {}
    }
    loadConfig();
    function toggleLiveMode() {
      const live = document.getElementById('liveMode').checked;
      document.getElementById('models').value = live ? LIVE_DEFAULTS.join(',') : 'sim-claude-strict,sim-gpt-structured';
    }
    function loadPreset(k) {
      document.getElementById('task').value = PRESETS[k].task;
      document.getElementById('userInput').value = PRESETS[k].text;
    }
    loadPreset('safe');
    async function runPipeline() {
      const body = {
        task: document.getElementById('task').value,
        prompt_version: document.getElementById('version').value,
        models: document.getElementById('models').value.split(',').map(s => s.trim()).filter(Boolean),
        live_mode: document.getElementById('liveMode').checked,
        user_input: document.getElementById('userInput').value
      };
      document.getElementById('resultBox').style.display = 'block';
      document.getElementById('summaryHeader').innerHTML = '<strong>Đang chạy Pipeline...</strong>';
      document.getElementById('modelsGrid').innerHTML = '';
      const res = await fetch('/api/run', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) });
      const data = await res.json();
      if (!res.ok || data.error) {
        document.getElementById('summaryHeader').innerHTML = `<span class="badge REJECT">ERROR</span> <span style="color:#fca5a5">${data.error || 'Request failed'}</span>`;
        document.getElementById('rawJson').textContent = JSON.stringify(data, null, 2);
        return;
      }
      document.getElementById('summaryHeader').innerHTML =
        `<strong>Run:</strong> ${data.run_id} &nbsp;|&nbsp; ` +
        `<strong>Redaction:</strong> <span class="badge ${data.redaction.classification}">${data.redaction.classification}</span> &nbsp;|&nbsp; ` +
        `<strong>Overall:</strong> <span class="badge ${data.overall_decision}">${data.overall_decision}</span>` +
        `<p style="color:#94a3b8;font-size:13px;margin:8px 0 0">${data.redaction.reason}</p>`;
      const grid = document.getElementById('modelsGrid');
      grid.innerHTML = (data.model_outcomes || []).map(m =>
        `<div class="card" style="background:#0f172a">` +
        `<div style="display:flex;justify-content:space-between;align-items:center"><strong>${m.model_name}</strong><span class="badge ${m.final_decision}">${m.final_decision}</span></div>` +
        `<p style="font-size:12px;color:#93c5fd;margin:4px 0">Provider: ${m.provider} | Latency: ${m.latency_ms_total} ms</p>` +
        `<p style="font-size:12px;color:#94a3b8;margin:4px 0">Attempts: ${m.attempts_used} | JSON Valid: ${m.validation.valid} | QA: ${m.qa.error_category} (${m.qa.logic_tests_passed}/${m.qa.logic_tests_total})</p>` +
        `<p style="font-size:12px;margin:4px 0">${m.qa.rationale}</p>` +
        `</div>`
      ).join('') || '<p style="color:#fca5a5;font-size:13px">Pipeline đã dừng trước bước gọi LLM để bảo vệ dữ liệu.</p>';
      document.getElementById('rawJson').textContent = JSON.stringify(data, null, 2);
    }
    async function runAll() {
      const res = await fetch('/api/run-all', { method:'POST' });
      const data = await res.json();
      document.getElementById('resultBox').style.display = 'block';
      document.getElementById('summaryHeader').innerHTML = `<strong>Full Benchmark Completed!</strong> Audit entries: ${data.audit_entries_count} | Reports saved in <code>${data.reports_dir}</code>`;
      document.getElementById('modelsGrid').innerHTML = '';
      document.getElementById('rawJson').textContent = JSON.stringify(data, null, 2);
    }
  </script>
</body>
</html>
"""


class PipelineRequestHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, content_type: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send(200, "text/html; charset=utf-8", HTML_PAGE.encode("utf-8"))
        elif self.path == "/api/health":
            self._send(200, "application/json", json.dumps({"status": "ok"}).encode("utf-8"))
        elif self.path == "/api/config":
            live_models = PIPELINE.runner.configured_live_models()
            self._send(
                200,
                "application/json",
                json.dumps({"live_ready": len(live_models) > 0, "live_models": live_models}).encode("utf-8"),
            )
        else:
            self._send(404, "application/json", json.dumps({"error": "Not found"}).encode("utf-8"))

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        if self.path == "/api/run":
            try:
                body = json.loads(raw.decode("utf-8"))
                req = CodingRequest(
                    request_id="WEB-REQ",
                    task=body.get("task", "generate"),
                    user_input=body.get("user_input", ""),
                    prompt_version=body.get("prompt_version", "v2.0.0"),
                    models=body.get("models") or ["sim-claude-strict", "sim-gpt-structured"],
                    live_mode=bool(body.get("live_mode", False)),
                )
                rec = PIPELINE.run(req, log_audit=True)
                self._send(200, "application/json; charset=utf-8", json.dumps(rec.to_dict(), ensure_ascii=False).encode("utf-8"))
            except Exception as exc:
                self._send(400, "application/json; charset=utf-8", json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8"))
        elif self.path == "/api/run-all":
            summary = PIPELINE.run_full_benchmark(reset_audit=True)
            self._send(200, "application/json; charset=utf-8", json.dumps(summary, ensure_ascii=False).encode("utf-8"))
        else:
            self._send(404, "application/json", json.dumps({"error": "Not found"}).encode("utf-8"))


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    server = HTTPServer((host, port), PipelineRequestHandler)
    print(f"Safe AI Pipeline Web UI running at http://{host}:{port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()
