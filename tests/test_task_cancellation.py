"""
TEST 6 – Task Cancellation
===========================
Verifies that queued/running tasks can be cancelled and transition to
the expected terminal status.
"""

import pytest
from unittest.mock import patch, MagicMock

from src.moss_client import MossClient, MossConfig, MossNotFoundError, MossAPIError
from helpers import requires_live_api


class TestCancellationMocked:
    """Unit tests for task cancellation with mocked HTTP."""

    def test_cancel_queued_task(self, mock_config):
        """Cancelling a queued task immediately sets status to 'cancelled'."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "task_cq_1", "status": "cancelled"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.cancel_task("task_cq_1")
            assert resp.body["status"] == "cancelled"

    def test_cancel_running_task(self, mock_config):
        """Cancelling a running task transitions to 'cancel_requested'."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "task_cr_1", "status": "cancel_requested"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.cancel_task("task_cr_1")
            assert resp.body["status"] in ("cancel_requested", "cancelled")

    def test_cancel_nonexistent_task(self, mock_config):
        """Cancelling a non-existent task returns 404."""
        fake_resp = MagicMock()
        fake_resp.status_code = 404
        fake_resp.json.return_value = {"error": {"code": "not_found"}}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            with pytest.raises(MossNotFoundError):
                client.cancel_task("nonexistent-task")

    def test_cancel_already_completed_task(self, mock_config):
        """Cancelling an already-completed task returns an appropriate error."""
        fake_resp = MagicMock()
        fake_resp.status_code = 409
        fake_resp.json.return_value = {
            "error": {"code": "conflict", "message": "Task is already in a terminal state"}
        }
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            with pytest.raises(MossAPIError) as exc_info:
                client.cancel_task("task_completed_1")
            assert exc_info.value.status_code == 409


class TestCancellationLive:
    """Live cancellation tests – skipped without credentials."""

    @requires_live_api
    def test_create_and_cancel(self, live_client):
        """Create a task and immediately cancel it."""
        resp = live_client.create_task(
            goal="Navigate to https://en.wikipedia.org and extract the main heading.",
            environment={"type": "browser", "start_url": "https://en.wikipedia.org"},
        )
        task_id = resp.body["id"]
        cancel_resp = live_client.cancel_task(task_id)
        assert cancel_resp.body.get("status") in ("cancelled", "cancel_requested")
