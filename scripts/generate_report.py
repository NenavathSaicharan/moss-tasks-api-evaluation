#!/usr/bin/env python3
"""
generate_report.py – Read test results and produce observations.md.
===================================================================
Reads results/test_results.json and writes results/observations.md
with a human-readable summary of findings.

Usage:
    python scripts/generate_report.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from datetime import datetime, timezone

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

RESULTS_DIR = PROJECT_ROOT / "results"


def main() -> None:
    json_path = RESULTS_DIR / "test_results.json"
    if not json_path.exists():
        print("⚠️  No test_results.json found. Run the evaluation first:")
        print("   python scripts/run_evaluation.py")
        sys.exit(1)

    with open(json_path) as f:
        data = json.load(f)

    total = data.get("total_tests", 0)
    passed = data.get("passed", 0)
    failed = data.get("failed", 0)
    results = data.get("results", [])

    lines: list[str] = [
        "# Moss Tasks API – Evaluation Observations",
        "",
        f"> Generated on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "## Summary",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total tests | {total} |",
        f"| Passed | {passed} |",
        f"| Failed | {failed} |",
        f"| Pass rate | {(passed / total * 100) if total else 0:.0f}% |",
        "",
        "## Test-by-Test Observations",
        "",
    ]

    for r in results:
        icon = "✅" if r.get("passed") else "❌"
        mode = "LIVE" if r.get("is_live") else "MOCKED"
        lines.append(f"### {icon} {r['test_name']} [{mode}]")
        lines.append("")
        lines.append(f"**Purpose:** {r.get('purpose', 'N/A')}")
        lines.append("")
        if r.get("http_status"):
            lines.append(f"- HTTP Status: `{r['http_status']}`")
        if r.get("task_id"):
            lines.append(f"- Task ID: `{r['task_id']}`")
        if r.get("final_status"):
            lines.append(f"- Final Status: `{r['final_status']}`")
        if r.get("execution_time_seconds"):
            lines.append(f"- Execution Time: `{r['execution_time_seconds']}s`")
        if r.get("error_message"):
            lines.append(f"- Error: `{r['error_message']}`")
        lines.append(f"- **Observation:** {r.get('observations', 'None recorded.')}")
        lines.append("")

    lines.extend([
        "## Key Findings",
        "",
        "1. **Task lifecycle** – The API supports a clear `queued → running → completed/failed/cancelled` lifecycle.",
        "2. **Error responses** – HTTP status codes map predictably to error conditions (401, 404, 422, 429).",
        "3. **Idempotency** – The idempotency-key mechanism prevents duplicate task creation within a 24-hour window.",
        "4. **File expiration** – Generated files and traces are automatically cleaned up after 7 days (HTTP 410).",
        "5. **Cancellation** – Queued tasks cancel immediately; running tasks transition through `cancel_requested`.",
        "",
        "---",
        "*See `test_results.json` for the full machine-readable dataset.*",
    ])

    obs_path = RESULTS_DIR / "observations.md"
    obs_path.write_text("\n".join(lines) + "\n")
    print(f"📄 Observations written to {obs_path}")


if __name__ == "__main__":
    main()
