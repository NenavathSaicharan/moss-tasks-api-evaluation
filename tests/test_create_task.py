"""
TEST 1 – Task Creation
======================
Verifies that a task can be created, an ID is returned, and the initial
status is one of the expected values (queued / running).
"""

import pytest
from unittest.mock import patch, MagicMock

from src.moss_client import MossClient, MossConfig, MossResponse, MossAPIError, MossAuthError
from helpers import make_response, requires_live_api


# ---------------------------------------------------------------------------
# Unit tests (mocked – no network)
# ---------------------------------------------------------------------------


class TestCreateTaskMocked:
    """Unit tests for task creation using mocked HTTP responses."""

    def test_create_task_success(self, mock_config: MossConfig):
        """Creating a task with valid params returns an ID and status."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "id": "task_abc123",
            "status": "queued",
            "goal": "Navigate to example.com",
            "created_at": "2026-11-28T06:00:00Z",
        }
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.create_task(
                goal="Navigate to example.com",
                environment={"type": "browser", "start_url": "https://example.com"},
            )
            assert resp.status_code == 200
            assert resp.body["id"] == "task_abc123"
            assert resp.body["status"] in ("queued", "running")

    def test_create_task_includes_output_schema(self, mock_config: MossConfig):
        """Output schema is passed through in the request body."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "task_schema_1", "status": "queued"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            schema = {"type": "object", "properties": {"title": {"type": "string"}}}
            resp = client.create_task(
                goal="Get the page title",
                output_schema=schema,
            )
            # Verify the request was made with the schema in the body
            call_args = instance.request.call_args
            assert call_args is not None
            sent_json = call_args.kwargs.get("json") or call_args[1].get("json", {})
            assert sent_json.get("output_schema") == schema

    def test_create_task_idempotency_key_header(self, mock_config: MossConfig):
        """An idempotency key is sent as a request header."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "task_idem_1", "status": "queued"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.create_task(
                goal="Idempotency test",
                idempotency_key="my-key-123",
            )
            call_args = instance.request.call_args
            sent_headers = call_args.kwargs.get("headers") or {}
            assert sent_headers.get("Idempotency-Key") == "my-key-123"

    def test_create_task_api_error(self, mock_config: MossConfig):
        """A 400+ response raises MossAPIError."""
        fake_resp = MagicMock()
        fake_resp.status_code = 422
        fake_resp.json.return_value = {"error": {"message": "goal is required"}}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            with pytest.raises(MossAPIError) as exc_info:
                client.create_task(goal="")
            assert exc_info.value.status_code == 422


# ---------------------------------------------------------------------------
# Live API tests (require credentials)
# ---------------------------------------------------------------------------


class TestCreateTaskLive:
    """Live API tests for task creation – skipped without credentials."""

    @requires_live_api
    def test_create_simple_task(self, live_client: MossClient):
        """Create a minimal browser task against the live API."""
        resp = live_client.create_task(
            goal="Navigate to https://example.com and report the page title.",
            environment={"type": "browser", "start_url": "https://example.com"},
        )
        assert resp.status_code in (200, 201)
        assert resp.body.get("id"), "Response must include a task ID"
        assert resp.body.get("status") in ("queued", "running")
        # Clean up: cancel so we don't waste credits
        task_id = resp.body["id"]
        try:
            live_client.cancel_task(task_id)
        except Exception:
            pass
