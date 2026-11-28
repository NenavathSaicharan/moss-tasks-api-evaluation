"""
Task Manager – High-level orchestration for Moss Tasks API evaluation.
======================================================================
Wraps MossClient with logging, timing, and result-recording so each
evaluation step is captured automatically.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .moss_client import (
    MossClient,
    MossClientError,
    MossConfig,
    MossResponse,
)

logger = logging.getLogger("task_manager")


# ---------------------------------------------------------------------------
# Test-result data structures
# ---------------------------------------------------------------------------


@dataclass
class TestResult:
    """Captures everything about a single evaluation test."""

    test_name: str
    purpose: str
    timestamp: str = ""
    request_method: str = ""
    request_path: str = ""
    request_body: dict | None = None
    http_status: int | None = None
    response_body: Any = None
    task_id: str = ""
    execution_time_seconds: float = 0.0
    final_status: str = ""
    passed: bool = False
    error_message: str = ""
    observations: str = ""
    is_live: bool = False  # True when run against the real API

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Task Manager
# ---------------------------------------------------------------------------


class TaskManager:
    """Orchestrates evaluation tests and records their results."""

    def __init__(
        self,
        client: MossClient | None = None,
        results_dir: str | Path = "results",
    ):
        self.client = client or MossClient()
        self.results_dir = Path(results_dir)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.results: list[TestResult] = []
        self._log_lines: list[str] = []

    # -- Logging helpers -----------------------------------------------------

    def _log(self, msg: str) -> None:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        line = f"[{ts}] {msg}"
        logger.info(msg)
        self._log_lines.append(line)

    def _record(self, result: TestResult) -> None:
        self.results.append(result)
        status_emoji = "✅" if result.passed else "❌"
        self._log(f"{status_emoji} {result.test_name} – {result.final_status or result.error_message}")

    # -- Evaluation steps ----------------------------------------------------

    def test_create_task(
        self,
        goal: str = "Navigate to https://example.com and report the page title.",
        environment: dict | None = None,
        output_schema: dict | None = None,
    ) -> TestResult:
        """TEST 1 – Create a task and capture the response."""
        self._log(f"▶ TEST 1 – Create task: '{goal[:60]}…'")
        env = environment or {"type": "browser", "start_url": "https://example.com"}
        result = TestResult(
            test_name="test_create_task",
            purpose="Submit a simple browser task and verify the HTTP response, task ID, and initial status.",
            request_method="POST",
            request_path="/tasks",
            request_body={"goal": goal, "environment": env},
            is_live=True,
        )
        start = time.monotonic()
        try:
            resp = self.client.create_task(goal=goal, environment=env, output_schema=output_schema)
            result.execution_time_seconds = round(time.monotonic() - start, 4)
            result.http_status = resp.status_code
            result.response_body = resp.body
            result.task_id = (resp.body or {}).get("id", "")
            result.final_status = (resp.body or {}).get("status", "")
            result.passed = resp.status_code in (200, 201) and bool(result.task_id)
            result.observations = (
                f"Task created successfully with ID {result.task_id}. "
                f"Initial status: {result.final_status}."
                if result.passed
                else f"Unexpected response: HTTP {resp.status_code}."
            )
        except MossClientError as exc:
            result.execution_time_seconds = round(time.monotonic() - start, 4)
            result.error_message = str(exc)
            result.observations = f"Task creation failed: {exc}"
        self._record(result)
        return result

    def test_task_status(self, task_id: str) -> TestResult:
        """TEST 2 – Poll task status to completion."""
        self._log(f"▶ TEST 2 – Poll status for task {task_id}")
        result = TestResult(
            test_name="test_task_status",
            purpose="Poll the task until it reaches a terminal state; record transitions and total time.",
            request_method="GET",
            request_path=f"/tasks/{task_id}",
            task_id=task_id,
            is_live=True,
        )
        start = time.monotonic()
        try:
            resp = self.client.wait_for_completion(task_id)
            result.execution_time_seconds = round(time.monotonic() - start, 4)
            result.http_status = resp.status_code
            result.response_body = resp.body
            result.final_status = (resp.body or {}).get("status", "")
            result.passed = result.final_status in MossClient.TERMINAL_STATUSES
            result.observations = (
                f"Task reached terminal status '{result.final_status}' "
                f"in {result.execution_time_seconds}s."
            )
        except MossClientError as exc:
            result.execution_time_seconds = round(time.monotonic() - start, 4)
            result.error_message = str(exc)
            result.observations = f"Polling failed or timed out: {exc}"
        self._record(result)
        return result

    def test_task_results(self, task_id: str) -> TestResult:
        """TEST 3 – Retrieve final task result and validate structure."""
        self._log(f"▶ TEST 3 – Retrieve results for task {task_id}")
        result = TestResult(
            test_name="test_task_results",
            purpose="Retrieve the completed task and validate the response structure (output, usage, timestamps).",
            request_method="GET",
            request_path=f"/tasks/{task_id}",
            task_id=task_id,
            is_live=True,
        )
        start = time.monotonic()
        try:
            resp = self.client.retrieve_task(task_id)
            result.execution_time_seconds = round(time.monotonic() - start, 4)
            result.http_status = resp.status_code
            result.response_body = resp.body
            body = resp.body or {}
            result.final_status = body.get("status", "")
            has_id = bool(body.get("id"))
            has_status = bool(body.get("status"))
            has_goal = bool(body.get("goal"))
            result.passed = has_id and has_status and has_goal
            present = [k for k in ("id", "status", "goal", "result", "created_at", "finished_at", "usage", "error") if body.get(k)]
            result.observations = f"Response fields present: {present}."
        except MossClientError as exc:
            result.execution_time_seconds = round(time.monotonic() - start, 4)
            result.error_message = str(exc)
        self._record(result)
        return result

    def test_traces_and_files(self, task_id: str) -> TestResult:
        """TEST 4 – Retrieve execution trace and generated files."""
        self._log(f"▶ TEST 4 – Traces & files for task {task_id}")
        result = TestResult(
            test_name="test_traces_and_files",
            purpose="Fetch the execution trace and list of generated files/screenshots for a completed task.",
            request_method="GET",
            request_path=f"/tasks/{task_id}/trace + /files",
            task_id=task_id,
            is_live=True,
        )
        trace_data: Any = None
        files_data: Any = None
        start = time.monotonic()
        try:
            trace_resp = self.client.get_trace(task_id)
            trace_data = trace_resp.body
        except MossClientError as exc:
            trace_data = f"Error: {exc}"

        try:
            files_resp = self.client.list_files(task_id)
            files_data = files_resp.body
        except MossClientError as exc:
            files_data = f"Error: {exc}"

        result.execution_time_seconds = round(time.monotonic() - start, 4)
        result.response_body = {"trace": trace_data, "files": files_data}
        result.passed = not isinstance(trace_data, str) or not isinstance(files_data, str)
        result.observations = (
            f"Trace available: {not isinstance(trace_data, str)}. "
            f"Files available: {not isinstance(files_data, str)}."
        )
        self._record(result)
        return result

    def test_error_handling(self) -> TestResult:
        """TEST 5 – Probe error responses with invalid inputs."""
        self._log("▶ TEST 5 – Error handling (invalid requests)")
        result = TestResult(
            test_name="test_error_handling",
            purpose="Verify that the API returns appropriate HTTP errors for invalid task IDs, bad auth, and malformed requests.",
            is_live=True,
        )
        sub_results: list[dict] = []
        start = time.monotonic()

        # 5a – Non-existent task ID
        try:
            resp = self.client.retrieve_task("nonexistent-task-id-00000000")
            sub_results.append({
                "case": "non_existent_task_id",
                "http_status": resp.status_code,
                "response": resp.body,
                "passed": False,
                "note": "Expected 404 but got success",
            })
        except MossClientError as exc:
            status = getattr(exc, "status_code", None)
            sub_results.append({
                "case": "non_existent_task_id",
                "http_status": status,
                "error": str(exc),
                "passed": "404" in str(exc) or status == 404,
                "note": "Correctly returned an error for a fake task ID",
            })

        # 5b – Invalid auth (empty key)
        try:
            bad_config = MossConfig(
                project_id=self.client.config.project_id,
                api_key="invalid_key_000000",
                base_url=self.client.config.base_url,
                timeout=self.client.config.timeout,
            )
            bad_client = MossClient(config=bad_config)
            resp = bad_client.retrieve_task("any-task-id")
            sub_results.append({
                "case": "invalid_auth",
                "http_status": resp.status_code,
                "passed": False,
                "note": "Expected 401/403 but got success",
            })
            bad_client.close()
        except MossClientError as exc:
            status = getattr(exc, "status_code", None)
            sub_results.append({
                "case": "invalid_auth",
                "error": str(exc),
                "http_status": status,
                "passed": "401" in str(exc) or "403" in str(exc) or status in (401, 403),
                "note": "Correctly rejected invalid credentials",
            })

        # 5c – Missing goal field
        try:
            resp = self.client.create_task(goal="")
            sub_results.append({
                "case": "empty_goal",
                "http_status": resp.status_code,
                "response": resp.body,
                "passed": resp.status_code >= 400,
                "note": "API should reject an empty goal",
            })
        except MossClientError as exc:
            sub_results.append({
                "case": "empty_goal",
                "error": str(exc),
                "passed": True,
                "note": "API correctly rejected empty goal",
            })

        result.execution_time_seconds = round(time.monotonic() - start, 4)
        result.response_body = sub_results
        result.passed = all(s.get("passed") for s in sub_results)
        result.observations = "; ".join(s.get("note", "") for s in sub_results)
        self._record(result)
        return result

    def test_cancellation(
        self,
        goal: str = "Navigate to https://en.wikipedia.org/wiki/Python_(programming_language) and extract the first three paragraphs.",
    ) -> TestResult:
        """TEST 6 – Create a task and immediately attempt cancellation."""
        self._log("▶ TEST 6 – Task cancellation")
        result = TestResult(
            test_name="test_cancellation",
            purpose="Create a task, then cancel it while queued/running and verify the resulting status.",
            request_method="POST",
            request_path="/tasks + /tasks/{id}/cancel",
            is_live=True,
        )
        start = time.monotonic()
        try:
            create_resp = self.client.create_task(
                goal=goal,
                environment={"type": "browser", "start_url": "https://en.wikipedia.org"},
            )
            task_id = (create_resp.body or {}).get("id", "")
            result.task_id = task_id
            if not task_id:
                result.error_message = "No task ID returned from creation"
                self._record(result)
                return result

            # Immediately cancel
            cancel_resp = self.client.cancel_task(task_id)
            result.http_status = cancel_resp.status_code
            result.response_body = cancel_resp.body
            cancel_status = (cancel_resp.body or {}).get("status", "")
            result.final_status = cancel_status
            result.passed = cancel_status in ("cancelled", "cancel_requested")
            result.observations = (
                f"Task {task_id} cancelled with status '{cancel_status}'."
                if result.passed
                else f"Cancel returned unexpected status '{cancel_status}'."
            )
        except MossClientError as exc:
            result.error_message = str(exc)
            result.observations = f"Cancellation test failed: {exc}"
        result.execution_time_seconds = round(time.monotonic() - start, 4)
        self._record(result)
        return result

    def test_edge_cases(self) -> TestResult:
        """TEST 7 – Edge cases: short timeout, malformed inputs, idempotency."""
        self._log("▶ TEST 7 – Edge cases")
        result = TestResult(
            test_name="test_edge_cases",
            purpose="Test polling with a very short timeout, malformed payloads, and idempotency-key behaviour.",
            is_live=True,
        )
        sub_results: list[dict] = []
        start = time.monotonic()

        # 7a – Polling with a 1-second timeout (should trigger MossTimeoutError quickly)
        try:
            # Create a task that will take a while
            create_resp = self.client.create_task(
                goal="Navigate to https://example.com and report the page title.",
                environment={"type": "browser", "start_url": "https://example.com"},
            )
            tid = (create_resp.body or {}).get("id", "")
            if tid:
                try:
                    self.client.wait_for_completion(tid, max_timeout=1, poll_interval=1)
                    sub_results.append({
                        "case": "short_timeout_poll",
                        "passed": True,
                        "note": "Task completed within 1s (unexpected but valid)",
                    })
                except MossClientError as exc:
                    sub_results.append({
                        "case": "short_timeout_poll",
                        "passed": "timeout" in str(exc).lower() or "terminal" in str(exc).lower(),
                        "note": f"Correctly raised timeout: {exc}",
                    })
                # Clean up – cancel the task
                try:
                    self.client.cancel_task(tid)
                except MossClientError:
                    pass
        except MossClientError as exc:
            sub_results.append({
                "case": "short_timeout_poll",
                "passed": False,
                "note": f"Could not create task for timeout test: {exc}",
            })

        # 7b – Malformed environment type
        try:
            resp = self.client.create_task(
                goal="test",
                environment={"type": "invalid_env_type_xyz"},
            )
            sub_results.append({
                "case": "malformed_environment",
                "http_status": resp.status_code,
                "passed": resp.status_code >= 400,
                "note": f"API returned HTTP {resp.status_code} for invalid environment type",
            })
        except MossClientError as exc:
            sub_results.append({
                "case": "malformed_environment",
                "passed": True,
                "note": f"API correctly rejected invalid environment: {exc}",
            })

        # 7c – Idempotency key: send the same request twice with the same key
        idem_key = f"eval-idempotency-{int(time.time())}"
        try:
            resp1 = self.client.create_task(
                goal="Idempotency test – navigate to https://example.com",
                environment={"type": "browser", "start_url": "https://example.com"},
                idempotency_key=idem_key,
            )
            tid1 = (resp1.body or {}).get("id", "")
            resp2 = self.client.create_task(
                goal="Idempotency test – navigate to https://example.com",
                environment={"type": "browser", "start_url": "https://example.com"},
                idempotency_key=idem_key,
            )
            tid2 = (resp2.body or {}).get("id", "")
            same = tid1 == tid2 and bool(tid1)
            sub_results.append({
                "case": "idempotency_key",
                "task_id_1": tid1,
                "task_id_2": tid2,
                "same_id": same,
                "passed": same,
                "note": "Same idempotency key returned same task ID" if same else "Different task IDs returned (idempotency not enforced or keys differ)",
            })
            # Clean up
            for tid in {tid1, tid2}:
                if tid:
                    try:
                        self.client.cancel_task(tid)
                    except MossClientError:
                        pass
        except MossClientError as exc:
            sub_results.append({
                "case": "idempotency_key",
                "passed": False,
                "note": f"Idempotency test failed: {exc}",
            })

        result.execution_time_seconds = round(time.monotonic() - start, 4)
        result.response_body = sub_results
        result.passed = all(s.get("passed") for s in sub_results)
        result.observations = "; ".join(s.get("note", "") for s in sub_results)
        self._record(result)
        return result

    # -- Persistence ---------------------------------------------------------

    def save_results(self) -> None:
        """Write collected results to disk."""
        # test_results.json
        json_path = self.results_dir / "test_results.json"
        with open(json_path, "w") as f:
            json.dump(
                {
                    "evaluation_timestamp": datetime.now(timezone.utc).isoformat(),
                    "total_tests": len(self.results),
                    "passed": sum(1 for r in self.results if r.passed),
                    "failed": sum(1 for r in self.results if not r.passed),
                    "results": [r.to_dict() for r in self.results],
                },
                f,
                indent=2,
                default=str,
            )
        logger.info("Results saved to %s", json_path)

        # execution_logs.txt
        log_path = self.results_dir / "execution_logs.txt"
        with open(log_path, "w") as f:
            f.write("\n".join(self._log_lines) + "\n")
        logger.info("Logs saved to %s", log_path)

    def close(self) -> None:
        self.save_results()
        self.client.close()

    def __enter__(self) -> "TaskManager":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
