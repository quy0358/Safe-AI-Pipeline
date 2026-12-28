"""1-Command CLI Entry Point for Safe AI Coding Assistant Pipeline."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from src.models import CodingRequest
from src.pipeline import SafeAIPipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="safe-ai-pipeline",
        description="Safe AI Coding Assistant Pipeline (Guard -> Redact -> R/C/T Prompt -> Multi-Model -> JSON Validator -> QA/QC -> Audit)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. Single-command full benchmark + evidence generation
    sub.add_parser(
        "run-all",
        help="Run full end-to-end benchmark (10 S4 samples, 4 JSON errors, Before/After, Discount Oracle, 3 Demo scenarios) and generate reports/.",
    )

    # 2. Run a single developer coding request
    p_run = sub.add_parser("run", help="Run a single coding request through the 8-step pipeline.")
    p_run.add_argument("--task", choices=["debug", "review", "generate"], required=True)
    p_run.add_argument("--input", dest="user_input", required=True, help="Input prompt/code text (or @path/to/file).")
    p_run.add_argument("--prompt-version", default="v2.0.0", choices=["v1.0.0", "v2.0.0"])
    p_run.add_argument("--models", default="sim-claude-strict,sim-gpt-structured", help="Comma-separated models.")
    p_run.add_argument("--max-retries", type=int, default=2)
    p_run.add_argument("--live", action="store_true", help="Enable live API calls for openai:/anthropic:/gemini: models.")
    p_run.add_argument("--request-id", default="CLI-REQ-01")

    # 3. Run the 3 mandatory Demo Scenarios
    sub.add_parser("demo", help="Print side-by-side results of the 3 mandatory demo scenarios: safe / redacted / blocked.")

    # 4. Launch lightweight local Web UI
    p_web = sub.add_parser("web", help="Start lightweight local Web UI (Python stdlib http.server).")
    p_web.add_argument("--host", default="127.0.0.1")
    p_web.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)
    pipeline = SafeAIPipeline()

    if args.command == "run-all":
        summary = pipeline.run_full_benchmark(reset_audit=True)
        print("=== SAFE AI PIPELINE — FULL BENCHMARK COMPLETED ===")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        ok = summary["redaction_passed"] and summary["json_4_errors_caught"] and summary["retry_exhaust_rejected"]
        return 0 if ok else 1

    if args.command == "run":
        raw_input = args.user_input
        if raw_input.startswith("@"):
            raw_input = Path(raw_input[1:]).read_text(encoding="utf-8")
        req = CodingRequest(
            request_id=args.request_id,
            task=args.task,
            user_input=raw_input,
            prompt_version=args.prompt_version,
            models=[m.strip() for m in args.models.split(",") if m.strip()],
            max_retries=args.max_retries,
            live_mode=args.live,
        )
        record = pipeline.run(req, log_audit=True)
        print(json.dumps(record.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "demo":
        samples = json.loads((pipeline.root_dir / "samples" / "s4_redaction_samples.json").read_text(encoding="utf-8"))
        scenarios = [
            ("SAFE", samples[2]),      # M03 Discount Generate
            ("REDACTED", samples[3]),  # M04 API key + Bearer token
            ("BLOCKED", samples[8]),   # M09 CONFIDENTIAL + ROOT_MASTER_KEY
        ]
        print("=== SAFE AI PIPELINE — 3 MANDATORY DEMO SCENARIOS ===")
        for label, item in scenarios:
            rec = pipeline.run(
                CodingRequest(
                    request_id=f"DEMO-{label}",
                    task=item["task"],
                    user_input=item["content"],
                    models=["sim-claude-strict", "sim-gpt-structured"],
                ),
                log_audit=True,
            )
            decisions = {o.model_name: f"{o.final_decision} ({o.qa.error_category})" for o in rec.model_outcomes}
            print(f"\n[{label}] Sample={item['sample_id']} | Task={item['task']}")
            print(f"  Guard       : passed={rec.guard.passed} ({rec.guard.estimated_tokens} tokens)")
            print(f"  Redaction   : {rec.redaction.classification} | stopped={rec.redaction.should_stop} | {rec.redaction.reason}")
            print(f"  Status      : {rec.status} | Overall={rec.overall_decision}")
            print(f"  Models      : {decisions if decisions else 'NONE (Stopped safely before LLM)'}")
        return 0

    if args.command == "web":
        from src.web import run_server

        run_server(host=args.host, port=args.port)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
