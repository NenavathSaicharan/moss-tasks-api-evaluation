"""
TEST 3 – Task Results
=====================
Validates the response structure of a completed task, checking for
expected fields like id, status, goal, result, timestamps, and usage.
"""

import pytest
from unittest.mock import patch, MagicMock

from src.moss_client import MossClient, MossConfig
from helpers import make_response, requires_live_api


class TestTaskResultsMocked:
    """Unit tests using mocked completed-task responses."""

    def test_completed_task_has_expected_fields(self, mock_config: MossConfig):
        """A completed task response includes id, status, goal, result, timestamps."""
        completed_body = {
            "id": "task_res_1",
            "status": "completed",
            "goal": "Navigate to example.com and report the title",
            "result": {
                "output": "The page title is 'Example Domain'.",
                "verification": {"passed": True},
            },
            "created_at": "2026-11-28T06:00:00Z",
            "started_at": "2026-11-28T06:00:02Z",
            "finished_at": "2026-11-28T06:00:15Z",
            "usage": {
                "total_tokens": 1200,
                "browser_minutes": 0.2,
            },
            "files_expire_at": "2026-12-05T06:00:15Z",
        }
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = completed_body
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.retrieve_task("task_res_1")

            body = resp.body
            assert body["id"] == "task_res_1"
            assert body["status"] == "completed"
            assert body["goal"]
            assert "output" in body.get("result", {})
            assert body.get("created_at")
            assert body.get("finished_at")

    def test_failed_task_contains_error(self, mock_config: MossConfig):
        """A failed task includes an error object with a message."""
        failed_body = {
            "id": "task_fail_1",
            "status": "failed",
            "goal": "Do something impossible",
            "error": {
                "code": "agent_error",
                "message": "The agent was unable to complete the goal.",
            },
            "created_at": "2026-11-28T06:00:00Z",
            "finished_at": "2026-11-28T06:01:00Z",
        }
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = failed_body
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.retrieve_task("task_fail_1")

            assert resp.body["status"] == "failed"
            assert "message" in resp.body.get("error", {})

    def test_result_output_schema_verification(self, mock_config: MossConfig):
        """When output_schema was used, the result includes a verification block."""
        body = {
            "id": "task_schema_v",
            "status": "completed",
            "goal": "Get the page title",
            "result": {
                "output": {"title": "Example Domain"},
                "verification": {
                    "passed": True,
                    "problems": [],
                },
            },
        }
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = body
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.retrieve_task("task_schema_v")

            verification = resp.body["result"]["verification"]
            assert verification["passed"] is True
            assert isinstance(verification["problems"], list)


class TestTaskResultsLive:
    """Live API tests for result retrieval – skipped without credentials."""

    @requires_live_api
    def test_completed_task_structure(self, live_client: MossClient):
        """Run a simple task to completion and validate the response structure."""
        resp = live_client.create_task(
            goal="Navigate to https://example.com and report the page title.",
            environment={"type": "browser", "start_url": "https://example.com"},
        )
        task_id = resp.body["id"]
        try:
            final = live_client.wait_for_completion(task_id, max_timeout=120)
            body = final.body
            assert body.get("id") == task_id
            assert body.get("status") in ("completed", "failed")
            if body["status"] == "completed":
                assert body.get("result") is not None
        except Exception:
            # Always try to cancel
            try:
                live_client.cancel_task(task_id)
            except Exception:
                pass
            raise
