"""
TEST 2 – Task Status Polling
=============================
Verifies status polling, state transitions, and timeout behaviour.
"""

import time
import pytest
from unittest.mock import patch, MagicMock, call

from src.moss_client import MossClient, MossConfig, MossResponse, MossTimeoutError
from helpers import make_response, requires_live_api


class TestTaskStatusMocked:
    """Unit tests for status polling using mocked responses."""

    def test_retrieve_returns_status(self, mock_config: MossConfig):
        """Retrieve task returns current status."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "id": "task_xyz",
            "status": "running",
            "goal": "test",
        }
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.retrieve_task("task_xyz")
            assert resp.body["status"] == "running"

    def test_wait_completes_on_terminal_status(self, mock_config: MossConfig):
        """wait_for_completion returns when status becomes 'completed'."""
        responses = [
            {"id": "t1", "status": "queued"},
            {"id": "t1", "status": "running"},
            {"id": "t1", "status": "completed", "result": {"output": "done"}},
        ]
        call_count = {"n": 0}

        def side_effect(*args, **kwargs):
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = responses[min(call_count["n"], len(responses) - 1)]
            resp.headers = {"content-type": "application/json"}
            resp.content = b""
            call_count["n"] += 1
            return resp

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.side_effect = side_effect
            client = MossClient(config=mock_config)
            with patch("time.sleep"):  # skip actual sleep
                resp = client.wait_for_completion("t1")
            assert resp.body["status"] == "completed"

    def test_wait_raises_timeout(self, mock_config: MossConfig):
        """wait_for_completion raises MossTimeoutError when budget is exceeded."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "t2", "status": "running"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        mock_config.max_poll_timeout = 1  # 1 second budget

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            with pytest.raises(MossTimeoutError):
                client.wait_for_completion("t2", max_timeout=1, poll_interval=1)

    def test_wait_handles_failed_status(self, mock_config: MossConfig):
        """wait_for_completion returns (does not raise) on 'failed' status."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "id": "t3",
            "status": "failed",
            "error": {"message": "Agent could not complete the goal"},
        }
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.wait_for_completion("t3")
            assert resp.body["status"] == "failed"


class TestTaskStatusLive:
    """Live API tests for task status – skipped without credentials."""

    @requires_live_api
    def test_retrieve_created_task(self, live_client: MossClient):
        """Create a task and immediately retrieve its status."""
        create_resp = live_client.create_task(
            goal="Navigate to https://example.com and report the page title.",
            environment={"type": "browser", "start_url": "https://example.com"},
        )
        task_id = create_resp.body["id"]
        try:
            status_resp = live_client.retrieve_task(task_id)
            assert status_resp.body["id"] == task_id
            assert status_resp.body["status"] in ("queued", "running", "completed", "failed")
        finally:
            try:
                live_client.cancel_task(task_id)
            except Exception:
                pass
